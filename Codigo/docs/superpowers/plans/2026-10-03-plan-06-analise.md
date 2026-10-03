# Plano 6: Análise estatística — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** a etapa 11 (`revarq-analyze`): lê as métricas e os consolidados e gera as tabelas `analise/rq<n>_*.csv` e os gráficos `graficos/rq<n>_*.png` das RQ1 a RQ4 (seção 5.11 do design).

**Architecture:** as análises são casos de uso em `application/analysis/`, que só conhecem as portas `StatisticalTests`, `ChartRenderer` e `AnalysisSink` e usam `float`/`list` simples (sem numpy). Os adapters em `adapters/analysis/` implementam as portas com scipy, statsmodels e matplotlib (backend `Agg`). Os arquivos de saída são tabelas CSV simples, gravadas pelo adapter `CsvAnalysisSink` (não fazem parte do contrato de dados).

**Tech Stack:** Python 3.12, scipy, statsmodels, matplotlib, pytest, mypy strict, ruff.

**Base:** `pipeline/247b-checked-starters`.

## Convenções

As dos Planos 1–5: uma branch `pipeline/NNN-slug` por tarefa, um commit, título exato, sem trailer `Co-Authored-By`, TDD real, API pública exata. Os testes de estatística comparam com valores calculados à mão ou com resultados conhecidos (exemplos de livro), com tolerância explícita. Os testes de gráfico conferem que o PNG foi gravado e que não está vazio, sem comparar pixels. **Só a Task 257 mexe em `pyproject.toml`/`uv.lock`.**

## Decisões deste plano (opção recomendada)

- **Mann-Kendall:** implementado com `scipy.stats.kendalltau(tempo, valores)` (equivalente ao teste de tendência de Mann-Kendall quando não há empates; com empates, o `tau-b` do scipy os corrige). Tendência: `increasing`/`decreasing` se `p < 0.05`, senão `none`. Séries com menos de 4 pontos válidos, ou constantes, dão `none` com `p = None`.
- **Correlação:** Spearman, bicaudal, com `rho`, `p` e `n`. Menos de 3 pares dá `rho = None`.
- **Regressão OLS:** statsmodels, com constante, erros padrão clássicos e variáveis categóricas como dummies (`drop_first=True`, a categoria de referência é a primeira em ordem alfabética). Colunas constantes são removidas e a remoção é registrada.
- **Concentração (RQ1):** fração da soma do SAR que está nos 20% dos PRs com maior SAR (`ceil(0.2 × n)` PRs).
- **Linguagem de um PR/repo:** vem do `repos_consolidado.csv` (`repos_final`).
- **Dados ausentes:** vazio nunca vira 0. Valores `None` são ignorados nas estatísticas, e a quantidade ignorada vai numa coluna `n_ignorados`.
- **Saída:** CSV UTF-8, cabeçalho em `snake_case`, números com ponto decimal e 6 casas, vazio para ausente.

---

## Fase A — Portas, adapters e infraestrutura

### Task 257: dependências
Branch `pipeline/257-analysis-dependencies` · Título `build(deps): add scipy, statsmodels and matplotlib`
Resumo: bibliotecas da análise.
- `uv add scipy statsmodels matplotlib` (versões atuais). Teste: `test_analysis_libraries_are_importable` (importa as três e `matplotlib.use("Agg")`).

### Task 258: porta `StatisticalTests`
Branch `pipeline/258-statistical-tests-port` · Título `feat(ports): add the StatisticalTests port`
Resumo: estatística sem acoplar a nenhuma biblioteca.
- `ports/statistical_tests.py` com os tipos frozen:
  - `Descriptives(n, mean, std, minimum, q1, median, q3, maximum, skewness)`, tudo `float | None` exceto `n: int` (vazio quando `n == 0`; `std` e `skewness` vazios com `n < 2` e `n < 3`);
  - `Correlation(rho: float | None, p_value: float | None, n: int)`;
  - `Trend(tau: float | None, p_value: float | None, direction: Literal["increasing", "decreasing", "none"], n: int)`;
  - `RegressionTerm(name, coefficient, std_error, p_value)`, `Regression(terms: tuple[RegressionTerm, ...], r_squared: float | None, n: int, dropped: tuple[str, ...])`.
