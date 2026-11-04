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
| `RetryingClient` | Repete falhas temporárias com backoff exponencial e jitter. Uma resposta 200 cujo corpo não é JSON válido (por exemplo uma página HTML de um proxy) também é tratada como falha temporária. |
| `HttpTransport` | O único ponto que fala com a rede (`httpx`). Tempo limite de `github.timeout_seconds`; erro de conexão ou de tempo limite vira `TransientError`. |

### Cache e arquivo bruto (`brutos/`)

Cada resposta fica em `brutos/<escopo>/<hash>.json`. O escopo é o `owner__name` do repositório nas consultas GraphQL e `search-<linguagem>` na busca de repositórios. O hash é o SHA-256 do método, da URL e do corpo da requisição; os cabeçalhos (e portanto o token) não entram. O arquivo guarda o pedido (método, URL e corpo), o status, o corpo da resposta e o cabeçalho `Link`, que é o que permite paginar a busca de repositórios também a partir do cache. Os demais cabeçalhos (limite de uso, autenticação, cookies) nunca são gravados. A gravação é atômica. A pasta `brutos/` é ignorada pelo git e nunca deve ser editada.

Consequências:

- **Rodar de novo quase não gasta rate limit.** Uma consulta já feita sai do disco.
- **O cache não expira.** Uma execução tardia reaproveita respostas antigas, por exemplo estrelas e PRs da data da primeira coleta. Para buscar de novo, apague o arquivo ou a pasta do escopo (por exemplo `brutos/apache__kafka/`).
- Um arquivo ilegível ou que não é um objeto JSON em `brutos/` falha com `corrupted archive file <caminho>` (erro permanente). Apague o arquivo e rode de novo.
- Respostas com erro (status que não é 2xx ou com `errors`) nunca são gravadas, então nunca ficam em cache.

> **Arquivos de `brutos/` gravados antes do cabeçalho `Link` ser guardado** (versões antigas do pipeline) valem como respostas sem `Link`, e a busca de repositórios pararia na primeira página. Se existir um `brutos/search-<linguagem>/` antigo, apague essas pastas antes de rodar a etapa 1 de novo. Em uma pasta `brutos/` nova isso não acontece.

### Rate limit (por token e por recurso)

Os tokens vêm de `GITHUB_TOKENS` (ou do nome em `github.tokens_env`), separados por vírgula. O `RateLimitedClient` acrescenta o cabeçalho `Authorization` e mantém um orçamento por **token e recurso**. Os recursos são `search` (`/search/...`), `graphql` (`/graphql`) e `core` (o resto da API REST). Ele lê o orçamento restante dos cabeçalhos `x-ratelimit-remaining`, `x-ratelimit-reset` e `x-ratelimit-limit`.

- **Escolha do token.** Usa o primeiro token da lista com orçamento acima do piso. O piso é `github.rate_limit_floor` (padrão 100), limitado a um décimo do limite do recurso (a busca tem só 30 por minuto). Um token cujo reset já passou volta a servir.
- **Todos abaixo do piso.** Espera até o reset mais próximo do recurso, mais 1 segundo (no mínimo 1 segundo). Uma espera maior que 3.660 segundos é considerada implausível e vira `TransientError`.
- **Limite de esperas por requisição.** `github.max_rate_limit_waits` (padrão 10). Estourado, o pedido falha com `TransientError` (`rate limit wait budget exhausted`). O valor `0` desliga esse limite e deixa o pedido esperando até o GitHub liberar a cota.
- **Resposta limitada** (403 ou 429 com orçamento zerado, com `Retry-After` ou com a mensagem de limite secundário; ou 200 com erro `RATE_LIMITED` do GraphQL e orçamento zerado; ou 200 que traz só a mensagem de limite secundário, sem `data`): respeita `Retry-After`; no limite secundário espera 60 segundos, dobrando a cada ocorrência seguida até 900 segundos; se o reset informado já passou, espera 60 segundos; senão, tenta logo com outro token.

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
| `ConfigurationError` | Configuração inválida ou ausente, token ausente, token rejeitado (401), executável ausente (`npx`, `git`), backend desconhecido | Aborta o comando e imprime `configuration error: <mensagem>` em stderr | 2 |

