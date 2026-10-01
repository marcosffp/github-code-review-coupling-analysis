# Design: pipeline de coleta e análise (revarq)

Data: 2026-10-01
Base: `Artefatos/plano_piloto.md` (decisões D1 a D8) e `Artefatos/TI_GQM_atualizado(1).docx` (RQ1 a RQ4).

## 1. Objetivo e escopo

Construir o pipeline completo descrito no plano piloto, do sorteio dos repositórios até a análise estatística das RQ1 a RQ4, como um pacote Python modular (`revarq`) com um script por etapa.

**Dentro do escopo:** código, testes unitários, documentação, CI e Dockerfile opcional.

**Fora do escopo:** executar o pipeline contra o GitHub ou em repositórios reais. Nenhuma coleta real é feita durante o desenvolvimento. Gráficos de slides e o PDF do relatório também ficam de fora. A etapa de análise gera tabelas e gráficos base, que o grupo usa para montá-los.

## 2. Decisões técnicas

| Tema | Decisão |
|---|---|
| Linguagem | Python ≥ 3.12 |
| Projeto | `Codigo/pyproject.toml` (PEP 621), gerenciado com **uv** (`uv.lock` versionado). Alternativa documentada: `python -m venv` + `pip install -e ".[dev]"` |
| Dependências de runtime | `httpx` (HTTP), `grimp` (extrator Python), `scipy`, `statsmodels`, `matplotlib` (análise) |
| Dependências de dev | `pytest`, `pytest-cov`, `mypy`, `ruff` |
| Nomes no código | Inglês. Colunas dos CSVs em português, exatamente como no contrato (seção 3 do plano piloto), mapeadas só nos schemas do adapter de storage |
| Documentação | Português, em `Codigo/README.md` e `Codigo/docs/` |
| Estilo | Clean code: funções pequenas com responsabilidade única. Visibilidade explícita: público sem prefixo, privado com `_`. `__all__` em todo módulo. Tipagem completa (`mypy --strict`) e `ruff` (lint + format) |
| GitHub | GraphQL e REST, cada porta com a estratégia escolhida por config e uma factory |
| Extratores | Ferramentas locais via subprocess (Depends, dependency-cruiser) e grimp como biblioteca, com Dockerfile opcional |
| Commits | Conventional Commits, sem trailer `Co-Authored-By` |

## 3. Arquitetura

Arquitetura hexagonal (portas e adapters) com composição feita em factories.

```
Codigo/
  pyproject.toml  uv.lock  README.md  revarq.example.toml  tipo_pr.example.toml  Dockerfile
  .github/workflows/ci.yml          (na raiz do repo)
  src/revarq/
    domain/
      models/        entidades imutáveis (dataclasses frozen, slots)
      rules/         regras puras (bots, tags estáveis, janelas, elegibilidade, tipo_pr, arquivos de produção, módulos)
      criteria/      critérios de aceite C1 a C12 (um por classe)
      metrics/       I, ASI, DR, TI, AR, normalização min-max, SAR, ΔI
      sampling/      SeededSampler
      validation/    regras de validação da seção 3.9 (uma por classe)
      errors.py      TransientError, PermanentError, ContractViolation
    ports/           Protocols (interfaces)
    application/     casos de uso, um por etapa
    adapters/
      storage/csv/   CsvRecordWriter, CsvRecordReader, schemas, AtomicFileWriter
      github/http/   HttpTransport, RetryingClient, RateLimitedClient, RawResponseArchive, CachingClient, GraphQLClient, RestClient
      github/graphql/ adapters das portas do GitHub via GraphQL
      github/rest/   adapters das portas do GitHub via REST
      vcs/git/       GitCliCheckout
      runner/        SubprocessRunner
      extractors/    DependsExtractor, DependencyCruiserExtractor, GrimpExtractor
      modules/       MavenGradleLayout, TsWorkspaceLayout, PythonTopLevelLayout
      progress/      CsvProgressStore
      logging/       FileRunLogger
      stats/         ScipyStatisticalTests, MatplotlibChartRenderer
      system/        SystemClock, SystemSleeper
    factories/       StorageFactory, GitHubSourceFactory, ExtractorFactory, ModuleLayoutFactory, Container
    config/          leitura e validação de revarq.toml e tipo_pr.toml
    cli/             um entrypoint fino por etapa e opções comuns
  tests/
    unit/            espelha src/revarq/
    fakes/           um fake por porta, compartilhado
    fixtures/        respostas JSON do GitHub e saídas dos extratores
```

