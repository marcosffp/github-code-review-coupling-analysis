# revarq

Pipeline de coleta e análise do estudo "atividade de revisão de código × acoplamento entre módulos". Ele sorteia repositórios do GitHub (TypeScript e Python), coleta releases e todos os pull requests integrados (com o texto dos comentários), extrai as dependências entre arquivos, calcula as métricas (SAR, instabilidade, ΔI) e produz tabelas e gráficos para as perguntas de pesquisa RQ1 a RQ4. Além das 11 etapas do piloto, há seis etapas da medição nova (Plano 10): janelas fixas de 30 dias, módulo congelado com dono único e respostas de acoplamento por PR. O Plano 11 troca a medição do SAR (ranks percentis, residual e encolhido) e a análise (RQ1 a RQ4 do protocolo, com erro padrão agrupado por repositório, modelo misto, bootstrap de repositórios, poder e atenuação); a análise do piloto continua, rotulada como exploratória.

Cada etapa é um comando (`revarq-*`). As etapas só se comunicam por arquivos CSV, e rodar uma etapa de novo é seguro: ela retoma de onde parou e não duplica linhas.

A definição do estudo do piloto (critérios C1 a C12, janelas, contrato de dados e decisões D1 a D8) está em [`../Artefatos/plano_piloto.md`](../Artefatos/plano_piloto.md). Estas páginas descrevem o que o código faz hoje, que já inclui as correções da coleta (Plano 9), a medição nova (Plano 10), o SAR e a análise do protocolo (Plano 11) e a seleção do protocolo (Plano 12). **Para quem vai coletar: comece por [`docs/mudancas_da_coleta.md`](docs/mudancas_da_coleta.md)**, que resume o que mudou em relação ao piloto, como começar uma pasta de dados nova e o que ainda não está pronto.

## Estado do projeto

> **O piloto (a primeira coleta, agora tratada como exploratória) foi executado sobre dados reais do GitHub com a versão antiga do pipeline.** Os dados dele, as métricas (`dados/metricas/`), as tabelas de análise (`dados/analise/`), os gráficos (`dados/graficos/`) e os logs de validação (`dados/logs/`) estão versionados no repositório. O piloto cobre 46 repositórios e 920 PRs (uma amostra de PRs elegíveis por repositório, com Java incluído); o formato novo **não lê** esses arquivos, e a coleta corrigida, a medição nova e a análise nova ainda não foram executadas contra o GitHub real nem sobre clones reais (a análise nova só foi exercitada com dados sintéticos); as respostas a RQ1 a RQ4 estão em [`../Artefatos/respostas_rqs.md`](../Artefatos/respostas_rqs.md), e a forma de ler cada tabela está em [`docs/analise.md`](docs/analise.md). Os arquivos versionados do piloto em `dados/analise/` e `dados/graficos/` têm os nomes antigos (`rq1_*.csv` a `rq4_*.csv`, sem o prefixo `piloto_` que o pipeline atual usa). Os arquivos de arestas do piloto (ver "Dados do piloto") só servem para consulta. Ao rodar o pipeline com outros repositórios, use outra pasta de dados e leia os arquivos em `logs/`.

## Requisitos