Detalhes:

- Dentro de uma unidade, dado ruim de um repositório (`ContractViolation`) é convertido em `PermanentError` daquela unidade nas etapas 2 a 7 e nas etapas da medição nova. Assim um repositório com problema não derruba o lote.
- Na etapa 1, o repositório indisponível e o dado ruim viram candidatos rejeitados (`INDISPONIVEL` e `ERRO_DADOS`) e a unidade conclui.
- Falhas previstas no contrato viram dado: `status = falha_extrator` (C12) e `status_calculo = falha` (ΔI).
- Uma falha ao gravar o próprio checkpoint aborta a etapa de propósito, para nunca perder o controle do que foi feito.
- Um erro de programação (qualquer outra exceção) não é capturado: o comando termina com o traceback do Python.

## Processos externos

O `SubprocessRunner` é o único ponto que cria processos (`git`, `npx` e o worker do grimp). Ele aplica o tempo limite (`extractors.command_timeout_seconds` para os extratores e `extractors.clone_timeout_seconds` para o git, ambos 1.800 segundos no exemplo) e, ao estourar, mata o grupo de processos. Código de saída diferente de zero e tempo limite viram `PermanentError` da unidade, com as últimas 20 linhas do stderr no motivo. Executável não encontrado vira `ConfigurationError`.

O git roda sem perguntas (`GIT_TERMINAL_PROMPT=0`), e o ambiente herdado perde as variáveis que prendem o git a outro repositório (`GIT_DIR`, `GIT_WORK_TREE` e semelhantes). Os clones ficam em `work/owner__name` e são reaproveitados entre as etapas.

### Portão e repetição do git

Só o `checkout` usa a rede (clone parcial, `fetch` do SHA e blobs buscados sob demanda). O decorator `ResilientCheckout` (`adapters/vcs/git/resilient_checkout.py`) envolve o `GitCliCheckout` e faz duas coisas, sem mexer em `tracked_files` nem nos extratores, que seguem em paralelo:

- **Portão.** Um semáforo deixa no máximo `extractors.git_concurrency` checkouts (de 1 a 16, padrão 2) em andamento ao mesmo tempo. Com `--jobs 4` ou mais, isso evita dezenas de conexões simultâneas.
- **Repetição.** O git falha com `PermanentError` ("git exited with 128: ..."), e a mensagem decide: se descreve uma falha passageira de rede (`Connection reset`, `kex_exchange_identification`, `Could not read from remote repository`, `early EOF`, `RPC failed`, `Connection timed out`, `the remote end hung up unexpectedly`, 5xx ou 429), o checkout é repetido até `extractors.git_retries` tentativas no total (de 1 a 10, padrão 3; 1 não repete). A espera dobra a cada tentativa (1 s, 2 s, ... até 30 s, com jitter) e acontece fora do portão. Repositório inexistente, falha de autenticação, SHA inválido e tempo limite não são repetidos. Esgotadas as tentativas, o último erro sobe sem alteração.

Reescrever `https://github.com/` para SSH com `url.<base>.insteadOf` no `~/.gitconfig` torna mais provável o GitHub resetar muitas conexões SSH simultâneas, o que aparece como `kex_exchange_identification: Connection reset by peer`. Se acontecer, reduza `git_concurrency`.

## Checkpoint por unidade

Cada etapa divide o trabalho em unidades (veja a tabela de unidades na página de [etapas](etapas.md)) e registra o resultado de cada uma em `logs/progresso_Pn.csv` (com `storage.adapter = "sqlite"`, na tabela `progresso` de `revarq_Pn.sqlite`, com as mesmas colunas):

| Coluna | Conteúdo |
|---|---|
| `etapa` | Nome da etapa, por exemplo `collect-releases` |
| `unidade` | Por exemplo `apache__kafka`, `apache__kafka@R3`, `apache__kafka@W07` (snapshot de uma janela fixa) ou `apache__kafka#1234` |
| `status` | `ok` ou `falha` |
| `atualizado_em` | Data e hora em UTC |
| `motivo` | O erro, quando `falha` |