### 3.1 Regras de dependência

- `domain` não importa nenhum outro pacote interno.
- `application` importa só `domain` e `ports`.
- `adapters` implementam `ports` e podem importar `domain`.
- Só `factories` e `cli` conhecem adapters concretos.

Essas regras são verificadas por um teste de arquitetura (`tests/unit/test_architecture.py`) que inspeciona os imports.

### 3.2 Portas

| Porta | Responsabilidade |
|---|---|
| `RecordWriter[T]` / `RecordReader[T]` | Gravar e ler registros de um tipo (a porta de "onde salvar") |
| `RepositorySearch` | Buscar repositórios candidatos por linguagem e estrelas |
| `RepositoryInfoSource` | Metadados de um repo: fork, arquivado, espelho, estrelas, total de PRs mergeados, último commit, linguagem principal |
| `ReleaseSource` | Tags com SHA e data do commit |
| `PullRequestSource` | PRs mergeados num intervalo, com reviews, comentários, commits e arquivos |
| `RepositoryCheckout` | Clonar o repo e fazer checkout de um SHA, devolvendo o caminho local |
| `CommandRunner` | Executar um comando externo com timeout |
| `DependencyExtractor` | Gerar as arestas arquivo→arquivo de um checkout |
| `ModuleLayoutDetector` | Listar os módulos (D2) de um checkout e mapear arquivo → módulo |
| `ProgressStore` | Marcar e consultar o status `(etapa, unidade)` |
| `RunLogger` | Registrar sorteios, falhas e motivos em `logs/` |
| `Clock` / `Sleeper` | Tempo atual e espera (para testar rate limit e retry) |
| `StatisticalTests` | Spearman, regressão, teste de tendência e descritivas |
| `ChartRenderer` | Gerar os gráficos da análise |

### 3.3 Strategy + factory

- **Storage:** `StorageFactory.writer_for(schema)` e `reader_for(schema)` escolhem o adapter pela chave `storage.adapter` (`"csv"`). Para adicionar um banco de dados, basta criar `adapters/storage/<nome>/` implementando as duas portas e registrar o nome na factory. Nenhum caso de uso muda.
- **GitHub:** `GitHubSourceFactory` devolve cada porta com a estratégia configurada (`github.strategies.pull_requests = "graphql"`, `releases = "rest"` etc.). Nesta entrega a implementação é: GraphQL para `PullRequestSource` e `RepositoryInfoSource`, REST para `ReleaseSource` e `RepositorySearch`. A factory já aceita as duas chaves para cada porta. Pedir uma estratégia ainda não implementada gera um erro claro de configuração.
- **Extratores:** `ExtractorFactory.for_language(lang)` → Depends (java), dependency-cruiser (typescript) ou grimp (python).
- **Módulos:** `ModuleLayoutFactory.for_language(lang)` → Maven/Gradle, workspaces TS ou pacotes Python de 1º nível.
- **Composição:** `Container` monta todas as dependências a partir da config. Os CLIs só pedem o caso de uso ao container.

### 3.4 Schemas do storage

Cada arquivo do contrato tem um schema declarativo: nome base (`pr_dados`), colunas em ordem, chave e um formatador por coluna. Os formatadores são reutilizáveis:

| Formatador | Regra |
|---|---|
| `utc_datetime` | ISO 8601 em UTC com sufixo `Z` |
| `ratio` | 4 casas decimais, ponto decimal |
| `hours` | 2 casas decimais |
| `integer` | Inteiro sem casas |
| `semicolon_list` | Itens separados por `;` |
| `sha` | Exige 40 caracteres |
| Qualquer valor ausente | Célula vazia (nunca `0`, `NA` ou `-`) |

