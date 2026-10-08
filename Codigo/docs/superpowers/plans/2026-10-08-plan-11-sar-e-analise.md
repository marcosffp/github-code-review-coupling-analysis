# Plano 11: SAR por ranks e análise estatística do protocolo — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** calcular o SAR como o protocolo manda (ranks percentis, componentes guardados, residual e encolhido) e trocar a análise das RQ1 a RQ4 pelas especificações fixadas antes (seção 9): resposta `log1p(churn_total)` sobre o SAR residual com erro padrão agrupado por repositório, modelo misto para o crescimento de fronteira por módulo e janela, bootstrap de repositórios, poder e atenuação.

**Por que:** o SAR do piloto era min-max sobre caudas pesadas (82,7% da variância vinha de AR e NR), a análise usava erro padrão clássico e a unidade do RQ4 era o repositório inteiro (lições L4, L10, L11, L23, L24, L25, L26). Os Planos 9 e 10 já coletam os dados certos; este plano muda **como se mede e se analisa**.

**Architecture:** continua no pipeline existente. As métricas ganham colunas e tabelas novas (`metricas_pr`, `metricas_modulo_janela`) a partir de `pr_dados`, `pr_arquivos`, `pr_arestas`, `modulo_janela`; as etapas `compute-metrics` e `analyze` passam a usá-las. O que fica legado (ΔI por PR, ASI por release, `delta_pr`, `acoplamento`, `releases`) **continua existindo e funcionando** como análise exploratória do piloto, marcado como tal na documentação e no cabeçalho dos arquivos de saída; a remoção dessas etapas e tabelas fica para um plano de limpeza depois da validação com dados reais. Regressão, modelo misto, bootstrap e poder ficam em `adapters/analysis/` atrás de portas novas (a regra de arquitetura proíbe numpy, scipy, pandas e statsmodels em `domain`, `ports` e `application`).

**Tech Stack:** Python 3.12, numpy, scipy, pandas e statsmodels (já dependências do projeto). Nenhuma dependência nova.

**Base:** `master` (Planos 8, 9 e 10 mergeados).

## Decisões deste plano (já tomadas; não perguntar)

1. **População principal (9):** PRs humanos integrados, **incluindo os sem revisão**, com `janela_fixa` definida e ao menos um arquivo de produção. Sensibilidades como conjuntos nomeados no código: só revisados, sem bots, sem agentes de IA, sem PRs que criam ou removem módulo, sem PRs com ≥ 100 arquivos.
2. **SAR (6.4):** componentes `dr`, `ti`, `ar`, `nr` guardados separadamente, mais número de aprovações, de "changes requested", tempo até a primeira revisão, comentários de conversa e fração de comentários do autor. **SAR principal** = média dos ranks percentis dos quatro componentes, calculado sobre a população principal e por linguagem **não separada** (um único conjunto), com empates pela média dos ranks. Sensibilidades: min-max e winsorizado a 1%/99% (guardados em colunas à parte). `nr` inclui 0.
3. **SAR residual:** resíduo do SAR principal sobre `log1p(linhas_alteradas)`, `log1p(arquivos_alterados)`, número de módulos tocados e tipo de PR (dummies), com **efeito fixo de repositório** (dummies de repositório). Guardado em `sar_residual`. É a explicativa do RQ3.
4. **SAR encolhido (empirical Bayes) por módulo × janela:** para cada unidade, a média do SAR principal dos PRs que tocaram o módulo na janela, encolhida em direção à média global do módulo por `n/(n+k)`, com `k` estimado pela razão das variâncias (momentos). Documente a fórmula e os casos de borda (unidade com 1 PR). Guardado em `sar_encolhido` e `n_prs`. É a explicativa do RQ4.
5. **RQ3 principal (9):** OLS de `log1p(churn_total)` sobre `sar_residual`, `log1p(linhas_alteradas)`, `log1p(arquivos_alterados)`, número de módulos tocados e tipo de PR, **erro padrão agrupado por repositório** (cluster-robust, com a correção de pequeno número de clusters padrão do statsmodels), nos PRs com `pr_arestas.status = ok`. Secundárias declaradas: modelo em duas partes (logística para churn > 0 e OLS para a magnitude), estratos de tamanho, interação SAR × linguagem, respostas `churn_entre`, `churn_intra`, `delta_fronteira`.
6. **RQ4 principal (9):** modelo misto (intercepto aleatório por repositório e por módulo aninhado) do crescimento relativo de fronteira, limitado a [p1, p99], sobre `sar_encolhido`, com unidade módulo × janela de 30 dias e **mínimo de 3 PRs** (`n_prs`). Secundárias: janelas de 60 dias (agregação de duas janelas), mínimo de 2 e de 5 PRs, defasagem de 1 janela, sem os três maiores crescimentos. Parâmetros em `[analysis]` do `revarq.toml` (`min_prs_per_unit`, `growth_clip_percentiles`), padrões do protocolo marcados **[calibrar]**.
7. **RQ1 (9):** descritivas e concentração (os 20% de PRs com maior SAR e a fração da atividade que concentram), por linguagem e por repositório. **RQ2 (9):** número de arestas entre módulos por snapshot e linguagem, modelo misto linear × quadrático (teste da razão de verossimilhança, AIC, BIC) e Mann-Kendall por repositório; PELT não entra.
8. **Poder e leitura (9):** para cada teste principal, ρ mínimo detectável (80% e 90%) com n efetivo (Kish e conservador), atenuação pela confiabilidade medida do SAR (split-half do SAR por unidade, dentro do repositório) e a verificação "o IC exclui |ρ| ≥ 0,30" nas escalas observada e do construto. **Bootstrap de repositórios inteiros**, 2.000 reamostragens, semente 42 (`run.seed`), sobre os dois testes principais; erro padrão clássico ao lado do agrupado como robustez.
9. **Gates G8 e G10:** `confiabilidade_sar.csv` (split-half do SAR por unidade, dentro do repositório) e `poder.csv` são relatados com a marca `ok`/`abaixo do corte` (G8 ≥ 0,5, G10 ρ mínimo ≈ 0,15, cortes em `[analysis]`), sem interromper a análise.
10. **Comparações múltiplas (9):** só RQ3 e RQ4 são testes principais; todas as outras saídas levam a coluna `classe` = `principal` ou `exploratoria`.
11. **Os testes comparam com cálculo à mão ou com statsmodels/scipy chamados diretamente no teste**, nunca só com a própria implementação.
12. **Convenções do projeto:** código em inglês; docstrings, documentação e cabeçalhos de CSV em português; funções pequenas, visibilidade explícita; teste de arquitetura; um commit por tarefa, título exato, **sem `Co-Authored-By`**.