O fluxo de cada unidade: se o status é `ok` e não há `--force`, pula; senão executa, grava os registros da unidade e só então marca `ok`. Se a unidade falha por `TransientError` ou `PermanentError`, marca `falha` com o motivo. Uma unidade `falha` é tentada de novo na execução seguinte, sem precisar de `--force`.

**Custo constante.** Cada marca **acrescenta uma linha** ao fim do arquivo (com `fsync`), sem reescrevê-lo, e o arquivo é lido uma única vez, para um índice em memória em que a última linha de cada `(etapa, unidade)` vale. O custo de `mark` e de `status_of` não cresce com o número de unidades. Por isso o arquivo pode ter, durante a execução, mais de uma linha para a mesma unidade; ao fim do comando (e na abertura, se for preciso) ele é compactado de forma atômica, ordenado pela chave e com uma linha por unidade, então o arquivo final é o mesmo com qualquer `--jobs`. O formato (cabeçalho e colunas) não mudou, e um arquivo antigo é lido normalmente. Se o processo cair no meio de uma gravação, a última linha fica incompleta; a retomada ignora só essa linha (a unidade é refeita). Essa descrição é a do adaptador CSV. No SQLite cada marca é um `upsert` por `(etapa, unidade)` em uma transação (também de custo constante), e não há arquivo para compactar.

## Gravação de um PR e retomada da coleta

A etapa 4 não grava o repositório inteiro no fim: grava **cada PR** assim que o monta, com as linhas de `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa` e `commits_pr` (porta `PullRequestStore.save`, sobre `StorageBackend.write_unit`). A garantia vale para os dois adaptadores e é a mesma: **um PR só aparece em `pr_dados` com todas as suas linhas filhas gravadas**. O que muda é como cada um a cumpre:

| Adaptador | Como grava um PR | Se cair ou falhar no meio |
|---|---|---|
| `sqlite` | As seis trocas (os cinco filhos e a linha do PR) numa única transação (`BEGIN IMMEDIATE`, modo WAL, `synchronous=FULL`). | Nada do PR fica: nem a linha do PR, nem filho. O banco continua como estava antes do PR. |
| `csv` | Um arquivo por vez, cada um trocado atomicamente (temporário e `os.replace`), na ordem: arquivos, reviews, comentários inline, comentários de conversa, commits e, **por último**, `pr_dados`. | Podem ficar linhas filhas sem a linha do PR (o PR conta como não coletado). A linha do PR nunca aparece antes dos filhos. A regra de validação `child_row_without_pull_request` as aponta. |

As linhas filhas de um PR são sempre **trocadas** (apagam-se as do PR e inserem-se as novas), nunca acumuladas, então refazer um PR que ficou pela metade não deixa sobra. No CSV cada gravação reescreve os arquivos inteiros (custo proporcional ao tamanho), por isso o SQLite é o adaptador indicado para o censo; o CSV continua disponível para repositórios pequenos e testes.

**Retomada.** Ao começar a unidade de um repositório, a etapa lê do armazenamento (não do `progresso_Pn.csv`) os números dos PRs já gravados e os passa à fonte (`known`): esses PRs não são completados (nenhuma requisição de paginação) nem montados de novo. Só os que faltam são gravados. Se a unidade cai ou falha no meio, os PRs gravados antes ficam, a unidade é marcada `falha` e a execução seguinte continua do que falta. A marca `amostra_delta`, que depende do repositório inteiro, é recalculada no fim sobre todos os PRs gravados e só reescreve `pr_dados` se alguma marca mudou, então o resultado final é o mesmo de uma execução sem interrupção. A busca (a página da consulta de PRs) é refeita, mas sai de `brutos/`.

`--force` apaga os PRs do repositório (as seis tabelas, a linha do PR primeiro) e coleta tudo de novo.

> As gravações de PR do mesmo integrante são serializadas por uma trava do adaptador, então com `--jobs` maior que 1 as gravações de repositórios diferentes acontecem uma de cada vez; o trabalho caro (rede, git) continua em paralelo.

## Checkpoint por snapshot e por PR (medição nova)