Schemas: `repos`, `releases`, `pr_dados`, `arestas`, `acoplamento`, `delta_pr`, `metricas_pr`, `metricas_release`, `progresso`. Os arquivos por integrante são `<schema>_<Pn>.csv`, e os consolidados, `<schema>_consolidado.csv`.

### 3.5 Pastas de dados

Configuradas por `run.data_dir`, seguindo o plano: `brutos/` (JSON da API, nunca editado), `dados/`, `metricas/`, `analise/`, `graficos/`, `logs/` e `work/` (clones locais).

## 4. Configuração

`revarq.toml` (exemplo versionado em `revarq.example.toml`):

```toml
[run]
member = "P1"            # integrante
data_dir = "../dados_pipeline"
seed = 42

[storage]
adapter = "csv"

[github]
token_env = "GITHUB_TOKEN"
rate_limit_floor = 100   # abaixo disso, espera o reset
max_retries = 5
[github.strategies]
repository_search = "rest"
repository_info = "graphql"
releases = "rest"
pull_requests = "graphql"

[bots]
extra_logins = ["dependabot", "renovate", "github-actions"]

[pilot]                  # parâmetros do piloto (seção 1.1 e 1.3)
releases_per_repo = 6
prs_per_repo = 20
delta_prs_per_repo = 3
repos_per_language = 20
reserves_per_language = 4
min_stars = 1000
min_merged_prs_total = 500
active_months = 6
min_merged_prs_24m = 100
min_distinct_reviewers = 5
min_reviewed_ratio = 0.5
max_bot_ratio = 0.5
min_prs_per_window = 2
min_merged_at_ratio = 0.8
min_modules = 5

[extractors.java]
depends_jar = "/opt/depends/depends.jar"
java_heap = "4g"
timeout_s = 1800
[extractors.typescript]
depcruise_bin = "depcruise"
timeout_s = 1800
[extractors.python]
timeout_s = 1800
```

`tipo_pr.toml` guarda a tabela de mapeamento da D5 (prefixos de título e labels para `feat`, `fix`, `refactor`, `chore`). O título tem precedência sobre o label, e o fallback é `other`.

## 5. Etapas

Os scripts se comunicam só pelos arquivos. Toda etapa aceita as opções comuns `--config PATH`, `--only REPO_ID` (repetível) e `--force`.

| # | Script | Caso de uso | Lê | Escreve |
|---|---|---|---|---|
| 1 | `revarq-select-repos` | `SelectRepositories` | API | `repos_Pn.csv` de cada integrante |
| 2 | `revarq-collect-releases` | `CollectReleases` | repos | `releases_Pn.csv` |
| 3 | `revarq-check-repo` | `CheckRepository` | repos, releases | `repos_Pn.csv` (C11, C12, promoção de reserva) |
| 4 | `revarq-collect-prs` | `CollectPullRequests` | repos, releases | `pr_dados_Pn.csv` |
| 5 | `revarq-extract-edges` | `ExtractEdges` | releases, pr_dados | `arestas_Pn.csv` |
| 6 | `revarq-aggregate-coupling` | `AggregateCoupling` | arestas, releases | `acoplamento_Pn.csv` |
| 7 | `revarq-compute-delta` | `ComputeDelta` | arestas, pr_dados | `delta_pr_Pn.csv` |
| 8 | `revarq-validate` | `ValidateData` | arquivos `_Pn` | `logs/validacao_Pn.txt`, saída ≠ 0 se reprovar |
| 9 | `revarq-consolidate` | `Consolidate` | todos os `_Pn` | `*_consolidado.csv` |
| 10 | `revarq-compute-metrics` | `ComputeMetrics` | consolidados | `metricas_pr.csv`, `metricas_release.csv` |
| 11 | `revarq-analyze` | `Analyze` | métricas, consolidados | `analise/*.csv`, `graficos/*.png` |

### 5.1 Selecionar repositórios (C1 a C10)

