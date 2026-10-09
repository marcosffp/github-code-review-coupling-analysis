# Arquitetura

O código segue a arquitetura hexagonal (portas e adapters): as regras do estudo ficam no centro e não conhecem CSV, GitHub, git nem bibliotecas numéricas. Essas coisas entram por interfaces (portas) e são ligadas em um só lugar, o `Container`.

Voltar para o [README](../README.md).

## Camadas

```
            cli/                 um comando fino por etapa
              |
              v
          factories/             escolhem os adapters; Container monta tudo
           |      |
           |      +---------> config/      lê o revarq.toml
           v
        adapters/                CSV, GitHub (HTTP, GraphQL, REST), git,
           |                     extratores, módulos, estatística
           | implementam
           v
         ports/                  interfaces (Protocol)
           ^
           | usam
        application/             uma classe por etapa (casos de uso)
           |
           v
         domain/                 modelos, critérios, métricas, validação
```

| Pasta | O que tem |
|---|---|
| `domain/` | Modelos imutáveis (`models/`), regras puras (`rules/`), critérios C1 a C12 (`criteria/`), elegibilidade de PR (`eligibility/`), métricas (`metrics/`, `review_activity/`), sorteios (`sampling/`), regras de validação (`validation/`) e os erros (`errors.py`). |
| `ports/` | Interfaces `Protocol`, uma por responsabilidade externa. |
| `application/` | As etapas (`stages/`), a seleção (`selection/`), as análises (`analysis/`) e utilitários comuns, como o executor de unidades de trabalho (`unit_of_work.py`). |
| `adapters/` | As implementações das portas. |
| `factories/` | `StorageFactory`, `GitHubSourceFactory`, `ExtractorFactory`, `ModuleLayoutFactory`, `FrozenLayoutFactory` e o `Container`. |
| `config/` | Leitura e validação do `revarq.toml` e da tabela de `tipo_pr`. |
| `cli/` | Os 18 comandos (as 11 etapas do piloto, `collect-snapshots` e as cinco etapas da medição nova `define-modules`, `extract-snapshot-edges`, `extract-pr-edges`, `aggregate-module-windows` e `validate-diff-local`, mais `revarq-export-csv`) e as opções comuns (`common.py`). |

### Regras de dependência

O teste `tests/unit/test_architecture.py` lê os `import` de cada arquivo e falha se uma camada importar o que não pode:

| Camada | Não pode importar |
|---|---|
| `domain` | `ports`, `application`, `adapters`, `factories`, `config`, `cli` e as bibliotecas numéricas (numpy, pandas, scipy, statsmodels, matplotlib) |
| `ports` | `application`, `adapters`, `factories`, `config`, `cli` e as bibliotecas numéricas |
| `application` | `adapters`, `factories`, `config`, `cli` e as bibliotecas numéricas |
| `adapters` | `application`, `factories`, `cli` |

`factories`, `config` e `cli` não têm restrição nesse teste. Na prática, só `factories` e `cli` conhecem adapters concretos, e a biblioteca numérica só aparece em `adapters/analysis/`. O teste também confere que cada camada é um pacote Python. Importações são sempre absolutas (o `ruff` proíbe as relativas).

## Portas