As etapas da medição nova usam unidades finas, cada uma com gravação atômica e retomada sem refazer o que já está gravado (as unidades estão na tabela da página de [etapas](etapas.md)):

- **Por snapshot** (`collect-snapshots` e `extract-snapshot-edges`, unidade `owner__name@W01`). Cada janela é uma unidade. Em `extract-snapshot-edges`, as arestas, os módulos do snapshot e o registro de não resolvidos são trocados juntos (`StorageSnapshotGraphStore`, sobre `write_unit`): no SQLite, uma só transação; no CSV, um arquivo por vez, com as arestas e os módulos primeiro e o registro de não resolvidos por último. Uma unidade só fica `ok` depois dessa gravação, e um snapshot que ficou pela metade (só possível no CSV) é refeito; a regra `unresolved_ratio_within_limit` acusa um snapshot sem o registro completo, e `aggregate-module-windows` não gera linha para uma janela sem `snapshot_modulos`.
- **Por PR** (`extract-pr-edges`, unidade `owner__name#1234`). Os PRs de um repositório são processados em lotes de 50, na ordem do merge. Cada lote grava primeiro `pr_arestas` e depois só as linhas de `pr_dados` cuja marca `cria_ou_remove_modulo` mudou, e cada gravação é atômica; não há transação entre as duas tabelas. Como a unidade de PR só é marcada `ok` depois das duas gravações, uma queda no meio faz o PR ser refeito, e a regravação é por chave. A retomada pula os PRs `ok` e refaz os `falha`; um PR cuja extração falha (commit ausente, arquivo ilegível) vira linha `falha` em `pr_arestas` e unidade `falha`, sem derrubar o repositório.
- **Por repositório** (`define-modules`, `aggregate-module-windows`, `validate-diff-local`, unidade `owner__name`). Substituem as linhas do repositório. No `validate-diff-local`, um PR que falha vira linha `falha`, o repositório fica `falha` no checkpoint e as demais linhas ficam gravadas; a retomada pula os repositórios `ok`.

`--force` refaz as unidades escolhidas. Mudar o layout (`define-modules --force`) não invalida sozinho as etapas que o usaram: refaça-as também. Com `--jobs` maior que 1 os repositórios rodam em paralelo e os dados são os mesmos que com `--jobs 1` (menos `tempo_ms` de `pr_arestas`, que mede tempo de relógio).

## Controle de qualidade da coleta e metadados

Ao concluir cada repositório, a etapa 4 grava uma linha em `logs/qc_coleta_Pn.csv` que compara a soma das buscas do GitHub (`issueCount`) com os PRs que estão no armazenamento, e conta buscas no teto de 1.000 resultados, PRs truncados e PRs descartados por anomalia. A linha só tem `ok = 1` quando as contas fecham; a etapa 8 regrava a linha com a contagem atual do armazenamento e **reprova** (código 1) se algum repositório está com `ok = 0` ou, tendo PRs, não tem linha. O significado de cada coluna está na página de [etapas](etapas.md) (etapa 4). Como a busca é refeita a cada execução (a partir de `brutos/`), uma coleta retomada continua comparável com o total gravado. Se o repositório ganhar PRs entre duas execuções, o controle reprova e a saída é recoletar com `--force`.

Cada etapa, ao terminar (mesmo com unidades que falharam; não quando aborta), regrava `logs/metadados_Pn.json`. O arquivo existe para auditar a execução (qual código, quais ferramentas, quantas esperas por rate limit) e nunca contém o valor do token.

## Idempotência

Rodar uma etapa de novo é seguro por três motivos:

1. **Gravação por chave.** Os escritores substituem as linhas da unidade (`replace_matching`, por exemplo todas as linhas do repositório) e gravam as novas. Uma unidade refeita não duplica linhas, e o escritor recusa chaves repetidas.
2. **Gravação atômica.** No CSV, cada arquivo é escrito em um arquivo temporário (oculto, na mesma pasta, com nome `.<arquivo>.<aleatório>.tmp`) e trocado pelo definitivo com `os.replace`. Quem lê nunca vê um arquivo pela metade. No SQLite, cada troca de linhas é uma transação.
3. **Checkpoint.** Unidades `ok` são puladas.