1. Para cada linguagem, `RepositorySearch` busca candidatos com `stars ≥ min_stars`, ordenados de forma estável.
2. Para cada candidato, aplica os critérios C1 a C10 em ordem. Cada critério é uma classe `RepositoryCriterion` com `code` e `evaluate(evidence) -> CriterionResult`. A `RepositoryEvidence` é montada só com os dados que os critérios pedem: metadados, releases e PRs mergeados das 5 janelas.
3. Para em C1–C10 o primeiro critério que falhar, registrando o código em `criterio_reprovado` (`status = rejeitado`). Os critérios são avaliados de forma preguiçosa, para não gastar API com repos já reprovados.
4. Com os aprovados, `SeededSampler` (semente `run.seed`) sorteia 24 por linguagem: 20 titulares e 4 reservas. O sorteio é registrado em `logs/`.
5. A distribuição segue a ordem do sorteio (posições ímpares para o primeiro da dupla, pares para o segundo), conforme a tabela 2.1, e gera um `repos_Pn.csv` por integrante.

### 5.2 Coletar releases

1. `ReleaseSource` lista as tags. `StableTagPolicy` descarta `rc`, `alpha`, `beta`, `snapshot`, `pre`, `preview`, `dev` e milestones (`M1`), sem diferenciar maiúsculas.
2. Ordena por data do commit (UTC) e pega as 6 mais recentes consecutivas → `R0` (mais antiga) a `R5`.
3. `WindowAssigner` define `Ww = (R(w−1), R(w)]` para w de 1 a 5.

### 5.3 Checar repositório (C11, C12)

1. `RepositoryCheckout` clona o repo e faz checkout da R5.
2. C11: `ModuleLayoutDetector` da linguagem precisa encontrar ≥ `min_modules` módulos de produção.
3. C12: o `DependencyExtractor` da linguagem precisa rodar sem erro.
4. Se falhar, `status = falha_extrator` (C12) ou `rejeitado` com `criterio_reprovado = C11`, e a próxima reserva do integrante é promovida a titular.

### 5.4 Coletar PRs

1. `PullRequestSource` traz os PRs mergeados na branch principal com `merged_at` entre R0 e R5.
2. `WindowAssigner` atribui a janela de cada PR.
3. `PullRequestEligibility` aplica a seção 1.4 em ordem: autor não é bot, ≥ 1 revisor humano diferente do autor e ≥ 1 arquivo de produção (`ProductionFileClassifier`).
4. `SeededSampler` sorteia 20, cerca de 4 por janela. Se uma janela tiver menos, o restante vem das outras.
5. Para cada PR sorteado, as métricas diretas saem das regras de domínio:
   - `n_revisores`: humanos distintos com review ou comentário de revisão, sem o autor.
   - `n_comentarios`: comentários inline, reviews com texto e comentários da conversa, sem bots (D3).
   - `n_iteracoes`: commits com data posterior ao primeiro review enviado (D4).
   - `tempo_merge_h`, `arquivos_alterados`, `arquivos_discutidos` (caminhos distintos com comentário inline humano), `linhas_alteradas`.
   - `tipo_pr` via `PullRequestTypeClassifier` (D5).
   - `modulos_tocados` e `total_modulos`, a partir do layout de módulos na release que fecha a janela.
6. Dos 20, sorteia 3 com `n_modulos_tocados ≥ 1` → `amostra_delta = 1`.

### 5.5 Extrair arestas

1. Lista os SHAs: as 6 releases e `parent_sha`/`merge_commit_sha` dos PRs com `amostra_delta = 1`.
2. Para cada SHA: checkout, extrator da linguagem, filtro de arestas internas entre arquivos de produção e remoção de duplicadas.
3. A coluna `extrator` registra a ferramenta e a versão.

### 5.6 Agregar acoplamento

1. Mapeia cada arquivo para o seu módulo (layout D2 daquele SHA) e ignora arestas dentro do mesmo módulo.
2. `Ca` = módulos distintos que dependem deste; `Ce` = módulos distintos dos quais este depende.
3. `I = Ce / (Ca + Ce)`, vazio se `Ca + Ce = 0`.

Essa agregação é uma função de domínio única (`CouplingAggregator`), reaproveitada pela etapa 7.

### 5.7 ΔI por PR