## Convenções

Uma branch `pipeline/NNN-slug` por tarefa, um commit, título exato. TDD. Durante o desenvolvimento cada agente roda lint, tipos e **só os testes das áreas que mexeu**; a suíte completa roda uma vez, no fim, antes do merge. Testes numéricos com tolerâncias explícitas e sementes fixas. Nenhum teste toca rede ou token.

## Tarefas

### Task 500: SAR por ranks e componentes guardados
Branch `pipeline/500-sar-ranks` · Título `feat(metrics): compute the SAR from percentile ranks and keep its components`
Resumo: o SAR principal do protocolo, com sensibilidades.
- Em `domain/metrics/` e `application/pull_request_metrics.py`: novo `RankSarScorer` (ranks percentis com média nos empates, média simples dos quatro componentes) ao lado do `ReviewActivityScorer` min-max existente, que continua para o caso legado; versões `sar_minmax` e `sar_winsor` (1%/99%) para sensibilidade. Os componentes extras (aprovações, "changes requested", tempo até a primeira revisão, comentários de conversa, fração de comentários do autor) vêm de `reviews`, `comentarios_inline`, `comentarios_conversa` e `pr_dados` (Plano 9); nenhum vem de nova coleta.
- Nova tabela `metricas_pr` (esquema, registro, exportação, consolidação, validação de chave): uma linha por PR da população principal com `repo_id, pr_id, linguagem, janela_fixa, dr, ti, ar, nr, n_aprovacoes, n_changes_requested, horas_ate_primeira_revisao, n_comentarios_conversa, fracao_comentarios_autor, sar, sar_minmax, sar_winsor, linhas_alteradas, arquivos_alterados, n_modulos_tocados, tipo_pr, e_bot, e_agente_ia, teve_revisao_humana, cria_ou_remove_modulo, pr_grande`. A tabela legada `metricas_pr_consolidado` **não muda**.
- Testes: ranks com empates e valores conhecidos à mão, SAR de PR sem nenhuma revisão (nr = 0, ar = 0: entra na população), componentes guardados, sensibilidades, determinismo, ambos os adaptadores.

