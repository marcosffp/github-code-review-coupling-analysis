# Resiliência

O pipeline foi escrito para que uma falha não perca trabalho já feito e para que rodar de novo seja sempre seguro. Esta página descreve o que acontece com a rede, com o rate limit, com os arquivos e com cada tipo de erro. Voltar para o [README](../README.md).

## A cadeia HTTP

Toda chamada à API do GitHub passa por decorators empilhados sobre a mesma interface (`HttpClient`), montados em `factories/github_http_stack.py`:

```
CachingClient
  -> RawResponseArchive
    -> RateLimitedClient
      -> RetryingClient
        -> HttpTransport (httpx)
```

| Camada | O que faz |
|---|---|
| `CachingClient` | Antes de ir à rede, procura a resposta em `brutos/`. Se existe, devolve o corpo gravado e não faz requisição. |
| `RawResponseArchive` | Grava em `brutos/` cada resposta de sucesso (status 2xx, corpo JSON objeto, sem campo `errors`). |
| `RateLimitedClient` | Escolhe o token, controla o orçamento por token e por recurso e espera o reset. |
| `RetryingClient` | Repete falhas temporárias com backoff exponencial e jitter. |
| `HttpTransport` | O único ponto que fala com a rede (`httpx`). Tempo limite de `github.timeout_seconds`; erro de conexão ou de tempo limite vira `TransientError`. |

### Cache e arquivo bruto (`brutos/`)

Cada resposta fica em `brutos/<escopo>/<hash>.json`. O escopo é o `owner__name` do repositório nas consultas GraphQL e `search-<linguagem>` na busca de repositórios. O hash é o SHA-256 do método, da URL e do corpo da requisição; os cabeçalhos (e portanto o token) não entram. O arquivo guarda o pedido (método, URL e corpo), o status e o corpo da resposta. A gravação é atômica. A pasta `brutos/` é ignorada pelo git e nunca deve ser editada.

Consequências:

- **Rodar de novo quase não gasta rate limit.** Uma consulta já feita sai do disco.
- **O cache não expira.** Uma execução tardia reaproveita respostas antigas, por exemplo estrelas e PRs da data da primeira coleta. Para buscar de novo, apague o arquivo ou a pasta do escopo (por exemplo `brutos/apache__kafka/`).
- Um arquivo ilegível ou que não é um objeto JSON em `brutos/` falha com `corrupted archive file <caminho>` (erro permanente). Apague o arquivo e rode de novo.
- Respostas com erro (status que não é 2xx ou com `errors`) nunca são gravadas, então nunca ficam em cache.

> **Limitação conhecida: a busca paginada de repositórios não funciona a partir do cache.** A busca REST da etapa 1 acha a próxima página pelo cabeçalho `Link`, e o arquivo bruto guarda só o corpo. Ao ler do cache, a primeira página volta sem cabeçalhos e a paginação para nela (100 resultados em vez de até 1.000 por linguagem). Foi reproduzido com um transporte de teste. Em uma primeira execução a busca é completa. Se você rodar a etapa 1 de novo e precisar da busca inteira, apague antes `brutos/search-java/`, `brutos/search-typescript/` e `brutos/search-python/`. As consultas GraphQL não têm esse problema (a paginação delas vem no corpo).

### Rate limit (por token e por recurso)

Os tokens vêm de `GITHUB_TOKENS` (ou do nome em `github.tokens_env`), separados por vírgula. O `RateLimitedClient` acrescenta o cabeçalho `Authorization` e mantém um orçamento por **token e recurso**. Os recursos são `search` (`/search/...`), `graphql` (`/graphql`) e `core` (o resto da API REST). Ele lê o orçamento restante dos cabeçalhos `x-ratelimit-remaining`, `x-ratelimit-reset` e `x-ratelimit-limit`.

- **Escolha do token.** Usa o primeiro token da lista com orçamento acima do piso. O piso é `github.rate_limit_floor` (padrão 100), limitado a um décimo do limite do recurso (a busca tem só 30 por minuto). Um token cujo reset já passou volta a servir.
- **Todos abaixo do piso.** Espera até o reset mais próximo do recurso, mais 1 segundo (no mínimo 1 segundo). Uma espera maior que 3.660 segundos é considerada implausível e vira `TransientError`.
- **Limite de esperas por requisição.** `github.max_rate_limit_waits` (padrão 10). Estourado, o pedido falha com `TransientError` (`rate limit wait budget exhausted`).
- **Resposta limitada** (403 ou 429 com orçamento zerado, com `Retry-After` ou com a mensagem de limite secundário; ou 200 com erro `RATE_LIMITED` do GraphQL e orçamento zerado): respeita `Retry-After`; no limite secundário espera 60 segundos, dobrando a cada ocorrência seguida até 900 segundos; se o reset informado já passou, espera 60 segundos; senão, tenta logo com outro token.

Durante as esperas o comando fica parado e não imprime nada. Isso é normal.

### Retry com backoff