- Python 3.12 ou mais novo.
- [uv](https://docs.astral.sh/uv/) para instalar as dependências.
- git, para clonar os repositórios analisados.
- Node.js `^22 || ^24 || >=26` (com `npx`), para os repositórios TypeScript.
- Um ou mais tokens de acesso do GitHub, para as etapas 1, 2 e 4 e para `revarq-collect-snapshots`.

O Node só é necessário para TypeScript. A instalação dos extratores está na página de extratores. Um contêiner com tudo isso está descrito na página do Docker.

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

Copie o exemplo para `revarq.toml` (o arquivo é ignorado pelo git) e ajuste pelo menos `run.member`, o integrante (`P1` a `P6`) dono dos arquivos `_Pn`. O exemplo já aponta `run.data_dir` para uma pasta nova (`../dados_coleta`), separada da `../dados` do piloto, e usa `storage.adapter = "sqlite"`:

```bash
cp revarq.example.toml revarq.toml
```

Os tokens do GitHub vêm da variável de ambiente cujo nome está em `github.tokens_env` (padrão `GITHUB_TOKENS`). Com mais de um token, separe-os por vírgula. Tokens repetidos são recusados.

```bash
export GITHUB_TOKENS="SEU_TOKEN_1,SEU_TOKEN_2"
```

O token só deve ficar nessa variável de ambiente: nunca em arquivo versionado, em log, em conversa ou em mensagem de commit. Ele não vai para os arquivos de `brutos/` (só método, URL, corpo e resposta são gravados) e a leitura dos tokens não o coloca em mensagens de erro. O código só envia consultas de leitura (GET na API REST e consultas na GraphQL) e não pede escopos específicos. Não conferimos quais escopos o GitHub exige para as consultas usadas.

Seções de `revarq.example.toml`:

| Seção | O que configura |
|---|---|
| `[run]` | Integrante (`member`), integrantes entre os quais a seleção do protocolo divide os repositórios (`members`, padrão `P1` a `P6`), pasta de dados (`data_dir`), semente dos sorteios (`seed`, padrão 42), threads por etapa (`jobs`, de 1 a 32, padrão 1) e, opcionalmente, o arquivo da tabela de `tipo_pr` (`pr_type_table`, ver `tipo_pr.example.toml`). |
| `[storage]` | Backend de armazenamento (`adapter`). `sqlite` (padrão do exemplo: um arquivo `revarq_<sufixo>.sqlite` por integrante dentro de `data_dir`, indicado para o censo; veja a [arquitetura](docs/arquitetura.md)) ou `csv` (um arquivo por schema e por integrante; cada PR gravado reescreve arquivos inteiros, então não escala para o censo). `revarq-export-csv` gera os CSVs a partir de qualquer um dos dois. |
| `[github]` | Variável dos tokens, URLs da API, piso de rate limit, tentativas, tempo limite, tamanho da página de PRs. Subseções `[github.strategies]` (qual API cada consulta usa) e `[github.manifest_files]` (arquivos de build do critério C2). |
| `[extractors]` | Versões do dependency-cruiser e do TypeScript, executáveis e tempos limite. |
| `[selection]` | Quantos repositórios buscar, titulares, reservas, releases e PRs da amostra de ΔI (`delta_sample_size`). Funil v1.3: `mode` (`protocol` ou `pilot`), `target_approved` (1.000), `list_min_stars`/`list_max_stars` (rodadas R1 a R3), `excluded_repos_file`, `split` (`round_robin`) e os limiares do funil (`min_merged_prs`, `min_human_prs_rq1`, `min_human_prs_structural`, `min_readable_pr_ratio`, `min_modules_rq2`, `min_modules_rq3_rq4`, `min_cross_edges_rq3_rq4`, `min_parsed_ratio`, `max_unresolved_edge_ratio`, `n_min`, `k_min`) e da estrutura (`min_modules`, `max_modules` etc.); no modo `protocol` a etapa 1 ordena a lista pelo hash da semente 42, avalia do critério mais barato ao mais caro, para pelo prefixo com 1.000 aprovados e grava `dados/candidatos_decisao_Pn.csv`, `candidatos_avaliacao_Pn.csv`, `evidencia_bruta_Pn.csv` e `funil_evento_Pn.csv` (veja [etapas](docs/etapas.md) e [mudanças da coleta](docs/mudancas_da_coleta.md#seleção-do-protocolo-plano-12)). A coleta traz todos os PRs integrados, então não há mais `prs_per_repo` (a chave é recusada). |
| `[criteria]` | Limiares dos critérios C1 a C12. |
| `[bots]` | Logins extras tratados como bot (`extra_logins`) e logins de agentes de IA, além da lista padrão (`ai_agent_logins`). |
| `[study]` | Opcional (vem comentada no exemplo). Parâmetros da medição: `window_end` (data ISO do último dia observado; no fluxo v1.3 é `2026-10-23`), `snapshot_grid` (`"legacy"`, o padrão, ou `"calendar"`, os 15 snapshots do documento v1.3), `[study.sar]` (pesos e justificativas do SAR) e, só na grade antiga, `window_days` (30), `window_count` (24) e os cortes `unresolved_ratio_max` (0,3), `diff_local_gate_prs` (100), `diff_local_min_agreement` (0,95) e `large_pr_files` (100); os marcados `[calibrar]` no exemplo são propostas a confirmar pelo piloto. Sem a seção, o pipeline do piloto roda como antes. Com `window_end`, os scripts de orquestração passam a rodar também as etapas da medição nova. |
| `[analysis]` | Opcional (vem comentada no exemplo). Cortes da análise estatística do protocolo: `bootstrap_replicates` (2000), `reliability_min` (0,5, gate G8), `mde_target` (0,15, gate G10), `min_prs_per_unit` (3) e `growth_clip_percentiles` (`[1, 99]`) do RQ4. As análises RQ1 a RQ4 do protocolo só rodam com `[study] window_end`; a semente do bootstrap é `run.seed`. |

Se o arquivo não existe, tem chave faltando ou valor inválido, o comando termina com o código 2 e a mensagem aponta a chave.

`run.data_dir` é relativo ao arquivo de configuração. No exemplo, `../dados_coleta`: as pastas abaixo são criadas dentro dele. Com `csv`, os CSVs do contrato ficam em `../dados_coleta/dados/`; com `sqlite`, os dados ficam nos arquivos `revarq_<sufixo>.sqlite` direto em `../dados_coleta/`. Não aponte `data_dir` para a pasta `../dados` do piloto.

## Mapa das etapas e a exportação

`Pn` é o sufixo do integrante (`P1` a `P6`). Todas as etapas aceitam `--config`, `--only`, `--force` e `--jobs`. O comando `revarq-export-csv` (fora das etapas) aceita `--config` e `--only ESQUEMA`. As etapas 8 a 11 aceitam as opções mas as ignoram; `--only` e `--force` avisam em stderr, e `--jobs` é ignorado em silêncio. Os detalhes de cada uma estão na página de etapas.

Antes da coleta, rode **`revarq-preflight`** (aceita só `--config`): a verificação única da seção 9.1 do documento v1.3. Confere a configuração (hash), o código (árvore git limpa e commit), as ferramentas (git, Node 22, uv, Python 3.12), a conta e os limites de cota de cada token (uma conta em dois integrantes aborta), a lista de bots (hash), núcleos e disco, a persistência do SQLite em WAL com uma queda simulada, a trava exclusiva da pasta de dados e um teste de fumaça com um repositório pequeno e real (`[preflight] smoke_repo`). Roda tudo, imprime um relatório e sai com código 0 se passou e **2** se qualquer verificação falhou; não grava nada no conjunto de dados (o teste de fumaça e a persistência usam pastas temporárias).

Durante a coleta, **`revarq-monitor`** (`--config` e `--hours-left H`) imprime o relatório de monitoramento do funil a partir do que já foi gravado, sem usar a rede: candidatos descobertos, processados, aprovados e pendentes (por linguagem), uma linha por etapa (`universe`, `t6`, `harvest`, `structure`) com entrada, resultados, tempo, CPU, espera de rate limit, pedidos e segundos por aprovado, o tempo gasto em candidatos não aprovados e a projeção de término contra as horas restantes. O funil também grava o mesmo relatório no log a cada 50 candidatos e, no mínimo, a cada hora.

As 11 etapas do piloto:

| # | Script | Lê | Escreve |
|---|---|---|---|
| 1 | `revarq-select-repos` | API do GitHub (busca, metadados, tags e PRs) | `dados/selecao_candidatos_Pn.csv` e os seis `dados/repos_P1.csv` a `repos_P6.csv` |
| 2 | `revarq-collect-releases` | `repos_Pn.csv` e API | `dados/releases_Pn.csv` |
| 3 | `revarq-check-repo` | `repos_Pn.csv`, `releases_Pn.csv`, clones | `dados/repos_Pn.csv` (atualizado) |
| 4 | `revarq-collect-prs` | `repos_Pn.csv`, `releases_Pn.csv`, API, clones | `dados/pr_dados_Pn.csv` e as tabelas de detalhe `pr_arquivos_Pn`, `reviews_Pn`, `comentarios_inline_Pn`, `comentarios_conversa_Pn` e `commits_pr_Pn` |
| 5 | `revarq-extract-edges` | `repos_Pn.csv`, `releases_Pn.csv`, `pr_dados_Pn.csv`, clones | `dados/arestas_Pn.csv` |
| 6 | `revarq-aggregate-coupling` | `repos_Pn.csv`, `releases_Pn.csv`, `arestas_Pn.csv`, clones | `dados/acoplamento_Pn.csv` |
| 7 | `revarq-compute-delta` | `repos_Pn.csv`, `pr_dados_Pn.csv`, `arestas_Pn.csv`, clones | `dados/delta_pr_Pn.csv` |
| 8 | `revarq-validate` | os vinte `_Pn` do integrante (os seis do contrato, `snapshots`, as cinco tabelas de detalhe do PR, as duas do layout de módulos, as três do grafo por snapshot, `pr_arestas`, `modulo_janela` e `diff_local`), `logs/qc_coleta_Pn.csv` e `logs/justificativas_Pn.txt` | `logs/validacao_Pn.txt` (e `logs/extratibilidade_Pn.csv`) |
| 9 | `revarq-consolidate` | os arquivos `_P1` a `_P6` | `*_consolidado` e `repos_final` (em `dados/*.csv` no CSV; nos bancos `revarq_consolidado.sqlite` e `revarq_final.sqlite` no SQLite) |
| 9b | `revarq-check-prefix` | `candidatos_decisao_Pn` dos integrantes | nada (confere que todas as máquinas cobrem o prefixo global K; `revarq-consolidate` roda a mesma conferência antes de gravar) |
| 10 | `revarq-compute-metrics` | `dados/*_consolidado.csv` (para as tabelas do protocolo, também `reviews`, `comentarios_inline`, `comentarios_conversa`, `pr_arestas` e `modulo_janela`) | `metricas/metricas_pr_consolidado.csv` e `metricas/metricas_release_consolidado.csv` (piloto) e, com `[study] window_end`, `metricas/metricas_pr_sar_consolidado.csv` e `metricas/metricas_modulo_janela_consolidado.csv` (SAR por ranks, residual e encolhido) |
| 10b | `revarq-compute-study-metrics` | `dados/*_consolidado.csv` (`repos`, `pr_dados`, `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa`, `commits_pr`) e `candidatos_decisao_Pn` | `metricas/metricas_repositorio_consolidado.csv` (DR, TI, AR, NR), `metricas_pr_v13_consolidado.csv` (fatores, ranks e SAR ponderado), `metricas_repo_janela_consolidado.csv` (`x_k`) e `metricas_confiabilidade_v13_consolidado.csv` (ICC e `R`); métricas do documento v1.3, sem releases |
| 11 | `revarq-analyze` | `metricas/*_consolidado.csv`, `dados/pr_dados_consolidado.csv`, `dados/repos_consolidado.csv` e, com `[study] window_end`, `dados/pr_arestas_consolidado.csv` | `analise/rq1_*.csv` a `rq4_*.csv`, `analise/poder.csv`, `analise/confiabilidade_sar.csv` (protocolo, com `[study] window_end`), `analise/piloto_*.csv` (exploratórias do piloto, rotuladas na coluna `classe`) e `graficos/*.png` |

A medição nova (Plano 10), em ordem de execução. Exige `[study] window_end` no `revarq.toml`, roda depois de `revarq-collect-prs` e **antes** de `revarq-validate`, e `revarq-export-csv` fecha a sequência:

| Ordem | Script | Lê | Escreve |
|---|---|---|---|
| 1 | `revarq-collect-snapshots` | `repos_Pn.csv`, API (exige `[study] window_end`) | `dados/snapshots_Pn.csv` |
| 2 | `revarq-define-modules` | `repos_Pn.csv`, `snapshots_Pn.csv`, clones | `dados/modulos_Pn`, `dados/modulos_resumo_Pn`, `modulos/<owner__name>/modules.json` |
| 3 | `revarq-extract-snapshot-edges` | `repos_Pn.csv`, `snapshots_Pn.csv`, `modulos_Pn`, clones | `dados/arestas_snapshot_Pn`, `dados/nao_resolvidos_Pn`, `dados/snapshot_modulos_Pn` |
| 4 | `revarq-extract-pr-edges` | `repos_Pn.csv`, `pr_dados_Pn.csv`, `pr_arquivos_Pn`, `snapshots_Pn.csv`, clones | `dados/pr_arestas_Pn` e a coluna `cria_ou_remove_modulo` de `pr_dados_Pn` |
| 5 | `revarq-aggregate-module-windows` | `repos_Pn.csv`, `snapshots_Pn.csv`, `modulos_Pn`, `snapshot_modulos_Pn`, `arestas_snapshot_Pn`, `pr_dados_Pn.csv`, `pr_arestas_Pn` | `dados/modulo_janela_Pn` |
| 6 | `revarq-validate-diff-local` | `repos_Pn.csv`, `pr_dados_Pn.csv`, `pr_arquivos_Pn`, `pr_arestas_Pn`, `modulos_Pn`, clones | `validacao/diff_local_Pn` e `validacao/diff_local_resumo_Pn.csv` |
| 7 | `revarq-validate` | os vinte arquivos `_Pn` (a etapa 8 acima) | `logs/validacao_Pn.txt` e `logs/extratibilidade_Pn.csv` |
| 8 | `revarq-export-csv` | o armazenamento configurado (todos os esquemas coletados) | `exportacao/<esquema>_<sufixo>.csv` |

Os caminhos `dados/*.csv` das tabelas valem para o adaptador `csv`; com `sqlite` os mesmos registros ficam em tabelas com os mesmos nomes e colunas, e `exportacao/` traz os CSVs. A etapa 1 roda uma vez para o grupo e grava os arquivos dos seis integrantes (o plano atribui a seleção ao P6). Cada integrante copia o seu `repos_Pn.csv` e roda as etapas 2 a 8 com o seu `run.member` (com a medição nova entre a 7 e a 8). A consolidação (etapa 9) precisa dos arquivos dos seis na mesma pasta. As etapas 10 e 11 rodam sobre os consolidados.

## Fluxo da coleta do documento v1.3

> **Para a coleta oficial em grupo, siga [`COLETA_OFICIAL.md`](COLETA_OFICIAL.md)** (passo a passo por integrante, sete pessoas). O resumo abaixo é a visão técnica.

É o fluxo da coleta real (funil v1.3, 15 snapshots de 90 dias, métricas e análises v1.3). O `scripts/run_pipeline.sh` e o `.fish`, mais abaixo, são o pipeline do **piloto e do protocolo v2** (releases, grade de 30 dias): não os use para a coleta v1.3.

1. **Configuração congelada.** Copie `revarq.v13.toml` para `revarq.toml` e ajuste só o operacional (`member`, `data_dir`, `jobs`, `smoke_repo`, `accounts_registry`). O arquivo traz `snapshot_grid = "calendar"`, os pesos do SAR aprovados (H-11) e, em `[preflight]`, `expected_config_hash` e `expected_bots_hash`. O hash cobre só os parâmetros científicos (semente e grupo, seleção, critérios, bots, estudo e análise), então é o mesmo em todas as máquinas. Se você mudar um deles, o Preflight recusa a coleta; para congelar de novo (e o grupo aprovar o hash novo): `uv run revarq-freeze-config --write`.
1b. **Lista oficial de candidatos (todos usam a mesma).** Antes de coletar, em cada máquina: `python3 scripts/lista_r1.py install <run.data_dir>` (e `check` para conferir). A lista está em [`../Artefatos/lista_r1/`](../Artefatos/lista_r1/LEIA-ME.md); `coletar.sh` recusa rodar sem ela. Cada máquina que montasse a sua lista teria posições diferentes e o prefixo global não fecharia.
2. **Em cada máquina:** `scripts/coletar.sh revarq.toml` (Preflight, depois `revarq-select-repos`, que recomeça sozinho se parar) e, com a coleta terminada, `scripts/medir.sh revarq.toml` (`collect-snapshots`, `define-modules` e `extract-snapshot-edges` sobre os 15 snapshots).
3. **Na máquina que reuniu os arquivos `_P1` a `_P6`:** `scripts/fechar.sh revarq.toml` (`consolidate`, que confere o prefixo global; `compute-study-metrics`; `analyze`; `export-csv`).

Os três scripts recusam rodar sem `snapshot_grid = "calendar"`, e `coletar.sh` também sem os hashes (`REVARQ_ALLOW_UNFROZEN=1` e `REVARQ_SKIP_PREFLIGHT=1` existem só para teste). Cada etapa que sai com código 1 é repetida até `REVARQ_RETRIES` vezes (padrão 2); o código 2 (configuração, trava, Preflight) para na hora. As etapas de validação do contrato antigo (`revarq-validate`, que exige releases) e a medição por PR (`extract-pr-edges`, `validate-diff-local`) não fazem parte deste fluxo.

## Rodando

> **Atenção: consumo de rate limit e de tokens.** As etapas 1, 2 e 4 (e `revarq-collect-snapshots`) fazem muitas requisições à API do GitHub, e as etapas 3 a 7 e as da medição nova clonam repositórios com `git`. A etapa 1 avalia até 1.000 candidatos por linguagem, e a etapa 4 agora traz **todos** os PRs integrados de cada repositório (censo), com reviews, comentários, commits e arquivos, o que custa muito mais requisições do que a amostra do piloto. O pipeline controla o rate limit (troca de token e espera o reset, o que pode levar até uma hora por espera) e guarda toda resposta em `brutos/`, mas uma execução completa consome bastante da cota dos seus tokens. Teste antes com `--only` em um repositório. Os tokens ficam só na variável de ambiente (`GITHUB_TOKENS`), nunca em chat, arquivo ou commit. A página de [mudanças da coleta](docs/mudancas_da_coleta.md#rate-limit-e-tokens) detalha isso.

A ordem das etapas (cada comando em um bloco, sempre dentro de `Codigo/`):

Para executar o fluxo inteiro sem acompanhar cada comando, use o orquestrador. Ele roda as
etapas na ordem correta (a medição nova só entra quando `[study] window_end` está no `revarq.toml`; veja abaixo), processa P1 a P6 em serie (ou em paralelo, com
`REVARQ_MEMBER_JOBS`, veja "Desempenho e paralelismo") e grava o andamento em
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
validacao dos seis integrantes; a exportacao (`revarq-export-csv`) e o ultimo passo. Se uma etapa esgotar as tentativas, o pipeline para em vez de
rodar uma etapa dependente com dados incompletos; execute-o novamente para retomar pelos
checkpoints.

Com `[study] window_end` no `revarq.toml` (linha nao comentada), cada integrante roda tambem, antes de `revarq-validate`, as seis etapas da medicao nova, na ordem: `revarq-collect-snapshots`, `revarq-define-modules`, `revarq-extract-snapshot-edges`, `revarq-extract-pr-edges`, `revarq-aggregate-module-windows` e `revarq-validate-diff-local`. Sem `window_end` a cadeia e a do piloto, porque `revarq-collect-snapshots` termina com erro de configuracao sem a data. O `scripts/run_pipeline.fish` foi editado para espelhar o `.sh`, mas nao foi executado (o `fish` nao estava instalado onde a edicao foi feita).

Para deixar a cadeia rodando apos fechar o terminal:

```fish
set -x GITHUB_TOKENS 'TOKEN_1,TOKEN_2,TOKEN_3'
mkdir -p ../dados_coleta/logs
nohup fish scripts/run_pipeline.fish revarq.toml \
  >../dados_coleta/logs/orquestrador-console.log 2>&1 &
set pipeline_pid $last_pid
disown $pipeline_pid
echo $pipeline_pid
```

O termino aparece como `pipeline completed` em `../dados_coleta/logs/orquestrador.log`. Para acompanhar:

```fish
tail -f ../dados_coleta/logs/orquestrador.log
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

Com a medição nova (`[study] window_end` definido), rode as etapas abaixo **depois** de `revarq-collect-prs` e **antes** de `revarq-validate`, nesta ordem:

```bash
uv run revarq-collect-snapshots --config revarq.toml
uv run revarq-define-modules --config revarq.toml
uv run revarq-extract-snapshot-edges --config revarq.toml
uv run revarq-extract-pr-edges --config revarq.toml
uv run revarq-aggregate-module-windows --config revarq.toml
uv run revarq-validate-diff-local --config revarq.toml
```

Depois que os seis integrantes entregarem os arquivos validados:

```bash
uv run revarq-consolidate --config revarq.toml
```

```bash
uv run revarq-compute-metrics --config revarq.toml
```

Na coleta do funil v1.3 (sem releases) as métricas do documento saem de outra etapa, depois de `revarq-consolidate`:

```bash
uv run revarq-compute-study-metrics --config revarq.toml
```

```bash
uv run revarq-analyze --config revarq.toml
```

Para gerar os CSVs entregáveis a partir do armazenamento (necessário com `sqlite`, opcional com `csv`):

```bash
uv run revarq-export-csv --config revarq.toml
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

Ao final, cada comando imprime uma linha de resumo (`<etapa>: N completed, N skipped, N failed`) e uma linha por unidade que falhou, com o motivo. As etapas que usaram o GitHub (1, 2 e 4) acrescentam uma linha de métricas HTTP, descrita abaixo.

## Desempenho e paralelismo

> Os números desta seção são do **piloto** (versão antiga, com amostra de PRs e Java). Servem de ordem de grandeza e não valem para o censo: a etapa 4 passa a ser a mais cara em requisições.

No piloto (46 repositórios), a execução levou 34,9 h de relógio, e a soma dos comandos concluídos foi de 19,0 h. A tabela mostra onde esse tempo foi gasto, somando os seis integrantes:

| Etapa | Comando | Horas | % dos comandos |
|---|---|---|---|
| 1 | `revarq-select-repos` | 8,55 | 44,9 |
| 2 | `revarq-collect-releases` | 0,25 | 1,3 |
| 3 | `revarq-check-repo` | 1,57 | 8,2 |
| 4 | `revarq-collect-prs` | 0,33 | 1,8 |
| 5 | `revarq-extract-edges` | 7,04 | 37,0 |
| 6 | `revarq-aggregate-coupling` | 0,38 | 2,0 |
| 7 | `revarq-compute-delta` | 0,38 | 2,0 |
| 8 | `revarq-validate` | 0,28 | 1,5 |
| 9 | `revarq-consolidate` | 0,18 | 1,0 |
| 10 | `revarq-compute-metrics` | 0,03 | 0,2 |
| 11 | `revarq-analyze` | 0,03 | 0,2 |
| | **Total dos comandos** | **19,04** | 100 |

Fonte: `dados/logs/orquestrador.log`, do início de cada tentativa (`(attempt N)`) até a linha `completed:` do mesmo comando. A etapa 5 do P2 sozinha levou 5,44 h dos 7,04 h. O restante do relógio (15,9 h) é de execuções interrompidas e retomadas: o log tem 7 linhas `pipeline started`.

Duas opções repartem esse trabalho em threads, e a saída é **idêntica byte a byte** com qualquer número de threads (um teste de ponta a ponta confere isso):

- `--jobs N` (1 a 32) em qualquer comando, ou `jobs = N` em `[run]` do `revarq.toml`. A opção da linha de comando vale mais que o arquivo. O padrão é 1, o comportamento serial de sempre. Vale para as etapas 1 a 7 e para as seis da medição nova; as etapas 8 a 11 não têm unidades por repositório e a ignoram, e `revarq-export-csv` nem aceita a opção.
- `REVARQ_MEMBER_JOBS` (1 a 6, padrão 1) em `scripts/run_pipeline.sh` e `.fish`: quantos integrantes (cadeias das etapas 2 a 8, com a medição nova quando ela está ligada) rodam ao mesmo tempo. `REVARQ_JOBS`, se definida, vira `--jobs` em cada comando que o aceita (menos consolidate, compute-metrics, analyze e export-csv). As duas se multiplicam: `REVARQ_MEMBER_JOBS=3` com `REVARQ_JOBS=4` pode ter 12 repositórios em andamento.

```bash
uv run revarq-extract-edges --config revarq.toml --jobs 4
```

```bash
REVARQ_MEMBER_JOBS=3 REVARQ_JOBS=4 ./scripts/run_pipeline.sh revarq.toml
```

> **Mais threads não aumentam o orçamento da API.** O limite do GitHub é por token (5.000 por hora). Com **um** token, usar mais threads nas etapas 1, 2 e 4, que são limitadas pela API, só faz as threads esperarem o mesmo reset. O ganho está nas etapas que gastam CPU e disco: a extração de arestas (5), a checagem dos repositórios (3) e as etapas 6 e 7. Mais tokens em `GITHUB_TOKENS` aumentam o orçamento. Cada repositório em paralelo tem o seu próprio clone em `work/` e o seu próprio extrator.

> **Git com `--jobs` alto.** O `checkout` (clone, fetch e busca sob demanda dos blobs) é a parte que usa a rede, e passa por um portão: no máximo `extractors.git_concurrency` checkouts ao mesmo tempo (de 1 a 16, padrão 2). A extração em si continua toda em paralelo. Se o checkout falha por um erro passageiro de rede (conexão resetada, `kex_exchange_identification`, `early EOF`, `RPC failed`, 5xx ou 429), ele é repetido com espera crescente, até `extractors.git_retries` tentativas no total (de 1 a 10, padrão 3; 1 desliga a repetição). Erros permanentes (repositório inexistente, autenticação, SHA inválido) não são repetidos. Reescrever `https://github.com/` para SSH com `url.<base>.insteadOf` no `~/.gitconfig` torna mais provável o GitHub resetar muitas conexões simultâneas; se isso ainda ocorrer, reduza `git_concurrency` para 1.

Os comandos que usaram o GitHub imprimem, depois do resumo, uma linha de métricas, por exemplo:

```
http: 1280 requests (900 cache hits, 380 network), 4 retries (9.3s), 2 rate-limit waits (130.5s)
```

- `requests`: todos os pedidos feitos à cadeia HTTP, inclusive os respondidos por `brutos/`. `cache hits` são os que `brutos/` respondeu sem rede, e `network` são os que foram à rede (uma nova execução, sobre `brutos/` cheia, mostra quase só `cache hits`).
- `retries`: quantas vezes o retry esperou depois de uma falha temporária (rede, tempo limite, 5xx), e o total de segundos pedidos nessas esperas. Muitas repetições indicam rede instável.
- `rate-limit waits`: quantas vezes o pipeline esperou o rate limit (tokens abaixo do piso, `Retry-After` ou limite secundário), e o total de segundos. Se esse número domina, o gargalo é o orçamento da API, e mais threads não ajudam; só mais tokens.
- Os segundos são somados por espera, então com várias threads esperando ao mesmo tempo o total pode passar do tempo de relógio.

A linha não aparece nas etapas que não consultam o GitHub (3, 5 a 11). A página de [resiliência](docs/resiliencia.md) explica o que é compartilhado entre as threads e como a ordem dos resultados é mantida.

## Onde ficam os arquivos

Tudo fica abaixo de `run.data_dir`:

| Pasta | Conteúdo |
|---|---|
| `brutos/` | Respostas da API do GitHub, uma por requisição. Nunca edite. Ignorada pelo git. |
| `modulos/` | `modulos/<owner__name>/modules.json`, o layout de módulos congelado de cada repositório (`revarq-define-modules`), versionável. |
| `validacao/` | `diff_local_resumo_Pn.csv` (e, com `csv`, `diff_local_Pn.csv`): o gate da extração local ao diff (`revarq-validate-diff-local`). |
| `dados/` | Só com `storage.adapter = "csv"`: CSVs do contrato por integrante (`_Pn`), os consolidados (`_consolidado`) e `repos_final.csv`. Com `sqlite` os dados ficam em `revarq_P1.sqlite` a `revarq_P6.sqlite`, `revarq_consolidado.sqlite` e `revarq_final.sqlite`, direto em `data_dir`. |
| `exportacao/` | CSVs gerados por `revarq-export-csv`, com os cabeçalhos do contrato, qualquer que seja o backend. |
| `metricas/` | `metricas_pr_consolidado.csv` e `metricas_release_consolidado.csv` (piloto); com `[study] window_end`, também `metricas_pr_sar_consolidado.csv` e `metricas_modulo_janela_consolidado.csv`. |
| `analise/` | Tabelas das análises do protocolo (`rq1_*.csv` a `rq4_*.csv`, `poder.csv`, `confiabilidade_sar.csv`) e as do piloto (`piloto_rq*.csv`). |
| `graficos/` | Gráficos em PNG (`rq1_*.png` a `rq4_*.png` e os `piloto_rq*.png`). |
| `logs/` | `execucao_Pn.log`, `progresso_Pn.csv` (só no `csv`; no `sqlite` o checkpoint fica no banco), `qc_coleta_Pn.csv`, `metadados_Pn.json`, `validacao_Pn.txt`, `extratibilidade_Pn.csv` (escrito pela validação quando há dados de snapshot) e `justificativas_Pn.txt` (este último você escreve). |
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
    adapters/     CSV, SQLite, GitHub, git, extratores, estatística
    factories/    escolha dos adapters e o Container
    config/       leitura do revarq.toml
    cli/          um comando fino por etapa
  tests/          unit, e2e (com fakes), fixtures
```

## Documentação

- [Mudanças da coleta](docs/mudancas_da_coleta.md): o que mudou em relação ao piloto, a medição nova (Plano 10), o SAR por ranks e a análise do protocolo (Plano 11), a seleção do protocolo (Plano 12), como começar uma coleta nova, rate limit, os limites conhecidos e o que falta.
- [Arquitetura](docs/arquitetura.md): camadas, portas, factories, o adaptador SQLite e como criar um adapter novo.
- [Etapas](docs/etapas.md): o que cada uma das 11 etapas e as seis da medição nova lê, escreve e decide, e a ordem de execução.
- [Resiliência](docs/resiliencia.md): cadeia HTTP, checkpoint por unidade e por PR, controle de qualidade, `--force`, `--only` e o que fazer quando algo cai.
- [Coleta em grupo](docs/coleta_em_grupo.md): o que o funil grava de cada PR, uma pista por token, `jobs = 0`, partição entre máquinas (`own_partition`), `scripts/coletar.sh` e espera por queda de rede.
- [Pendências da próxima etapa](docs/pendencias_proxima_etapa.md): o que ficou para o teste do fluxo inteiro (lote maior, congelamento, TypeScript, máquinas reais, métricas v1.3).
- [Auditoria do funil](docs/auditoria_funil.md): a revisão completa do funil v1.3, o que foi conferido contra a API real, os defeitos achados e corrigidos e as pendências que dependem de decisão.
- [Análise](docs/analise.md): como rodar e ler as tabelas e os gráficos das análises do protocolo (população, `classe`, `status`, poder, atenuação, bootstrap e a escala do efeito) e as do piloto, exploratórias.
- [Extratores](docs/extratores.md): instalação e uso do dependency-cruiser e do grimp, a extração local ao diff e a resolução de imports do TypeScript.
- [Docker](docs/docker.md): contêiner opcional com todas as ferramentas.

## Dados do piloto

Os arquivos de arestas **do piloto** (`arestas_P*.csv` e `arestas_consolidado.csv`) são grandes
demais para o GitHub e estão no Dropbox, compactados em `.csv.gz`. São dados exploratórios e o formato novo não os lê:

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