1. Para cada PR com `amostra_delta = 1`, agrega o acoplamento do sistema inteiro em `sha_pre` e em `sha_pos`.
2. `asi_pre`/`asi_pos` = média do `I` dos módulos tocados que têm `I` definido.
3. `delta_i = asi_pos − asi_pre` e `delta_relativo = abs(delta_i) / n_modulos_tocados`.
4. Se faltarem arestas de algum SHA ou nenhum módulo tocado tiver `I` definido, `status_calculo = falha` e o motivo vai para `logs/`.

### 5.8 Validar

Cada regra da seção 3.9 é uma classe `ValidationRule` com `check(dataset) -> list[Violation]`. `ValidateData` roda todas, escreve o relatório e devolve o código de saída. Para adicionar uma regra, basta criar a classe e registrar na lista.

### 5.9 Consolidar

Junta os `_Pn` de cada schema, verifica chaves duplicadas entre integrantes e grava `*_consolidado.csv`.

### 5.10 Métricas

- `dr = n_comentarios / arquivos_alterados`
- `ti = n_iteracoes / dias_abertos`, com `dias_abertos = max(tempo_merge_h / 24, 1)` (D6)
- `ar = arquivos_discutidos / arquivos_alterados`
- `sar = 0,25 × (norm(dr) + norm(ti) + norm(ar) + norm(n_revisores))`, com min-max sobre todos os PRs consolidados (D1). Se `max = min`, `norm = 0`.
- `modulos_prop = n_modulos_tocados / total_modulos`
- `metricas_release`: `asi` (média de `I` definido), `delta_i_release` (vazio em R0) e `sar_medio_periodo` (média do SAR dos PRs da janela, vazio em R0).

### 5.11 Análise estatística

- **RQ1:** descritivas por métrica (n, média, desvio, mínimo, quartis, máximo, assimetria) e concentração (fração da atividade nos 20% de PRs com maior SAR), no geral e por linguagem, mais histogramas.
- **RQ2:** ASI por release por repo, ΔI por release, teste de tendência de Mann-Kendall por repo e resumo por linguagem, mais gráfico de linhas.
- **RQ3:** Spearman entre SAR e `delta_i` e entre SAR e `delta_relativo`. Regressão OLS de `delta_relativo` sobre SAR com controles (`linhas_alteradas`, `modulos_prop`, `tipo_pr` como dummies). Gráfico de dispersão.
- **RQ4:** Spearman ρ(`sar_medio_periodo`, `delta_i_release`) sobre os pares (repo, janela) (D7), no geral e por linguagem, mais regressão linear complementar e dispersão.

Os resultados vão para `analise/rq<n>_*.csv` e `graficos/rq<n>_*.png`.

## 6. Resiliência

O princípio é que nenhuma falha perde trabalho já feito, e rodar de novo é sempre seguro (idempotência).

### 6.1 Camada HTTP

Decorators empilhados sobre a mesma interface `HttpClient`:

```
CachingClient → RawResponseArchive → RateLimitedClient → RetryingClient → HttpTransport (httpx)
```

- `RateLimitedClient` lê o orçamento restante da resposta (`X-RateLimit-Remaining`/`Reset` no REST, `rateLimit { remaining resetAt cost }` no GraphQL). Abaixo de `rate_limit_floor`, dorme até o reset. Respeita `Retry-After` (rate limit secundário).
- `RetryingClient` faz backoff exponencial com jitter em 5xx, timeout, erro de conexão e 403/429 de abuso, até `max_retries`. Um 4xx comum vira `PermanentError` sem retentar. Uma resposta GraphQL com `errors` é classificada como transitória (`RATE_LIMITED`, timeout) ou permanente (`NOT_FOUND`, sintaxe).
- `RawResponseArchive` grava cada resposta em `brutos/<repo_id>/<hash-da-requisição>.json`.
- `CachingClient` devolve a resposta de `brutos/` se ela já existir. Um re-run depois de uma queda quase não gasta rate limit.

### 6.2 Checkpoint e escrita atômica