| Porta (arquivo em `ports/`) | Responsabilidade | Adapter |
|---|---|---|
| `RecordReader`, `RecordWriter` (`storage.py`) | Ler e gravar registros: `read_all`, `replace_matching` (por predicado), `overwrite`; extensões opcionais do escritor, achadas com `getattr`: `replace_matching_many`, `append` (acrescentar sem reescrever; só o escritor CSV do checkpoint tem) e `upsert` (substituir por chave natural; só o SQLite tem) | `CsvRecordReader`, `CsvRecordWriter` e `SqliteRecordReader`, `SqliteRecordWriter` |
| `ProgressStore` (`progress_store.py`) | Status por `(etapa, unidade)` | `RecordProgressStore` (grava pela porta de storage: `logs/progresso_Pn.csv` no CSV, tabela `progresso` no SQLite; índice em memória e uma gravação de custo constante por marca, via `append` do escritor quando existe, senão `upsert`) |
| `RunLogger` (`run_logger.py`) | `info` e `failure` | `FileRunLogger` (`logs/execucao_Pn.log`) |
| `CollectionQcStore` (`collection_qc_store.py`) | Grava e lê o controle de qualidade da coleta de PRs, uma linha por repositório | `CsvCollectionQcStore` (`logs/qc_coleta_Pn.csv`, em arquivo com os dois backends) |
| `RunMetadataStore`, `RunEnvironmentProbe` (`run_metadata_store.py`) | Gravar os metadados de execução e descobrir o hash do código e as versões das ferramentas | `JsonRunMetadataStore` (`logs/metadados_Pn.json`), `SystemEnvironmentProbe` |
| `SearchTally` (`search_tally.py`) | A fonte de PRs registra o que cada busca informou (`issueCount`, teto, bordas), para o controle de qualidade | `InMemorySearchTally` |
| `Clock`, `Sleeper` (`clock.py`) | Hora atual (UTC) e espera | `SystemClock`, `SystemSleeper` |
| `RepositorySearch` (`repository_search.py`) | Candidatos por linguagem e estrelas | `RestRepositorySearch` |
| `RepositoryInfoSource` (`repository_info.py`) | Metadados e contagem de PRs integrados | `GraphQLRepositoryInfoSource` |
| `ReleaseSource` (`release_source.py`) | Tags com SHA e data do commit | `GraphQLReleaseSource` |
| `WindowCommitSource` (`snapshot_source.py`) | Último commit do branch padrão com data até um instante (o snapshot de uma janela fixa) | `GraphQLWindowCommitSource` |
| `PullRequestSource` (`pull_request_source.py`) | PRs integrados em `(início, fim]`, sem os `known` (já gravados) | `GraphQLPullRequestSource` |
| `PullRequestStore` (`pull_request_store.py`) | Grava um PR e suas linhas de detalhe juntos (`save`), lista os PRs completos (`records_of`), atualiza a marca da amostra (`update_records`) e apaga um repositório (`remove_repository`); uma linha em `pr_dados` implica todos os filhos gravados | `StoragePullRequestStore` |
| `RepositoryCheckout` (`repository_checkout.py`) | Código de um SHA e arquivos rastreados | `GitCliCheckout` |
| `CommandRunner` (`command_runner.py`) | Comando externo com tempo limite | `SubprocessRunner` |
| `DependencyExtractor` (`dependency_extractor.py`) | Arestas arquivo→arquivo de um checkout | `DependencyCruiserExtractor`, `GrimpExtractor` |
| `ModuleLayoutDetector` (`module_layout_detector.py`) | Módulos (D2) de um checkout | `TsWorkspaceLayout`, `PythonPackageLayout` |
| `FrozenLayoutBuilder` (`frozen_layout_builder.py`) | Monta o layout de módulos congelado (dono único por arquivo) da árvore do último snapshot | `PythonFrozenLayout`, `TsFrozenLayout` |
| `SnapshotTreeSource` (`snapshot_tree.py`), `LastSnapshotIndex` (`last_snapshot_index.py`) | A árvore de arquivos e o índice do último snapshot de cada repositório, para o `define-modules` | `CheckoutSnapshotTree`, `StorageSnapshotIndex` |
| `ModulesFileStore` (`modules_file_store.py`) | Grava o `modules.json` de um repositório | `JsonModulesFileStore` |
| `CommitFileLister` (`commit_file_lister.py`), `CommitDiffLister` (`commit_diff_lister.py`) | Os arquivos de um commit e os que diferem entre dois commits, sem checkout | `GitCommitFileLister`, `GitCommitDiffLister` |
| `DiffImportExtractor` (`diff_import_extractor.py`) | Arestas de saída só dos arquivos alterados por um PR, lidas dos objetos do git (a extração local ao diff) | `GitDiffImportExtractor` (com `GitObjectReader` e `NodeTsImportLister`) |
| `BytesCommandRunner` (`bytes_command_runner.py`) | Comando externo que lê e escreve bytes (`git cat-file --batch`) | `SubprocessBytesRunner` |
| `SnapshotExtractor` (`snapshot_extractor.py`) | Arestas de um snapshot inteiro e o registro dos imports não resolvidos | `PythonSnapshotExtractor`, `TypeScriptSnapshotExtractor` |
| `SnapshotGraphStore` (`snapshot_graph_store.py`) | Grava as arestas, os módulos e o registro de um snapshot juntos | `StorageSnapshotGraphStore` |
| `FrozenLayoutSource` (`frozen_layout_source.py`) | O layout congelado de um repositório | `StorageFrozenLayoutSource` |
| `ContractSource` (`contract_source.py`) | Lê os vinte arquivos de um integrante (seis do contrato, `snapshots`, cinco tabelas de detalhe do PR, duas do layout de módulos, três do grafo por snapshot, `pr_arestas`, `modulo_janela` e `diff_local`) para a validação | `CsvContractLoader` |
| `ConsolidationFile` (`consolidation_file.py`) | Descreve de onde ler cada integrante e onde gravar o consolidado | montada por `consolidation_file()` |
| `AnalysisSource` (`analysis_source.py`) | Carrega os consolidados para a análise | `AnalysisLoader` |
| `AnalysisSink` (`analysis_sink.py`) | Grava tabelas e dá o caminho dos gráficos | `CsvAnalysisSink` |
| `ChartRenderer` (`chart_renderer.py`) | Desenha gráficos descritos por dados | `MatplotlibChartRenderer` |
| `StatisticalTests` (`statistical_tests.py`) | Descritivas, Spearman, tendência, OLS | `AnalysisStatistics` (scipy e statsmodels) |
| `StudyAnalysisSource` (`study_analysis_source.py`) | Carrega `metricas_pr_sar`, `pr_arestas` e `metricas_modulo_janela` para as análises do protocolo | `StudyAnalysisLoader` |
| `StudyStatistics` (`study_statistics.py`) | Soma `StatisticalTests` às portas `ClusteredRegression`, `MixedModels`, `ClusterBootstrap` e `StatisticalPower`: regressão com erro padrão agrupado por repositório, modelos mistos, bootstrap de repositórios, poder e atenuação | `AnalysisStatistics` (scipy, statsmodels e numpy) |
| `RegressionResiduals` (`regression_residuals.py`) | Resíduo de um OLS com efeitos fixos categóricos (o SAR residual calculado em `compute-metrics`) | `StatsmodelsResiduals` |