O que não é atômico: gravar os registros e gravar o checkpoint são duas operações. Se o processo morrer entre elas, a unidade fica sem `ok` e será refeita, e como a gravação é por chave, o resultado é o mesmo.

> **Um processo por pasta de dados.** As travas descritas em "Threads dentro de um comando" valem só dentro de um processo. Rodar dois comandos ao mesmo tempo com o mesmo `run.member` e a mesma pasta de dados pode perder atualizações em `logs/progresso_Pn.csv` e nos CSVs. Rode uma etapa de cada vez por integrante. Integrantes diferentes têm arquivos `_Pn` diferentes e podem rodar ao mesmo tempo (`REVARQ_MEMBER_JOBS`), porque os repositórios sorteados de um integrante não são os de outro.

## Threads dentro de um comando (`--jobs`)

Com `--jobs N` (ou `jobs` em `[run]`), as etapas 1 a 7 e as da medição nova usam até `N` threads. A regra de ouro: com a mesma entrada, a saída é idêntica byte a byte, qualquer que seja `N`. Os mecanismos:

- **Grupos.** O executor de unidades (`UnitOfWorkRunner`) recebe uma função de grupo, que é o repositório. Unidades do mesmo grupo rodam em série, na ordem de entrada; grupos diferentes rodam em paralelo. Isso respeita a regra de uma única escrita por pasta de clone. As etapas 5 a 7 gravam uma vez por repositório, ao terminar o grupo, como na execução serial.
- **Travas.** Tudo o que as threads dividem passa por decoradores com trava: o checkpoint, o log, e cada leitor e escritor de CSV (`adapters/synchronized.py`). O pool de tokens e os contadores de métricas têm travas próprias. Nada mais é compartilhado: o que cada unidade calcula fica em variáveis locais.
- **Atualização do roster na etapa 3.** Ler o `repos_Pn.csv`, aplicar o resultado de um repositório, promover a reserva e regravar o arquivo é uma região crítica (uma trava do caso de uso): duas reprovações ao mesmo tempo promovem duas reservas diferentes, sempre na ordem do sorteio. O trabalho caro (checkout e extrator) fica fora da trava.
- **Ordem.** Os arquivos saem ordenados pela chave, e o resumo sai na ordem das unidades, não na ordem de término. A única coisa que depende de quem terminou primeiro é a ordem das linhas de `logs/execucao_Pn.log`, que por isso é a única parte da saída fora da garantia.
- **Erros.** Uma falha de unidade (`TransientError`, `PermanentError`) continua isolada: as outras unidades seguem. Um erro inesperado (um bug, ou a falha ao gravar o checkpoint) aborta a etapa: nenhuma unidade nova começa, as que estão rodando terminam, e o primeiro erro, na ordem de entrada, sobe como na execução serial.
- **Tokens.** Todas as threads usam o mesmo `TokenPool`, que escolhe o token e registra o orçamento sob uma trava. As esperas por rate limit e por retry acontecem fora da trava.

> **Com um só token, mais threads não aumentam o orçamento da API** (5.000 por hora por token). O ganho está nas etapas de extração e de verificação (3, 5, 6 e 7), que gastam CPU e disco, e não nas de busca (1, 2 e 4).

### Métricas HTTP

Os comandos que consultam o GitHub imprimem, depois do resumo, uma linha como esta:

```
http: 1280 requests (900 cache hits, 380 network), 4 retries (9.3s), 2 rate-limit waits (130.5s)
```

Ela vem de contadores no topo da cadeia HTTP, logo abaixo do `CachingClient` e nos dois `Sleeper` (o do retry e o do rate limit):

| Campo | Contador |
|---|---|
| `requests` | Pedidos que entraram na cadeia, atendidos ou não por `brutos/` |
| `cache hits` | `requests` menos `network`: pedidos respondidos por `brutos/` |
| `network` | Pedidos que passaram do `CachingClient` (cada um pode virar várias tentativas) |
| `retries` (segundos) | Esperas do `RetryingClient` e o total de segundos pedidos |
| `rate-limit waits` (segundos) | Esperas do `RateLimitedClient` (token abaixo do piso, `Retry-After`, limite secundário) e o total de segundos pedidos |

