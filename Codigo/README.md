# revarq

Pipeline de coleta e análise do piloto do estudo "atividade de revisão de código × acoplamento entre módulos". Ele sorteia repositórios do GitHub (Java, TypeScript e Python), coleta releases e pull requests, extrai as dependências entre arquivos, calcula as métricas (SAR, instabilidade, ΔI) e responde às perguntas de pesquisa RQ1 a RQ4 com tabelas e gráficos.

Cada etapa é um comando (`revarq-*`). As etapas só se comunicam por arquivos CSV, e rodar uma etapa de novo é seguro: ela retoma de onde parou e não duplica linhas.

A definição do estudo (critérios C1 a C12, janelas, contrato de dados e decisões D1 a D8) está em [`../Artefatos/plano_piloto.md`](../Artefatos/plano_piloto.md). Estas páginas descrevem o que o código faz hoje.

## Estado do projeto

> **O pipeline já foi executado sobre dados reais do GitHub.** Os dados coletados, as métricas (`dados/metricas/`), as tabelas de análise (`dados/analise/`), os gráficos (`dados/graficos/`) e os logs de validação (`dados/logs/`) estão versionados no repositório. O piloto cobre 46 repositórios e 920 PRs; as respostas a RQ1 a RQ4 estão em [`../Artefatos/respostas_rqs.md`](../Artefatos/respostas_rqs.md), e a forma de ler cada tabela está em [`docs/analise.md`](docs/analise.md). Para reproduzir só as métricas e a análise (etapas 10 e 11) não é preciso rede nem os arquivos de arestas: basta rodar `revarq-compute-metrics` e `revarq-analyze`. Os arquivos de arestas (ver "Dados") só são necessários para refazer as etapas 5 a 9. Ao rodar o pipeline de novo com outros repositórios, leia os arquivos em `logs/`.

## Requisitos