Os adapters HTTP do GitHub são decorators empilhados sobre a mesma interface; veja a página de [resiliência](resiliencia.md). As etapas estão descritas na página de [etapas](etapas.md).

## Strategy + factory

Cada ponto de variação tem uma factory que escolhe o adapter por configuração ou por linguagem.

- **Storage.** `StorageFactory.create(adapter, data_dir)` escolhe o backend pela chave `storage.adapter`. Existem `csv` (`CsvStorageBackend`, um arquivo por schema e por integrante) e `sqlite` (`SqliteStorageBackend`, descrito abaixo). Um nome desconhecido dá `ConfigurationError` listando os disponíveis.
- **GitHub.** `GitHubSourceFactory` devolve cada porta conforme `[github.strategies]`. O que existe hoje: `repository_search = "rest"`, `repository_info = "graphql"`, `releases = "graphql"` e `pull_requests = "graphql"`. Pedir qualquer outra combinação (por exemplo `releases = "rest"`) dá `ConfigurationError` dizendo que a estratégia ainda não foi implementada e quais existem.
- **Extratores.** `ExtractorFactory.for_language`: TypeScript usa o dependency-cruiser e Python usa o grimp (decisão D8).
- **Módulos.** `ModuleLayoutFactory.for_language`: workspace TypeScript e pacotes Python (decisão D2, usada pelas etapas do piloto). `FrozenLayoutFactory.for_language`: o layout congelado da medição nova (`TsFrozenLayout`, `PythonFrozenLayout`).

## O Container

`factories/container.py` é a raiz de composição. Ele recebe o `AppConfig` e tem um método por etapa (`select_repositories()`, `collect_releases()`, `check_repository()`, `collect_pull_requests()`, `extract_edges()`, `aggregate_coupling()`, `compute_delta()`, `validate_data()`, `consolidate()`, `compute_metrics()`, `analyze()`), os da medição nova (`collect_snapshots()`, `define_modules()`, `extract_snapshot_edges()`, `extract_pr_edges()`, `aggregate_module_windows()` e `validate_diff_local()`) e `export_csv()` para a exportação. Cada comando em `cli/` só pede a etapa ao container e a executa.