Como ler: numa execução nova, `network` é próximo de `requests`; numa repetição sobre `brutos/` cheia, `cache hits` é próximo de `requests` e quase não há esperas. Muitos `retries` apontam rede instável ou erros 5xx. Muitos `rate-limit waits` apontam que o orçamento dos tokens é o gargalo: aí o que ajuda é ter mais tokens, e não mais threads. Os segundos são somados por espera, então com várias threads esperando juntas o total pode passar do tempo de relógio. A linha não aparece nas etapas que não usam o GitHub.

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
| `execucao_Pn.log` | Texto, uma linha por evento, sempre acrescentada (nunca apagada). Formato: `2025-03-14T18:22:05Z INFO <mensagem>` ou `... FAILURE <unidade>: <motivo>`. Guarda a ordem dos sorteios, as promoções de reserva, os motivos das falhas e avisos como `only 1 eligible pull requests for the delta sample`. |
| `progresso_Pn.csv` | O checkpoint, descrito acima. |
| `validacao_Pn.txt` | O relatório da validação (`OK` ou uma linha por violação). Sobrescrito a cada execução. |
| `extratibilidade_Pn.csv` | A razão de imports não resolvidos por repositório, escrita pela validação quando há dados de snapshot (colunas na página de [etapas](etapas.md#extrair-as-arestas-de-cada-snapshot-extract-snapshot-edges)). |
| `justificativas_Pn.txt` | Escrito por você: repositórios com menos de 20 PRs coletados aceitos com justificativa. |
| `qc_coleta_Pn.csv` | Controle de qualidade da coleta de PRs, uma linha por repositório (veja a seção seguinte). CSV com os dois backends. |
| `metadados_Pn.json` | Metadados da execução (data, hash do código, versões das ferramentas, semente, **nome** da variável do token, contagens de requisições e esperas, unidades com falha). Sobrescrito a cada execução. |

O resumo do gate da extração local ao diff fica em `validacao/diff_local_resumo_Pn.csv`, fora de `logs/`.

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
- **Banco SQLite.** Enquanto um comando roda, aparecem `revarq_Pn.sqlite-wal` e `revarq_Pn.sqlite-shm` ao lado de `revarq_Pn.sqlite` (modo WAL do SQLite). Uma queda não deixa uma transação pela metade: o banco volta ao último estado confirmado. Para copiar ou compartilhar o banco, faça-o com nenhum comando rodando; para entregar dados ao grupo, prefira `revarq-export-csv` (comportamento geral do SQLite em modo WAL, não testado aqui).
- **Clone interrompido.** O clone é feito em `work/<repo>.partial` e só então renomeado. Na próxima execução o pipeline apaga o `.partial` anterior e clona de novo.
- **Rate limit esgotado em todos os tokens.** O pipeline espera o reset sozinho. Se as esperas estourarem o limite (`github.max_rate_limit_waits`), a unidade falha com `TransientError` e basta rodar de novo mais tarde. Com valor `0`, espera sem limite.
- **Etapa abortada por `ContractViolation`.** Leia a mensagem (`<etapa> aborted: ...`). Ela aponta o arquivo ou a chave com problema. Corrija o dado e rode de novo.
- **Erro de configuração (código 2).** Corrija o `revarq.toml`, a variável de ambiente ou a instalação da ferramenta que faltou e rode de novo. Nada foi perdido.

### Configuração do git do usuário

Os comandos `git` do pipeline rodam com `GIT_CONFIG_GLOBAL=/dev/null` e `GIT_CONFIG_NOSYSTEM=1`: a configuração global e a do sistema são ignoradas. Sem isso, um `url.git@github.com:.insteadOf https://github.com/` no `~/.gitconfig` troca o HTTPS por SSH, e o GitHub derruba conexões SSH simultâneas (`kex_exchange_identification: Connection reset`) quando se usa `--jobs` maior que 1. O pipeline só lê repositórios públicos, então não precisa de credenciais do git. Se um dia for necessário um proxy configurado no git, defina `HTTPS_PROXY` no ambiente.