- Python 3.12 ou mais novo.
- [uv](https://docs.astral.sh/uv/) para instalar as dependências.
- git, para clonar os repositórios analisados.
- Java (um JRE basta) e o JAR do Depends, para os repositórios Java.
- Node.js `^22 || ^24 || >=26` (com `npx`), para os repositórios TypeScript.
- Um ou mais tokens de acesso do GitHub, para as etapas 1, 2 e 4.

Java e Node só são necessários para as linguagens que você for processar. A instalação dos extratores está na página de extratores. Um contêiner com tudo isso está descrito na página do Docker.

## Instalação

Dentro do diretório `Codigo/`:

```bash
uv sync --extra dev
```

Os comandos `revarq-*` ficam disponíveis com `uv run`:

```bash
uv run revarq-select-repos --help
```

## Configuração

Copie o exemplo para `revarq.toml` (o arquivo é ignorado pelo git) e ajuste pelo menos `run.member`, o integrante (`P1` a `P6`) dono dos arquivos `_Pn`:

```bash
cp revarq.example.toml revarq.toml
```

Os tokens do GitHub vêm da variável de ambiente cujo nome está em `github.tokens_env` (padrão `GITHUB_TOKENS`). Com mais de um token, separe-os por vírgula. Tokens repetidos são recusados.

```bash
export GITHUB_TOKENS="SEU_TOKEN_1,SEU_TOKEN_2"
```

O token não vai para os arquivos de `brutos/` (só método, URL, corpo e resposta são gravados) e a leitura dos tokens não o coloca em mensagens de erro. O código só envia consultas de leitura (GET na API REST e consultas na GraphQL) e não pede escopos específicos. Não conferimos quais escopos o GitHub exige para as consultas usadas.

Seções de `revarq.example.toml`:

| Seção | O que configura |
|---|---|
| `[run]` | Integrante (`member`), pasta de dados (`data_dir`), semente dos sorteios (`seed`, padrão 42) e, opcionalmente, o arquivo da tabela de `tipo_pr` (`pr_type_table`, ver `tipo_pr.example.toml`). |
| `[storage]` | Backend de armazenamento (`adapter`). Só existe `csv`. |
| `[github]` | Variável dos tokens, URLs da API, piso de rate limit, tentativas, tempo limite, tamanho da página de PRs. Subseções `[github.strategies]` (qual API cada consulta usa) e `[github.manifest_files]` (arquivos de build do critério C2). |
| `[extractors]` | Caminho do JAR do Depends, memória da JVM, versões do dependency-cruiser e do TypeScript, executáveis e tempos limite. |
| `[selection]` | Quantos repositórios buscar, titulares, reservas, releases, PRs e PRs da amostra de ΔI. |
| `[criteria]` | Limiares dos critérios C1 a C12. |
| `[bots]` | Logins extras tratados como bot. |

Se o arquivo não existe, tem chave faltando ou valor inválido, o comando termina com o código 2 e a mensagem aponta a chave.

`run.data_dir` é relativo ao arquivo de configuração. No exemplo, `../dados`: as pastas abaixo são criadas dentro dele, então os CSVs do contrato ficam em `../dados/dados/`. Para evitar o nome repetido, troque `data_dir` por outro nome.

## Mapa das 11 etapas

`Pn` é o sufixo do integrante (`P1` a `P6`). Todas as etapas aceitam `--config`, `--only` e `--force`. As etapas 8 a 11 aceitam as opções mas as ignoram e avisam em stderr. Os detalhes de cada uma estão na página de etapas.

| # | Script | Lê | Escreve |
|---|---|---|---|
| 1 | `revarq-select-repos` | API do GitHub (busca, metadados, tags e PRs) | `dados/selecao_candidatos_Pn.csv` e os seis `dados/repos_P1.csv` a `repos_P6.csv` |
| 2 | `revarq-collect-releases` | `repos_Pn.csv` e API | `dados/releases_Pn.csv` |
| 3 | `revarq-check-repo` | `repos_Pn.csv`, `releases_Pn.csv`, clones | `dados/repos_Pn.csv` (atualizado) |
| 4 | `revarq-collect-prs` | `repos_Pn.csv`, `releases_Pn.csv`, API, clones | `dados/pr_dados_Pn.csv` |
| 5 | `revarq-extract-edges` | `repos_Pn.csv`, `releases_Pn.csv`, `pr_dados_Pn.csv`, clones | `dados/arestas_Pn.csv` |
| 6 | `revarq-aggregate-coupling` | `repos_Pn.csv`, `releases_Pn.csv`, `arestas_Pn.csv`, clones | `dados/acoplamento_Pn.csv` |
| 7 | `revarq-compute-delta` | `repos_Pn.csv`, `pr_dados_Pn.csv`, `arestas_Pn.csv`, clones | `dados/delta_pr_Pn.csv` |
| 8 | `revarq-validate` | os seis `_Pn` do integrante e `logs/justificativas_Pn.txt` | `logs/validacao_Pn.txt` |
| 9 | `revarq-consolidate` | os arquivos `_P1` a `_P6` | `dados/*_consolidado.csv` e `dados/repos_final.csv` |
| 10 | `revarq-compute-metrics` | `dados/*_consolidado.csv` | `metricas/metricas_pr_consolidado.csv` e `metricas/metricas_release_consolidado.csv` |
| 11 | `revarq-analyze` | `metricas/*_consolidado.csv`, `dados/pr_dados_consolidado.csv`, `dados/repos_consolidado.csv` | `analise/rq*.csv` e `graficos/*.png` |

A etapa 1 roda uma vez para o grupo e grava os arquivos dos seis integrantes (o plano atribui a seleção ao P6). Cada integrante copia o seu `repos_Pn.csv` e roda as etapas 2 a 8 com o seu `run.member`. A consolidação (etapa 9) precisa dos arquivos dos seis na mesma pasta. As etapas 10 e 11 rodam sobre os consolidados.

## Rodando

> **Atenção: consumo de rate limit e de tokens.** As etapas 1, 2 e 4 fazem muitas requisições à API do GitHub, e as etapas 3 a 7 clonam repositórios com `git`. A etapa 1 avalia até 1.000 candidatos por linguagem. O pipeline controla o rate limit (troca de token e espera o reset, o que pode levar até uma hora por espera) e guarda toda resposta em `brutos/`, mas uma execução completa consome bastante da cota dos seus tokens. Teste antes com `--only` em um repositório.

A ordem das etapas (cada comando em um bloco, sempre dentro de `Codigo/`):

Para executar o fluxo inteiro sem acompanhar cada comando, use o orquestrador. Ele roda as
etapas na ordem correta, processa P1 a P6 em serie e grava o andamento em
`<run.data_dir>/logs/orquestrador.log`:

```bash
chmod +x scripts/run_pipeline.sh
./scripts/run_pipeline.sh revarq.toml
```

Se o shell do ambiente for Fish:

```fish
set -x GITHUB_TOKENS 'SEU_TOKEN_1,SEU_TOKEN_2'
chmod +x scripts/run_pipeline.fish
./scripts/run_pipeline.fish revarq.toml
```

O script nao altera `revarq.toml`: cria configuracoes temporarias para cada integrante. Se uma
etapa falhar por rede, rate limit ou uma unidade problematica, ela e tentada novamente ate duas
vezes; as unidades ja concluidas sao puladas pelo checkpoint. Para alterar o numero de novas
tentativas, use `REVARQ_RETRIES=0`, por exemplo. Nao execute duas instancias usando a mesma pasta
de dados. O script aguarda cada comando terminar antes de iniciar o seguinte: a etapa 1 libera
P1 a P6, cada integrante libera sua etapa seguinte, e as etapas 9 a 11 so iniciam depois da
validacao dos seis integrantes. Se uma etapa esgotar as tentativas, o pipeline para em vez de
rodar uma etapa dependente com dados incompletos; execute-o novamente para retomar pelos
checkpoints.

Para deixar a cadeia rodando apos fechar o terminal:

```fish
set -x GITHUB_TOKENS 'TOKEN_1,TOKEN_2,TOKEN_3'
mkdir -p ../dados/logs
nohup fish scripts/run_pipeline.fish revarq.toml \
  >../dados/logs/orquestrador-console.log 2>&1 &
set pipeline_pid $last_pid
disown $pipeline_pid
echo $pipeline_pid
```

O termino aparece como `pipeline completed` em `../dados/logs/orquestrador.log`. Para acompanhar:

```fish
tail -f ../dados/logs/orquestrador.log
```

```bash
uv run revarq-select-repos --config revarq.toml
```

```bash
uv run revarq-collect-releases --config revarq.toml
```

```bash
uv run revarq-check-repo --config revarq.toml
```

```bash
uv run revarq-collect-prs --config revarq.toml
```

```bash
uv run revarq-extract-edges --config revarq.toml
```

```bash
uv run revarq-aggregate-coupling --config revarq.toml
```

```bash
uv run revarq-compute-delta --config revarq.toml
```

```bash
uv run revarq-validate --config revarq.toml
```

Depois que os seis integrantes entregarem os arquivos validados:

```bash
uv run revarq-consolidate --config revarq.toml
```

```bash
uv run revarq-compute-metrics --config revarq.toml
```

```bash
uv run revarq-analyze --config revarq.toml
```

Para processar só um repositório (identificador `owner__name`, em minúsculas):

```bash
uv run revarq-collect-releases --config revarq.toml --only apache__kafka
```

### Códigos de saída

| Código | Significado |
|---|---|
| 0 | A etapa terminou sem falhas. |
| 1 | Alguma unidade falhou, a etapa abortou por dado inválido ou a validação reprovou. |
| 2 | Erro de configuração (arquivo ou chave inválida, token ausente, executável ausente) ou argumento inválido. |

Ao final, cada comando imprime uma linha de resumo (`<etapa>: N completed, N skipped, N failed`) e uma linha por unidade que falhou, com o motivo.

## Onde ficam os arquivos

Tudo fica abaixo de `run.data_dir`:

| Pasta | Conteúdo |
|---|---|
| `brutos/` | Respostas da API do GitHub, uma por requisição. Nunca edite. Ignorada pelo git. |
| `dados/` | CSVs do contrato por integrante (`_Pn`), os consolidados (`_consolidado`) e `repos_final.csv`. |
| `metricas/` | `metricas_pr_consolidado.csv` e `metricas_release_consolidado.csv`. |
| `analise/` | Tabelas das análises (`rq1_*.csv` a `rq4_*.csv`). |
| `graficos/` | Gráficos em PNG (`rq1_*.png` a `rq4_*.png`). |
| `logs/` | `execucao_Pn.log`, `progresso_Pn.csv`, `validacao_Pn.txt` e `justificativas_Pn.txt` (este último você escreve). |
| `work/` | Clones locais, um por repositório (`work/owner__name`). Não edite: o pipeline faz `checkout` forçado e `git clean` neles. |

## Testes e qualidade

Dentro de `Codigo/`, os mesmos comandos do CI:

```bash
uv run ruff check .
```

```bash
uv run ruff format --check .
```

```bash
uv run mypy
```

```bash
uv run pytest
```

O CI (`.github/workflows/ci.yml`) roda esses quatro comandos, com `pytest --cov=revarq --cov-fail-under=90`.

## Estrutura do código

```
Codigo/
  src/revarq/
    domain/       regras puras: modelos, critérios, métricas, validação
    ports/        interfaces (Protocols)
    application/  uma classe por etapa
    adapters/     CSV, GitHub, git, extratores, estatística
    factories/    escolha dos adapters e o Container
    config/       leitura do revarq.toml
    cli/          um comando fino por etapa
  tests/          unit, e2e (com fakes), fixtures
```

## Documentação

- [Arquitetura](docs/arquitetura.md): camadas, portas, factories e como criar um adapter novo.
- [Etapas](docs/etapas.md): o que cada uma das 11 etapas lê, escreve e decide.
- [Resiliência](docs/resiliencia.md): cadeia HTTP, checkpoint, `--force`, `--only` e o que fazer quando algo cai.
- [Análise](docs/analise.md): como rodar e interpretar as tabelas e os gráficos.
- [Extratores](docs/extratores.md): instalação e uso do Depends, do dependency-cruiser e do grimp.
- [Docker](docs/docker.md): contêiner opcional com todas as ferramentas.

## Dados

Os arquivos de arestas (`arestas_P*.csv` e `arestas_consolidado.csv`) são grandes
demais para o GitHub e estão no Dropbox, compactados em `.csv.gz`:

**Download:** https://www.dropbox.com/scl/fo/xdiinjznexdbueytou4x6/AFc6Y54xihlkGseMVa2oJbw?rlkey=rrgv204etenf9rija3mjzqkh7&st=74s5ez0n&dl=0

### Como usar

1. Baixe os arquivos do link acima para uma pasta local.
2. Confira a integridade (opcional, dentro da pasta dos `.gz`):
```bash
   sha256sum -c SHA256SUMS.txt
```
3. Descompacte para `dados/dados/`:
```bash
   gunzip -k arestas_*.csv.gz
   mv arestas_*.csv dados/dados/
```