- Monta cada peça só quando uma etapa a pede. Os tokens do GitHub e o cliente HTTP só existem para as etapas que consultam a API (1, 2, 4 e `collect-snapshots`). Rodar a etapa 3 ou as de 5 em diante não exige token.
- É um gerenciador de contexto: `with Container(config) as container:` fecha o `httpx.Client` na saída.
- Cada método de etapa lê os arquivos de entrada na hora da chamada, então uma etapa criada depois de outra rodar enxerga o que a anterior gravou.
- `ContainerOverrides` troca peças por fakes (relógio, transporte HTTP, fontes do GitHub, checkout, extratores, detectores). É assim que os testes de ponta a ponta rodam sem rede e sem processos externos.

## Como adicionar um adapter de banco de dados

O armazenamento é a única parte do pipeline atrás da porta `RecordReader`/`RecordWriter`; os casos de uso não sabem que são CSVs. Um banco de dados entra assim:

1. **Crie o pacote** `src/revarq/adapters/storage/<nome>/`, com `__init__.py` contendo `__all__: list[str] = []`.
2. **Implemente o leitor e o escritor.** O leitor tem `read_all() -> list[R]`. O escritor tem `replace_matching(predicate, records)`, que remove os registros em que o predicado é verdadeiro e grava os novos de forma atômica, e `overwrite(records)`, que substitui todo o conteúdo. O escritor CSV (`CsvRecordWriter`) também recusa chaves repetidas com `ContractViolation`; faça o mesmo (por exemplo com uma chave única na tabela). O `Schema` de cada arquivo (em `adapters/storage/schemas/`) dá o nome (`schema.name`), as colunas, a chave (`schema.key`) e as funções `encode`/`decode` entre o registro e um `dict[str, str]` de texto. Você pode reaproveitá-las ou mapear os campos do registro por conta própria.
3. **Implemente o `StorageBackend`** (`adapters/storage/backend.py`), com `reader(schema, suffix)` e `writer(schema, suffix)`. O `suffix` é `P1` a `P6`, `consolidado` ou `final`: ele separa os arquivos do mesmo schema (por exemplo, uma coluna ou uma tabela por sufixo).
4. **Registre o backend** em `src/revarq/factories/storage_factory.py`, no mapa `_DEFAULT_BACKENDS` (`{"csv": CsvStorageBackend, "<nome>": MeuBackend}`). Um construtor é um `Callable[[Path], StorageBackend]`: hoje ele só recebe `data_dir`. Se o banco precisa de uma URL de conexão, acrescente a chave em `StorageConfig` (`config/app_config.py`) e em `_parse_storage` (`config/loader.py`) e passe o valor ao construtor; o código atual não faz isso.
5. **Escolha o backend** no `revarq.toml`: `storage.adapter = "<nome>"`.
6. **Teste.** `tests/fakes/in_memory_records.py` mostra o comportamento esperado das duas operações. `tests/unit/adapters/storage/test_storage_backend_contract.py` é a bateria de contrato: ela roda em todos os backends (ordem pela chave em texto, atomicidade, chaves repetidas, texto grande, tipos); acrescente o seu backend ao dicionário `_FACTORIES`.

O que não passa pelo `StorageBackend` e continua em arquivos, qualquer que seja o backend: o log (`FileRunLogger`), os arquivos brutos em `brutos/`, os clones em `work/`, o relatório de validação e o de extratibilidade (`logs/extratibilidade_Pn.csv`), o resumo do gate da extração local ao diff (`validacao/diff_local_resumo_Pn.csv`), o `modules.json` de cada repositório (`modulos/<owner__name>/`), o controle de qualidade da coleta (`logs/qc_coleta_Pn.csv`), os metadados de execução (`logs/metadados_Pn.json`), as tabelas e os gráficos da análise (`CsvAnalysisSink`) e a exportação em `exportacao/`.

### O adapter SQLite (`storage.adapter = "sqlite"`)