- Unidade de trabalho: o repo (etapas 1 a 4, 6 e 7) ou o par repo + SHA (etapa 5).
- `ProgressStore` (`logs/progresso_Pn.csv`) registra `etapa, unidade, status, atualizado_em, motivo`.
- Os casos de uso usam um `UnitOfWorkRunner` genérico: pula unidades `ok`, executa as pendentes ou falhadas, grava os registros da unidade de uma vez e marca o status.
- `CsvRecordWriter` faz *upsert* pela chave do schema e grava em arquivo temporário seguido de `os.replace` (atômico). Rodar a mesma unidade duas vezes gera o mesmo arquivo.
- `--force` reprocessa as unidades selecionadas (todas, ou as de `--only`), mesmo se `ok`.

### 6.3 Isolamento de falhas

- `TransientError`: retentado pela camada HTTP. Se esgotar, a unidade fica `falha`.
- `PermanentError`: a unidade fica `falha`, o motivo vai para o log e o lote continua.
- `ContractViolation`: dado de entrada inválido ou bug. Aborta a etapa com mensagem clara.
- Falhas previstas no contrato viram dado: `status = falha_extrator` e `status_calculo = falha`.

### 6.4 Processos externos

`SubprocessRunner` aplica timeout e captura stdout/stderr. Timeout, falta de memória ou código de saída ≠ 0 viram `PermanentError` da unidade. Os clones ficam em `work/<repo_id>` e são reaproveitados entre as etapas.

### 6.5 Interrupção

O CLI captura `KeyboardInterrupt`/`SIGTERM`, descarta a unidade em andamento, deixa o progresso consistente e sai com código 130. Rodar de novo continua de onde parou.

## 7. Testes

- **pytest**, sem rede e sem processos externos reais.
- `tests/fakes/` tem um fake por porta, compartilhado.
- **Domínio:** testes parametrizados, cobrindo os casos de borda do contrato.
- **Adapters GitHub:** transporte fake com fixtures JSON. Cobrem paginação, rate limit, `Retry-After`, retry e erro permanente.
- **CSV:** `tmp_path`, conferindo cabeçalho, ordem, formatos, upsert e atomicidade.
- **Extratores:** parsing de saídas reais salvas em fixtures e montagem do comando via `FakeCommandRunner`. O grimp é testado com um pacote Python mínimo criado em `tmp_path`.
- **Casos de uso:** só com fakes, verificando registros escritos, progresso e falhas.
- **Arquitetura:** teste das regras de importação (3.1).
- **CI** (`.github/workflows/ci.yml`): `uv sync`, `ruff check`, `ruff format --check`, `mypy --strict src`, `pytest --cov` com mínimo de 90% em `domain` e `application`.

## 8. Documentação

| Arquivo | Conteúdo |
|---|---|
| `Codigo/README.md` | Visão geral, instalação (uv e venv/pip), configuração, ordem das etapas, comando de testes |
| `docs/arquitetura.md` | Camadas, portas, adapters, factories e passo a passo para criar um adapter novo (ex.: banco de dados) |
| `docs/etapas/NN-<script>.md` | Uma página por script: objetivo, entradas, saídas, comando, opções e exemplos |
| `docs/resiliencia.md` | Rate limit, retry, cache em `brutos/`, checkpoint, idempotência, `--force`/`--only`, como ler `logs/` |
| `docs/analise.md` | Como rodar a análise e como ler cada tabela e gráfico |
| `docs/extratores.md` | Instalação de Depends, dependency-cruiser e grimp, e uso do Dockerfile |

## 9. Entrega em stacked PRs

- Branch base `feat/pipeline`, criada a partir de `master`. O PR 000 (este spec) aponta para `feat/pipeline` e cada PR seguinte aponta para o anterior.
- Branches `pipeline/NNN-<slug>`.
- Um PR por unidade (uma classe, função, porta, adapter, CLI ou página de doc) com os seus testes. Cada PR passa no CI isoladamente.
- Ordem: scaffold e CI → modelos de domínio → regras → critérios → métricas → validação → portas → fakes → adapters → factories e config → casos de uso → CLIs → análise → documentação → Dockerfile.
- Títulos em Conventional Commits. Descrição em português com contexto, o que muda, como testar e `Stack: NNN`.
- Sem `Co-Authored-By` nos commits.