O `RetryingClient` repete quando o transporte levanta `TransientError` (conexão, tempo limite) e quando o status é 408 ou 500 ou mais. Até `github.max_retries` repetições (padrão 5). A espera começa em 1 segundo e dobra a cada tentativa, até 60 segundos, multiplicada por um fator aleatório entre 0,5 e 1. Esgotadas as tentativas, o último erro sobe como `TransientError`.

### Classificação das respostas

Nos clientes GraphQL e REST:

| Resposta | Erro |
|---|---|
| 401 | `ConfigurationError` (`GitHub rejected the token`): o comando termina com código 2 |
| 5xx | `TransientError` |
| Outro status que não é 200 | `PermanentError` |
| GraphQL com `errors` do tipo `RATE_LIMITED`, `TIMEOUT` ou `INTERNAL` (ou timeout sem tipo e `data` nulo) | `TransientError` |
| GraphQL com outros `errors` | `PermanentError` |
| Repositório inexistente ou invisível (`repository: null`) | `RepositoryUnavailable` (um `PermanentError`) |

## Tipos de erro e o que o pipeline faz com cada um

Os erros do pipeline são classificados pelo tratamento que recebem (`domain/errors.py`):

| Erro | Quando | O que acontece | Código de saída |
|---|---|---|---|
| `TransientError` | Falha que pode passar se repetida: rede, tempo limite, 5xx, rate limit esgotado | A camada HTTP já repetiu. Se persistir, a unidade fica `falha` no checkpoint com o motivo, o log registra e as outras unidades continuam | 1 no fim da etapa |
| `PermanentError` | Falha de uma unidade que não muda ao repetir: 4xx, saída inválida de extrator, comando com código de saída diferente de zero ou tempo limite, repositório indisponível | Igual ao anterior: a unidade fica `falha` e o lote continua. Na próxima execução a unidade é tentada de novo | 1 no fim da etapa |
| `ContractViolation` | Dado que quebra o contrato (arquivo com cabeçalho errado, chave repetida, valor inválido) | Aborta a etapa, sem tentar as unidades seguintes, e imprime `<etapa> aborted: <mensagem>` | 1 |
| `ConfigurationError` | Configuração inválida ou ausente, token ausente, token rejeitado (401), executável ausente (`java`, `npx`, `git`), JAR do Depends não encontrado, backend desconhecido | Aborta o comando e imprime `configuration error: <mensagem>` em stderr | 2 |

Detalhes:

- Dentro de uma unidade, dado ruim de um repositório (`ContractViolation`) é convertido em `PermanentError` daquela unidade nas etapas 2 a 7. Assim um repositório com problema não derruba o lote.
- Na etapa 1, o repositório indisponível e o dado ruim viram candidatos rejeitados (`INDISPONIVEL` e `ERRO_DADOS`) e a unidade conclui.
- Falhas previstas no contrato viram dado: `status = falha_extrator` (C12) e `status_calculo = falha` (ΔI).
- Uma falha ao gravar o próprio checkpoint aborta a etapa de propósito, para nunca perder o controle do que foi feito.
- Um erro de programação (qualquer outra exceção) não é capturado: o comando termina com o traceback do Python.

## Processos externos

O `SubprocessRunner` é o único ponto que cria processos (`git`, `java`, `npx` e o worker do grimp). Ele aplica o tempo limite (`extractors.command_timeout_seconds` para os extratores e `extractors.clone_timeout_seconds` para o git, ambos 1.800 segundos no exemplo) e, ao estourar, mata o grupo de processos. Código de saída diferente de zero e tempo limite viram `PermanentError` da unidade, com as últimas 20 linhas do stderr no motivo. Executável não encontrado vira `ConfigurationError`.

O git roda sem perguntas (`GIT_TERMINAL_PROMPT=0`), e o ambiente herdado perde as variáveis que prendem o git a outro repositório (`GIT_DIR`, `GIT_WORK_TREE` e semelhantes). Os clones ficam em `work/owner__name` e são reaproveitados entre as etapas.

## Checkpoint por unidade

Cada etapa divide o trabalho em unidades (veja a tabela de unidades na página de [etapas](etapas.md)) e registra o resultado de cada uma em `logs/progresso_Pn.csv`:

| Coluna | Conteúdo |
|---|---|
| `etapa` | Nome da etapa, por exemplo `collect-releases` |
| `unidade` | Por exemplo `apache__kafka`, `apache__kafka@R3` ou `apache__kafka#1234` |
| `status` | `ok` ou `falha` |
| `atualizado_em` | Data e hora em UTC |
| `motivo` | O erro, quando `falha` |

O fluxo de cada unidade: se o status é `ok` e não há `--force`, pula; senão executa, grava os registros da unidade e só então marca `ok`. Se a unidade falha por `TransientError` ou `PermanentError`, marca `falha` com o motivo. Uma unidade `falha` é tentada de novo na execução seguinte, sem precisar de `--force`.

## Idempotência

Rodar uma etapa de novo é seguro por três motivos:

1. **Gravação por chave.** Os escritores substituem as linhas da unidade (`replace_matching`, por exemplo todas as linhas do repositório) e gravam as novas. Uma unidade refeita não duplica linhas, e o escritor recusa chaves repetidas.
2. **Gravação atômica.** Cada arquivo é escrito em um arquivo temporário (oculto, na mesma pasta, com nome `.<arquivo>.<aleatório>.tmp`) e trocado pelo definitivo com `os.replace`. Quem lê nunca vê um arquivo pela metade.
3. **Checkpoint.** Unidades `ok` são puladas.

O que não é atômico: gravar os registros e gravar o checkpoint são duas operações. Se o processo morrer entre elas, a unidade fica sem `ok` e será refeita, e como a gravação é por chave, o resultado é o mesmo.

> **Um escritor por arquivo.** O código não usa travas. Rodar dois comandos ao mesmo tempo com o mesmo `run.member` e a mesma pasta de dados pode perder atualizações em `logs/progresso_Pn.csv` e nos CSVs. Rode uma etapa de cada vez por integrante.

## Como forçar uma etapa que falhou ou refazer o trabalho

| Situação | O que fazer |
|---|---|
| Algumas unidades falharam (por exemplo, rate limit) | Rode o mesmo comando de novo. Ele pula as `ok` e tenta só as `falha`. |
| Refazer um repositório | Use `--only owner__name --force` (pode repetir `--only`). |
| Refazer a etapa toda | Use `--force`. |
| Refazer só os que falharam, sem tocar nos outros | O comando sem opções já faz isso. |
| Buscar de novo na API | Apague os arquivos do escopo em `brutos/`. O `--force` refaz as unidades, mas as consultas continuam saindo do cache. |

Cuidados:

- `--force` **não apaga** o cache de `brutos/`. Sem apagar os arquivos, a unidade é refeita com as mesmas respostas da API.
- Refazer uma etapa **não invalida** as etapas seguintes. Depois de refazer, por exemplo, a etapa 4 de um repositório, rode as etapas 5, 6 e 7 para ele com `--only <repo> --force`. A etapa 5 só substitui as arestas dos commits que extrai; as arestas de commits que deixaram de ser usados continuam em `arestas_Pn.csv`, e a validação as aponta (`edge_commits_are_known`).
- `--force` na etapa 1 sobrescreve os seis `repos_Pn.csv` (veja a página de etapas). Use com cuidado.
- As etapas 8 a 11 ignoram `--only` e `--force`: sempre refazem tudo de novo.

## Como ler `logs/`

| Arquivo | Conteúdo |
|---|---|
| `execucao_Pn.log` | Texto, uma linha por evento, sempre acrescentada (nunca apagada). Formato: `2025-03-14T18:22:05Z INFO <mensagem>` ou `... FAILURE <unidade>: <motivo>`. Guarda a ordem dos sorteios, as promoções de reserva, os motivos das falhas e avisos como `only 17 eligible pull requests`. |
| `progresso_Pn.csv` | O checkpoint, descrito acima. |
| `validacao_Pn.txt` | O relatório da validação (`OK` ou uma linha por violação). Sobrescrito a cada execução. |
| `justificativas_Pn.txt` | Escrito por você: repositórios com menos de 20 PRs aceitos com justificativa. |

Para listar o que falhou em um integrante:

```bash
grep ',falha,' ../dados/logs/progresso_P1.csv
```

Ajuste o caminho conforme o seu `run.data_dir`. O resumo que o comando imprime no fim já traz o motivo de cada unidade que falhou.

Para ver só as falhas do log:

```bash
grep ' FAILURE ' ../dados/logs/execucao_P1.log
```

## O que fazer quando cai no meio

O pipeline não trata `Ctrl+C` nem `SIGTERM` de forma especial: o processo para, a unidade em andamento não é marcada e os arquivos já gravados continuam íntegros por causa da escrita atômica. Para continuar, rode o mesmo comando de novo: as unidades `ok` são puladas e a interrompida é refeita.

- **Queda de rede ou do computador.** Rode de novo. As respostas já recebidas estão em `brutos/`. Arquivos temporários ocultos (`.<nome>.<aleatório>.tmp`) que sobrarem de uma morte abrupta são inofensivos e podem ser apagados.
- **Clone interrompido.** O clone é feito em `work/<repo>.partial` e só então renomeado. Na próxima execução o pipeline apaga o `.partial` anterior e clona de novo.
- **Rate limit esgotado em todos os tokens.** O pipeline espera o reset sozinho. Se as esperas estourarem o limite (`github.max_rate_limit_waits`), a unidade falha com `TransientError` e basta rodar de novo mais tarde.
- **Etapa abortada por `ContractViolation`.** Leia a mensagem (`<etapa> aborted: ...`). Ela aponta o arquivo ou a chave com problema. Corrija o dado e rode de novo.
- **Erro de configuração (código 2).** Corrija o `revarq.toml`, a variável de ambiente ou a instalação da ferramenta que faltou e rode de novo. Nada foi perdido.