`adapters/storage/sqlite/` implementa as mesmas portas. Um arquivo `revarq_<sufixo>.sqlite` por sufixo (`P1` a `P6`, `consolidado`, `final`) dentro de `data_dir`, uma tabela por schema, com nome e colunas do próprio schema. O tipo SQL de cada coluna sai do codec (`INTEGER` para inteiros e flags 0/1, `REAL` para decimais, `TEXT` para o resto, listas em JSON, datas em ISO UTC, `NULL` para o opcional ausente) e a chave natural do schema vira índice único. Nada é escrito por tipo de registro: um schema novo ganha a tabela sozinho. As linhas voltam ordenadas pela chave em texto, como nos CSVs, e os decimais voltam com a precisão do contrato, então os dois adapters entregam os mesmos registros.

- `PRAGMA journal_mode=WAL`, `synchronous=FULL` (uma transação confirmada sobrevive a queda de energia; isso importa porque o checkpoint e os dados ficam em arquivos diferentes) e `foreign_keys=ON`. O arquivo guarda a versão do formato (`user_version`) e uma assinatura de cada tabela (`revarq_tabelas`); versão ou esquema diferentes dão `ContractViolation` com mensagem clara.
- Uma conexão por arquivo, com uma trava interna (`SqliteDatabase`), compartilhada por leitores e escritores do mesmo arquivo. A trava é adquirida depois da trava dos decoradores `Synchronized*` e nunca o contrário; os predicados rodam sob ela e não podem chamar o adapter.
- Além de `replace_matching` (qualquer predicado: lê, filtra, apaga e insere em uma transação), `overwrite` e `replace_matching_many`, o escritor tem `upsert(records)`: substitui por chave natural, sem ler a tabela. É uma extensão opcional da porta (`getattr(escritor, "upsert", None)`); o adapter CSV não a tem.
- `write_unit(sufixo, gravações)` (em `StorageBackend`, não nas portas de registro) troca as linhas de um escopo (por exemplo `repo_id` e `pr_id`) em várias tabelas do mesmo arquivo/integrante como uma unidade: no SQLite, uma só transação; no CSV, uma gravação atômica por arquivo, na ordem dada (quem chama põe por último a gravação que marca a unidade como completa). É o que `StoragePullRequestStore` usa para gravar um PR com as suas linhas filhas.
- `StorageBackend.close()` (opcional) fecha as conexões; o `Container` o chama ao sair.
- A validação, a consolidação e a carga da análise leem pelo `StorageBackend`, então funcionam com os dois adapters. O que continua em arquivos: log, `brutos/`, `work/`, o relatório de validação, o `modules.json`, os resumos de extratibilidade e do gate e as saídas da análise.
- Os dados não são migrados entre adapters: ao mudar `storage.adapter`, use outra `data_dir`. Para entregar CSV a partir de uma coleta em SQLite, use `revarq-export-csv` (veja a página de [etapas](etapas.md#exportar-os-dados-como-csv)): ele lê pelo backend configurado e grava `exportacao/`, com os mesmos bytes que o adaptador CSV produziria.
- Quando usar qual: o SQLite é o padrão do `revarq.example.toml` e o indicado para o censo. O CSV continua disponível, mas cada gravação de PR reescreve arquivos inteiros (custo proporcional ao tamanho do arquivo, portanto quadrático no total de PRs de uma coleta em escala de censo).

## Como adicionar outras peças

- **Extrator de dependências:** implemente `DependencyExtractor`, registre-o em `_EXTRACTORS` (`factories/extractor_factory.py`) para a linguagem.
- **Fonte do GitHub com outra estratégia:** implemente a porta e registre no mapa da porta em `factories/github_source_factory.py` (`_SEARCH`, `_INFO`, `_RELEASES` ou `_PULL_REQUESTS`) com o valor de `GitHubStrategy` correspondente.
- **Regra de validação:** crie uma classe com `code` e `check(dataset)` em `domain/validation/` e acrescente-a em `default_validation_rules()`.
- **Critério de aceite C1 a C10:** implemente `RepositoryCriterion` em `domain/criteria/` e inclua-o em `selection_criteria()`. C11 e C12 são aplicados direto na função `check_repository` (`application/stages/check_repository.py`). As classes `ModulesCriterion` e `ExtractorCriterion` existem em `domain/criteria/`, mas nenhuma etapa as usa hoje.