### Task 501: SAR residual
Branch `pipeline/501-sar-residual` · Título `feat(metrics): compute the residual SAR with repository fixed effects`
Resumo: o SAR sem o efeito do tamanho do PR.
- Porta `ports/regression_residuals.py` (função pura: matrizes → resíduos) com adaptador em `adapters/analysis/` (statsmodels OLS com dummies de repositório e de tipo de PR). O caso de uso em `application/` monta as variáveis `log1p(linhas)`, `log1p(arquivos)`, `n_modulos_tocados`, tipo de PR. Coluna `sar_residual` em `metricas_pr`; trata colinearidade (dummy de categoria de referência) e repositório com um PR.
- Testes: dados sintéticos com efeito de tamanho conhecido (o resíduo fica sem correlação com o tamanho), comparação com `statsmodels` chamado direto no teste, repositório com um PR, tipo de PR ausente.

### Task 502: SAR encolhido por módulo e janela
Branch `pipeline/502-sar-shrunk` · Título `feat(metrics): shrink the SAR per module and window with empirical Bayes`
Resumo: o explicativo do RQ4.
- Função pura em `domain/metrics/` (fórmula da decisão 4) e novo caso de uso que une `metricas_pr` (SAR dos PRs), `pr_arestas.modulos_tocados` e `modulo_janela`, gravando a tabela `metricas_modulo_janela` (`repo_id, modulo, janela, n_prs, sar_medio, sar_encolhido, b, b_anterior, crescimento_relativo, crescimento_absoluto, crescimento_por_30_dias, linguagem`).
- Testes: valores à mão, unidade com 1 PR, variância entre unidades zero, módulo sem PR (sem `sar_encolhido`), ambos os adaptadores.

### Task 503: etapa `compute-metrics` com as tabelas novas
Branch `pipeline/503-compute-metrics-v2` · Título `feat(stages): write the new metric tables in compute-metrics`
Resumo: liga as três tarefas anteriores à etapa existente.
- `compute-metrics` passa a gravar também `metricas_pr` e `metricas_modulo_janela` (consolidadas), sem alterar as saídas legadas. Requer `[study]` configurado e dados de `pr_arestas`/`modulo_janela`; sem eles a parte nova é pulada com aviso (o piloto antigo continua funcionando). Exportação, consolidação, validação (chave única, `pr_id` presente em `pr_dados`, contagens) e documentação mínima da etapa.
- Testes: etapa com e sem os dados novos, `jobs=1`/`jobs=4`, ambos os adaptadores.

### Task 510: regressão com erro padrão agrupado e modelo logístico
Branch `pipeline/510-clustered-regression` · Título `feat(analysis): add clustered-standard-error regression and logistic models`
Resumo: o motor estatístico do RQ3.
- Portas em `ports/` e adaptadores em `adapters/analysis/` (statsmodels): `fit_ols(y, X, clusters)` com covariância agrupada por repositório (correção de pequeno número de clusters), `fit_logit(y, X, clusters)`, ambos devolvendo coeficientes, erro padrão agrupado, erro padrão clássico, IC, p, `n`, `n_clusters`, R². Tipos de resultado imutáveis no domínio.
- Testes: comparação com `statsmodels` direto, com dados sintéticos de efeito conhecido, cluster único (erro claro), colunas constantes, perfeita separação na logística (resultado marcado como não convergido, sem exceção).

### Task 511: modelo misto e comparação linear × quadrática
Branch `pipeline/511-mixed-models` · Título `feat(analysis): add mixed models and the linear versus quadratic comparison`
Resumo: o motor do RQ2 e do RQ4.
- Porta e adaptador (statsmodels `MixedLM`): `fit_mixed(y, X, groups, nested_groups)` com intercepto aleatório por repositório e por módulo aninhado; `compare_trend_models(y, t, groups)` com linear e quadrático (razão de verossimilhança com ML, AIC, BIC); Mann-Kendall por repositório (reaproveite o existente em `ScipyStatistics.trend`). Resultado marca convergência e singularidade; falha de convergência não derruba a análise.
- Testes: dados sintéticos com efeito conhecido, tendência quadrática verdadeira, grupo de tamanho 1, não convergência.

### Task 512: bootstrap de repositórios, poder e atenuação
Branch `pipeline/512-bootstrap-power` · Título `feat(analysis): add repository bootstrap, power and attenuation`
Resumo: o rigor do protocolo (L24, L25).
- Porta e adaptador: `bootstrap_clusters(data, statistic, n=2000, seed)` reamostrando repositórios inteiros, devolvendo percentis 2,5/97,5 e o desvio; `minimum_detectable_rho(n_effective, power)`, n efetivo por Kish (`(Σ n_i)² / Σ n_i²`) e o conservador (número de repositórios), `split_half_reliability(units)` do SAR por unidade (Spearman-Brown), `attenuation_corrected(rho, reliability)`, e `ci_excludes(rho_threshold)`. Determinístico dada a semente.
- Testes: valores conhecidos de poder (comparação com a fórmula fechada), Kish com tamanhos iguais e desiguais, atenuação, reprodutibilidade da semente, bootstrap de uma estatística conhecida (média).