- `StatisticalTests(Protocol)` com `descriptives(values: Sequence[float]) -> Descriptives`, `spearman(x, y) -> Correlation`, `trend(values: Sequence[float | None]) -> Trend` (a posição é o tempo; `None` é ignorado mas mantém a posição), `ols(y: Sequence[float], predictors: Mapping[str, Sequence[float | str]]) -> Regression` (coluna de `str` vira dummies).
- Testes: um fake satisfaz o Protocol; os tipos validam `n ≥ 0`.

### Task 259: porta `ChartRenderer`
Branch `pipeline/259-chart-renderer-port` · Título `feat(ports): add the ChartRenderer port`
Resumo: gráficos descritos por dados.
- `ports/chart_renderer.py`: `HistogramSpec(title, x_label, values, bins=20)`, `LineSeries(label, x: tuple[float, ...], y: tuple[float | None, ...])`, `LinesSpec(title, x_label, y_label, series)`, `ScatterSpec(title, x_label, y_label, x, y, fit_line: bool = False)`, `ChartRenderer(Protocol)` com `render(spec: HistogramSpec | LinesSpec | ScatterSpec, target: Path) -> None`.
- Validação: `bins ≥ 1`, listas de mesmo tamanho, título não vazio (`ContractViolation`).
- Testes: validações e conformidade de um fake.

### Task 260: porta `AnalysisSink`
Branch `pipeline/260-analysis-sink-port` · Título `feat(ports): add the AnalysisSink port`
Resumo: onde as análises gravam tabelas e gráficos.
- `ports/analysis_sink.py`: `AnalysisSink(Protocol)` com `table(name: str, header: Sequence[str], rows: Iterable[Sequence[float | int | str | None]]) -> None` e `chart_path(name: str) -> Path`. `name` é um slug (`[a-z0-9_]+`), senão `ContractViolation`.
- `tests/fakes/fake_analysis.py`: `FakeStatisticalTests` (valores roteirizados), `FakeChartRenderer` (registra `(spec, target)`) e `FakeAnalysisSink` (guarda as tabelas em memória e devolve `Path(f"/fake/{name}.png")`).
- Testes: validação do slug; os fakes.

### Task 261: estatísticas descritivas e Spearman com scipy
Branch `pipeline/261-scipy-statistics` · Título `feat(analysis): compute descriptives and Spearman with scipy`
Resumo: o primeiro adapter de `StatisticalTests`.
- `adapters/analysis/scipy_statistics.py`: `ScipyStatistics` com `descriptives` (quartis por interpolação linear; `skewness` com `scipy.stats.skew(bias=False)`) e `spearman` (`scipy.stats.spearmanr`). NaN/inf nas entradas dão `ContractViolation`; comprimentos diferentes também. Constante em x ou y dá `rho=None`.
- `trend` e `ols` ficam para as tarefas seguintes (levantam `NotImplementedError` até lá, só dentro desta tarefa).
- Testes: exemplo de livro para Spearman (`x=[1,2,3,4,5]`, `y=[5,6,7,8,7]` → `rho=0.8208…`); descritivas de `[1,2,3,4,100]` calculadas à mão; vazio; constante.

### Task 262: tendência de Mann-Kendall
Branch `pipeline/262-mann-kendall-trend` · Título `feat(analysis): add the Mann-Kendall trend test`
Resumo: `ScipyStatistics.trend`.
- Usa `kendalltau(posições, valores)` sobre os pontos não `None`. Menos de 4 pontos ou série constante → `direction="none"`, `p_value=None`. `direction` é `increasing`/`decreasing` se `p < 0.05` conforme o sinal de `tau`.
- Testes: série crescente de 6 pontos; decrescente; constante; com `None` no meio (a posição conta); 3 pontos.

### Task 263: regressão OLS
Branch `pipeline/263-ols-regression` · Título `feat(analysis): add OLS regression with dummy variables`
Resumo: `StatsmodelsRegression` implementa `ols`.
- `adapters/analysis/statsmodels_regression.py`: `StatsmodelsRegression.ols(y, predictors)`; colunas `str` viram dummies com `pandas.get_dummies(drop_first=True)` (a referência é a primeira em ordem alfabética); colunas constantes e dummies sem variação são removidas e listadas em `dropped`; menos observações que parâmetros dá `ContractViolation`. `ScipyStatistics` e `StatsmodelsRegression` são compostos por `AnalysisStatistics(StatisticalTests)` em `adapters/analysis/analysis_statistics.py`, que delega cada método.
- Testes: `y = 2 + 3x` exato (coeficientes e `r_squared = 1`); com uma categoria; coluna constante removida; poucas observações.

### Task 264: gráficos com matplotlib
Branch `pipeline/264-matplotlib-charts` · Título `feat(analysis): render charts with matplotlib`
Resumo: `ChartRenderer` real.
- `adapters/analysis/matplotlib_renderer.py`: `MatplotlibChartRenderer` (backend `Agg`, sem janelas) desenha histograma, linhas (com `None` quebrando a linha) e dispersão (com reta de ajuste por mínimos quadrados se `fit_line`), grava PNG (dpi 150) de forma atômica (arquivo temporário + `os.replace`) e fecha a figura. Cria a pasta de destino se não existir.
- Testes: cada tipo grava um PNG com assinatura `\x89PNG`; a pasta é criada; `None` não quebra; nenhuma figura fica aberta (`plt.get_fignums() == []`).

### Task 265: gravação das tabelas
Branch `pipeline/265-csv-analysis-sink` · Título `feat(analysis): write analysis tables and chart paths`
Resumo: `CsvAnalysisSink`.
- `adapters/analysis/csv_analysis_sink.py`: `CsvAnalysisSink(tables_dir: Path, charts_dir: Path)`. `table` grava `<tables_dir>/<name>.csv` de forma atômica (UTF-8, `\n`, vazio para `None`, números de ponto flutuante com 6 casas e inteiros sem casas; `nan`/`inf` dão `ContractViolation`). `chart_path` devolve `<charts_dir>/<name>.png`.
- Testes: formatação; atomicidade (sem arquivo temporário sobrando); NaN rejeitado; slug inválido.

## Fase B — Análises (`application/analysis/`)

Cada análise recebe só portas e dados simples; entradas e saídas estão descritas por tarefa. `AnalysisInput` (Task 266) é o conjunto de dados lidos uma vez.

### Task 266: dados da análise
Branch `pipeline/266-analysis-input` · Título `feat(analysis): gather the analysis input`
Resumo: junta métricas, PRs, deltas e linguagem.
- `application/analysis/analysis_input.py`: `AnalysisInput(language_of: Mapping[RepoId, Language], pr_metrics: tuple[PullRequestMetricsRecord, ...], release_metrics: tuple[ReleaseMetricsRecord, ...], pull_requests: tuple[PullRequestRecord, ...])`.
  - `languages() -> tuple[Language, ...]` ordenado.
  - `pr_metrics_of(language: Language | None)` (`None` = geral).
  - Um repo sem linguagem conhecida dá `ContractViolation`.
- Testes: filtros por linguagem e ordem.

### Task 267: RQ1
Branch `pipeline/267-analysis-rq1` · Título `feat(analysis): analyze review activity distributions`
Resumo: descritivas e concentração.
- `application/analysis/rq1.py`: `analyze_rq1(data, stats, charts, sink)`. Para cada métrica (`dr`, `ti`, `ar`, `sar`, `n_revisores`) e cada escopo (`geral` e cada linguagem), grava a tabela `rq1_descritivas` com `escopo, metrica, n, media, desvio, minimo, q1, mediana, q3, maximo, assimetria`; a tabela `rq1_concentracao` com `escopo, n_prs, prs_top20, fracao_sar_top20`; e um histograma por métrica no escopo geral (`rq1_hist_<metrica>`).
- `n_revisores` vem de `PullRequestRecord.reviewer_count`, pareado por `(repo, pr_id)` (PR sem métrica dá `ContractViolation`).
- Testes com fakes: tabelas e histogramas esperados; concentração calculada à mão com 10 PRs (os 2 maiores concentram a fração esperada); escopo sem PRs grava `n=0` e vazios.