### Task 520: RQ1 e RQ2 conforme o protocolo
Branch `pipeline/520-rq1-rq2` · Título `feat(analysis): rewrite RQ1 and RQ2 as fixed in the protocol`
Resumo: concentração e evolução das arestas.
- `application/analysis/rq1.py`: descritivas e concentração do top 20% do SAR principal, por linguagem e repositório, sobre a população principal e as sensibilidades da decisão 1. `rq2.py`: arestas entre módulos por snapshot e linguagem (de `modulo_janela` ou `arestas_snapshot`), modelo misto linear × quadrático e Mann-Kendall por repositório. Saídas em `analise/` com a coluna `classe`. As versões legadas ficam sob `analise/piloto_*` (mesmo cálculo antigo, sem mudar números) com cabeçalho "exploratória do piloto".
- Testes: conjuntos sintéticos com valores à mão, ambos os adaptadores de leitura, saída determinística.

### Task 521: RQ3 principal e secundárias
Branch `pipeline/521-rq3` · Título `feat(analysis): compute the RQ3 main test and its secondary analyses`
Resumo: SAR residual × churn.
- `application/analysis/rq3.py` com a especificação da decisão 5: modelo principal, erro padrão agrupado e clássico lado a lado, bootstrap de repositórios (n e semente de `[analysis]`/`run.seed`), poder e atenuação, e as secundárias (duas partes, estratos de tamanho, interação SAR × linguagem, respostas alternativas), cada linha com `classe`. Saídas `rq3_principal.csv`, `rq3_secundarias.csv`, `rq3_robustez.csv` (sem cada linguagem, sem PRs que criam módulo, sem ≥ 100 arquivos, SAR min-max e winsorizado) e `poder.csv`/`confiabilidade_sar.csv`.
- Testes: dados sintéticos com efeito conhecido recuperado dentro da tolerância, com e sem efeito (o nulo não vira significativo), o erro padrão agrupado maior que o clássico num caso com correlação dentro do repositório, reprodutibilidade, uma RQ falha não impede as outras.

### Task 522: RQ4 principal e secundárias
Branch `pipeline/522-rq4` · Título `feat(analysis): compute the RQ4 main test and its secondary analyses`
Resumo: SAR encolhido × crescimento de fronteira.
- `application/analysis/rq4.py` com a especificação da decisão 6 (modelo misto, mínimo de 3 PRs, crescimento limitado a [p1, p99], layout fixo) e as secundárias; mesmas saídas de poder, bootstrap e robustez. Chaves de `[analysis]`: `min_prs_per_unit`, `growth_clip_percentiles`, `bootstrap_replicates`, `reliability_min`, `mde_target`, com validação e `revarq.example.toml`.
- Testes: como na 521, mais unidade com menos de 3 PRs excluída, clipping nos percentis, defasagem de 1 janela, janelas de 60 dias.

### Task 523: etapa `analyze` e teste ponta a ponta
Branch `pipeline/523-analysis-e2e` · Título `test(e2e): prove the new analysis runs end to end and reproducibly`
Resumo: a ligação final.
- `Analyze` passa a executar RQ1 a RQ4 novas e as legadas, nomeando as saídas; gráficos mínimos novos (concentração, efeito principal com IC agrupado e por bootstrap). Teste e2e: reaproveite o mundo sintético do Plano 10 (`tests/e2e/`), rode as etapas até `compute-metrics` e `analyze` com `jobs=1`/`jobs=4` e `csv`/`sqlite`, compare byte a byte as saídas de `analise/` e valide que o pipeline legado do piloto continua passando.

### Task 524: documentação
Branch `pipeline/524-analysis-docs` · Título `docs: document the new SAR and analysis`
Resumo: como ler os resultados.
- `docs/analise.md` (cada tabela e coluna, a classe principal/exploratória, o que cada teste responde, como ler poder, atenuação e bootstrap, limites), `docs/etapas.md` (compute-metrics e analyze), `docs/mudancas_da_coleta.md` (seção do Plano 11 e o que ainda falta: seleção nova, classificador de qualidade, remoção do legado), `README.md`, `revarq.example.toml` (`[analysis]`). Nada afirmado sem conferir no código; o teste de documentação continua verde.