### Task 268: RQ2
Branch `pipeline/268-analysis-rq2` · Título `feat(analysis): analyze instability trends`
Resumo: ASI por release e tendência.
- `application/analysis/rq2.py`: `analyze_rq2(data, stats, charts, sink)`. Grava `rq2_asi_por_release` (`repo_id, linguagem, release, asi, delta_i_release`), `rq2_tendencia_por_repo` (`repo_id, linguagem, n, tau, p, tendencia`, usando `stats.trend` sobre o ASI de R0 a R5, com `None` onde falta) e `rq2_resumo_linguagem` (`linguagem, repos, crescente, decrescente, sem_tendencia, tau_mediano`). Gráfico `rq2_asi_linhas`: uma série por repo, no eixo x R0 a R5.
- Testes: um repo crescente, um decrescente e um constante; ASI ausente numa release.

### Task 269: RQ3
Branch `pipeline/269-analysis-rq3` · Título `feat(analysis): analyze review activity against instability change`
Resumo: SAR vs ΔI.
- `application/analysis/rq3.py`: `analyze_rq3(data, stats, charts, sink)`, só com PRs da subamostra com `delta_i` presente. Grava `rq3_correlacao` (`par` = `sar~delta_i` e `sar~delta_relativo`, `rho, p, n`) e `rq3_regressao` (`termo, coeficiente, erro_padrao, p, r2, n, descartados`), com `delta_relativo ~ sar + linhas_alteradas + modulos_prop + tipo_pr`. Gráfico de dispersão `rq3_sar_delta_relativo` com reta.
- Testes: dados sintéticos com relação conhecida (o `rho` esperado é calculado à mão); sem PRs na subamostra grava tabelas vazias sem falhar.

### Task 270: RQ4
Branch `pipeline/270-analysis-rq4` · Título `feat(analysis): analyze the period-level relation`
Resumo: SAR médio do período vs ΔI da release.
- `application/analysis/rq4.py`: `analyze_rq4(data, stats, charts, sink)`. Os pares são `(repo, release)` com `sar_medio_periodo` e `delta_i_release` ambos presentes. Grava `rq4_correlacao` (`escopo` = geral e cada linguagem, `rho, p, n`), `rq4_regressao` (OLS de `delta_i_release ~ sar_medio_periodo`) e a dispersão `rq4_sar_delta_release` com reta.
- Testes: um conjunto pequeno com `rho` conhecido; escopo por linguagem; sem pares dá `n=0`.

### Task 271: etapa 11
Branch `pipeline/271-analyze-stage` · Título `feat(stages): run the analysis stage`
Resumo: `Analyze` junta as quatro análises.
- `application/stages/analyze.py`: `Analyze(source: AnalysisSource, stats, charts, sink, logger)` com `run() -> None`. A nova porta `ports/analysis_source.py` (`AnalysisSource.load() -> AnalysisInput`) é implementada em `adapters/storage/analysis_loader.py` com o `CsvStorageBackend` lendo `metricas_pr`, `metricas_release`, `pr_dados`, `repos` com suas sufixos `consolidado`. Arquivo ausente ou vazio dá `ContractViolation("run revarq-compute-metrics first")`. As quatro análises rodam em ordem RQ1→RQ4. Falha numa análise não impede as outras: o erro vai para `logger.failure` e, no fim, a etapa levanta `PermanentError` listando as que falharam.
- Testes com fakes: as quatro rodam; uma falha não impede as demais; dados ausentes; o loader lê CSVs reais de `tmp_path`.
