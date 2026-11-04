# Análise estatística

Esta página explica como rodar a etapa 11 (`revarq-analyze`) e como ler cada tabela e cada gráfico. Voltar para o [README](../README.md). As fórmulas das métricas estão na página de [etapas](etapas.md).

> **Qual análise vale para a coleta do documento v1.3.** As RQs, as hipóteses e o método oficiais estão no documento `Documentacao/revarq_documento_unico_v1.3.md` (seções 6.1, 6.5 e 7.1). Quem responde a elas são as tabelas `*_v13` (`rq1_v13_*` a `rq4_v13_*`, `confirmatorias_v13`, `poder_v13`), descritas em [etapas](etapas.md#etapa-11-analisar-rq1-a-rq4). As tabelas `analise/rq1_*` a `rq4_*` descritas abaixo são o **protocolo anterior** (RQ4 por módulo × janela de 30 dias, sem Holm, "nenhum teste corrigido"): continuam gerando, mas **não** são as análises confirmatórias do v1.3 e não devem ser citadas como tais.
>
> **Duas famílias de saídas.** Com `[study] window_end` no `revarq.toml`, a etapa roda as análises do **protocolo** (RQ1 a RQ4 fixadas antes, seção 9), que gravam `analise/rq*`, `poder.csv` e `confiabilidade_sar.csv` a partir de `metricas_pr_sar`, `pr_arestas` e `metricas_modulo_janela`. Sempre que os dados do piloto existem, a etapa roda também as análises **do piloto** (SAR por min-max, ΔI, erros padrão clássicos), com o mesmo cálculo de antes e os mesmos números, em `analise/piloto_*`; elas são exploratórias e o nome dos arquivos e a coluna `classe` (`exploratoria_piloto`) deixam isso explícito. Os números do piloto sobre a coleta nova não respondem às hipóteses do protocolo.
>
> **Nomes mudaram.** Antes do Plano 11, `analise/rq1_*` a `rq4_*` eram as tabelas do piloto. Hoje esses nomes são das análises do protocolo, e as do piloto passaram para `analise/piloto_rq*` (e `graficos/piloto_rq*`). Não compare um arquivo `rq*` de uma execução antiga com um de hoje. Os arquivos do piloto versionados em `dados/analise/` e `dados/graficos/` continuam com os nomes antigos.
>
> **Nada aqui foi executado com dados reais.** Os testes usam dados sintéticos (um mundo pequeno com git real e consolidados montados à mão, com efeito conhecido). Os números, os cortes e o tempo das análises sobre a coleta de verdade ainda não foram observados.

## Como rodar

Antes: etapas 9 (consolidar) e 10 (métricas) concluídas.

```bash
uv run revarq-analyze --config revarq.toml
```

O comando lê os arquivos consolidados, usa só os repositórios titulares de `repos_consolidado.csv` e grava as tabelas em `analise/` e os gráficos em `graficos/`. Não usa rede. Ignora `--only` e `--force`. Rodar de novo com os mesmos dados e a mesma semente grava os mesmos bytes nas tabelas (o e2e confere isso entre `csv` e `sqlite`).

Falhas:

- **Modelo que não pode ser estimado** (poucos repositórios, poucos dados, colinearidade, não convergência) nas análises do protocolo: o modelo vira uma linha com `status` diferente de `ok` e `mensagem`, e as outras análises seguem. Não é erro de execução e o código de saída continua 0. Nas análises do piloto, o motivo vai para `logs/execucao_Pn.log` e a tabela fica só com o cabeçalho.
- **Análise que falha por outro erro**: as demais ainda rodam e o comando termina com código 1 e `analyses failed: <nomes>`.
- **Dados do piloto ausentes**: sem `[study] window_end`, aborta (`run revarq-compute-metrics first`). Com `window_end`, só pula as análises do piloto, com um aviso.

As tabelas são CSV em UTF-8. Célula vazia significa valor ausente (por exemplo, estatística que não pôde ser calculada). Números decimais saem com 6 dígitos significativos, e não com casas fixas como nos CSVs do contrato.

Escopos: nas tabelas do piloto e no RQ1, `escopo` é `geral` (todos os titulares) ou a linguagem (`python`, `typescript`); no RQ1 há ainda o nível `repositorio`. A coluna `nivel` diz de que tipo é o `escopo`.

## Como ler os resultados

### 1. A população

As análises do protocolo usam `metricas_pr_sar`: todo PR integrado do censo, dos repositórios titulares, com `janela_fixa` definida e ao menos um arquivo de produção (`n_arquivos_producao ≥ 1`). **PRs sem revisão ficam** (o protocolo manda incluí-los; eles ocupam os menores ranks do SAR). **Bots e agentes de IA também ficam**, marcados em `e_bot` e `e_agente_ia`: o código da população principal não os exclui, e eles saem só nas sensibilidades. O texto do protocolo diz "PRs humanos"; o código segue a lista de sensibilidades do mesmo protocolo (sem bots e sem agentes de IA como sensibilidades), então a população principal inclui os dois. Se o grupo quiser outra leitura, é uma decisão a registrar antes da análise principal.

As sensibilidades são subconjuntos nomeados dessa população: `so_revisados`, `sem_bots`, `sem_agentes_ia`, `sem_criacao_ou_remocao_de_modulo` (sai quem sabidamente cria ou remove módulo; sem a marca o PR fica) e `sem_prs_grandes`. Aparecem na coluna `populacao` do RQ1 e como linhas de robustez do RQ3.

Duas populações derivadas: o RQ3 exige ainda `pr_arestas.status = ok` e `sar_residual` calculado (um repositório com um só PR na população não tem SAR residual); o RQ4 usa unidades módulo × janela (abaixo).

### 2. A coluna `classe`

Toda tabela do protocolo traz `classe`:

- `principal`: os **dois** testes principais fixados antes (RQ3 e RQ4, as linhas `modelo = principal` de `rq3_principal.csv` e `rq4_principal.csv`), as linhas de `poder.csv` e a linha `geral` de `confiabilidade_sar.csv`, que ligam-se a eles.
- `exploratoria`: todo o resto (RQ1, RQ2, secundárias, robustez e a confiabilidade por linguagem).
- `exploratoria_piloto`: as tabelas `piloto_*`.

Só `principal` responde às hipóteses; o que for `exploratoria` descreve ou testa a robustez e não entra na decisão. Não há correção de p-valores para comparações múltiplas: o protocolo trata o problema declarando só dois testes principais, e todo o resto é exploratório. Regras de leitura do protocolo: p < 0,05 bicaudal; resultado nulo é nulo; efeito contrário à hipótese é contrário; nada aqui prova causalidade. O protocolo (seção 11) manda rodar a análise principal **uma vez**, sobre o conjunto completo, e reportar todos os resultados, inclusive os contrários.

### 3. A escala do efeito: coeficiente padronizado, não ρ de Spearman

O coeficiente de `sar_residual` (RQ3) ou de `sar_encolhido` (RQ4) está na unidade da resposta (`log1p` de arestas ou crescimento relativo da fronteira). Para comparar com o limiar do protocolo (|ρ| ≥ 0,30) as tabelas trazem `efeito_padronizado`, com `efeito_ic_baixo` e `efeito_ic_alto`:

`efeito_padronizado = coeficiente × dp(x) / dp(y)`

onde `x` é a explicativa e `y` a resposta, no conjunto de observações do modelo (no RQ4, o crescimento já limitado aos percentis). Isso é um **coeficiente padronizado do modelo ajustado** (com os controles), na escala de uma correlação, e **não** o ρ de Spearman: não usa ranks e, com controles, não é a correlação simples. As colunas e as mensagens de `poder.csv` falam em "ρ" (`rho_min_*`, `ic_exclui_030_*`) por herdarem o vocabulário do protocolo; leia como "coeficiente padronizado" e use a comparação com 0,30 como uma referência de magnitude, não como um teste de correlação. O ρ mínimo detectável vem de uma fórmula de correlação (Fisher z) aplicada a esse efeito: é uma aproximação.

### 4. O que `status` significa

Um modelo que falha estatisticamente vira uma linha com `status`, com as colunas de estimativa vazias, `n`/`n_repos` com o que entrou e `mensagem` com o motivo.

| `status` | Onde | Significado |
|---|---|---|
| `ok` | todas | Estimado normalmente. |
| `single_cluster` | regressões (RQ3), bootstrap | Menos de 2 repositórios: o erro padrão agrupado (ou o bootstrap de repositórios) não existe. |
| `single_group` | modelos mistos (RQ2, RQ4) | Menos de 2 grupos para o intercepto aleatório. |
| `insufficient_data` | regressões e mistos | Sem observações, ou observações não excedem o número de termos. |
| `singular` | regressões | Sem variável explicativa que varie, colinearidade perfeita, resposta constante (OLS) ou covariância agrupada não estimável. |
| `singular` | mistos | A variância aleatória foi estimada na fronteira (zero). **As estimativas existem e valem**, mas o efeito aleatório não é identificável: leia com cautela. |
| `rank_deficient` | mistos | Os efeitos fixos são perfeitamente colineares. |
| `separation` | logística (`duas_partes_logistica`) | Resposta de uma só classe ou separação perfeita. |
| `not_converged` | regressões e mistos | O otimizador não convergiu. |
| `unstable` | `bootstrap_status` | Menos da metade das reamostragens produziu estimativa; o resumo do bootstrap fica vazio. |
| `insufficient_units` | `confiabilidade_sar` | Sem unidades suficientes (cada repositório precisa de ao menos 2 unidades com 2 PRs cada) para o split-half. |

Nos mundos pequenos (uma coleta parcial, ou os testes), é normal ver `single_cluster`, `single_group` ou `insufficient_*` nos testes principais: o código documenta o motivo em vez de falhar. `n_repos` (e `n_modulos` no RQ4) dizem de quantos repositórios e módulos o modelo realmente dispunha. `descartados` (RQ3) lista as colunas constantes que o ajuste removeu.

### 5. Como ler o poder: `poder.csv`

Uma linha por teste principal (`rq3` e `rq4`). Responde: "com este tamanho de amostra, que efeito eu conseguiria enxergar?"

- `n` é a soma dos tamanhos dos repositórios (PRs no RQ3, unidades módulo × janela no RQ4) e `n_repos` o número de repositórios.
- `n_efetivo_kish = (Σ nᵢ)² / Σ nᵢ²` leva em conta que repositórios de tamanhos desiguais valem menos que `n` observações independentes; `n_efetivo_conservador` é só o número de repositórios.
- `rho_min_80_*` e `rho_min_90_*` são o menor |efeito| que o teste detectaria com 80% e 90% de poder (bicaudal, 5%), nos dois n efetivos: `tanh((z₁₋α/₂ + z_poder) / √(n − 3))`. Vazio com n efetivo ≤ 3.
- `rho_min_alvo` é `[analysis] mde_target` (0,15) e `g10` compara com ele o `rho_min_80_conservador`: `ok` se ele é menor ou igual ao alvo, `acima do corte` se maior, `indeterminado` se não existe. O gate só informa: a análise não para.
- Leitura: se o `efeito_observado` é menor que o `rho_min` conservador, um resultado nulo **não** mostra ausência de efeito; mostra que o estudo não teria como ver um efeito desse tamanho.
- `ic_exclui_030_observado` e `ic_exclui_030_construto` valem `sim` quando o IC inteiro cai dentro de (−0,30; 0,30) (o efeito moderado do protocolo é descartado) e `nao` caso contrário; vazio sem efeito estimado.

### 6. Como ler a atenuação: `confiabilidade_sar.csv` e as colunas `confiabilidade` e `efeito_construto`

O SAR é medido com ruído, e ruído na explicativa encolhe o efeito estimado em direção a zero (atenuação). `confiabilidade_sar.csv` mede o quanto o SAR se repete: para cada unidade módulo × janela com pelo menos 2 PRs, os PRs são divididos ao acaso em duas metades (100 divisões, semente `run.seed`); calcula-se a correlação entre as médias das duas metades, **dentro do repositório** (tirando a média de cada repositório), e tira-se a média das divisões (`split_half_r`). `spearman_brown = 2r / (1 + r)` corrige para a unidade inteira. Há uma linha `geral` (a usada na atenuação, `principal`) e uma por linguagem (`exploratoria`).

- `g8` compara o `split_half_r` (sem a correção, o mais conservador) com `[analysis] reliability_min` (0,5): `ok`, `abaixo do corte` ou `indeterminado`. Só informa.
- Em `poder.csv`, `confiabilidade` é o `spearman_brown` geral, e `efeito_construto = efeito_observado / √confiabilidade` (com o IC dividido da mesma forma): o efeito que se esperaria se o SAR fosse medido sem ruído. Corrige só a atenuação da explicativa e **não** propaga a incerteza da própria confiabilidade ao IC: trate o intervalo do construto como otimista. Sem confiabilidade, a coluna fica vazia.

### 7. Como ler o bootstrap

Nas linhas de `sar_residual` (RQ3) e `sar_encolhido` (RQ4) dos arquivos `*_principal.csv`, as colunas `bootstrap_*` vêm de um bootstrap de **repositórios inteiros**: sorteia-se, com reposição, tantos repositórios quantos há (`[analysis] bootstrap_replicates`, padrão 2.000; semente `run.seed`, 42 por padrão), refaz-se o modelo e guardam-se os coeficientes. `bootstrap_ic_baixo` e `bootstrap_ic_alto` são os percentis 2,5 e 97,5, `bootstrap_dp` o desvio das réplicas e `bootstrap_validas` quantas réplicas deram estimativa.

- RQ3: a estatística é o coeficiente do OLS de `sar_residual` (o `sar_residual` em si **não** é recalculado a cada réplica; vem de `compute-metrics`).
- RQ4: a estatística é o coeficiente do **OLS** do mesmo modelo, e não do modelo misto (o corte dos percentis é refeito a cada réplica); por isso `bootstrap_estimativa_ols` pode diferir do `coeficiente` misto. O encolhimento (`sar_encolhido`) também não é refeito.
- Compare o IC do bootstrap com o IC agrupado (RQ3) ou de Wald (RQ4): se concordam, a conclusão é robusta ao erro padrão; se divergem, desconfie dos p-valores. Poucos repositórios (dezenas) tornam os dois imprecisos.
- `bootstrap_status`: `ok`, `single_cluster` (menos de 2 repositórios) ou `unstable` (veja a tabela de status).

### 8. Uma ordem de leitura

1. `poder.csv` e `confiabilidade_sar.csv`: o estudo tem poder para o que importa? o SAR é confiável o bastante?
2. `rq3_principal.csv` e `rq4_principal.csv`: `status`, `n_repos`, coeficiente, IC, `p`, `efeito_padronizado` e o bootstrap.
3. Robustez e secundárias, para ver se a conclusão sobrevive a outras escolhas (lembre que são `exploratoria`).
4. RQ1 e RQ2, para descrever os dados.

## Análises do protocolo (RQ1 a RQ4)

Os erros padrão, nos testes principais, são agrupados por repositório (RQ3) ou vêm de um modelo com intercepto por repositório e por módulo (RQ4); o clássico fica ao lado quando existe. Uma análise que falha não impede as outras.

### RQ1: `rq1_descritivas.csv` e `rq1_concentracao.csv`

Colunas de `rq1_descritivas.csv`: `populacao` (a principal ou uma sensibilidade), `nivel` (`geral`, `linguagem`, `repositorio`), `escopo`, `metrica`, `n`, `media`, `desvio`, `minimo`, `q1`, `mediana`, `q3`, `maximo`, `assimetria`, `classe`. As métricas são `dr`, `ti`, `ar`, `nr`, `sar`, `sar_minmax`, `sar_winsor`, `n_aprovacoes`, `n_changes_requested` e `n_comentarios_conversa`. A concentração (`rq1_concentracao.csv`: `populacao`, `nivel`, `escopo`, `n_prs`, `prs_top20`, `fracao_sar_top20`, `classe`): `prs_top20` é `ceil(n/5)` e `fracao_sar_top20` é a fração da soma do SAR principal que esses PRs reúnem (0,2 seria uniforme; vazio se a soma é zero). Por repositório, só na população principal. Histogramas dos componentes e do SAR em `graficos/rq1_hist_{dr,ti,ar,nr,sar}.png`. Tudo `exploratoria`.

### RQ2: arestas entre módulos

`rq2_arestas_por_janela.csv` (`repo_id`, `linguagem`, `janela`, `arestas_entre`, `n_modulos`, `classe`; as arestas entre módulos de um repositório num snapshot são metade da soma de `b` dos módulos, pois cada aresta conta uma vez para cada ponta), `rq2_modelos.csv` e `rq2_comparacao.csv` (modelo misto com intercepto por repositório, linear contra quadrático, por linguagem, ajustado por máxima verossimilhança com o tempo centrado: razão de verossimilhança, AIC, BIC e qual modelo cada critério prefere; o tempo é o número da janela), `rq2_tendencia_por_repo.csv` e `rq2_resumo_linguagem.csv` (Mann-Kendall por repositório) e o gráfico `rq2_arestas_linhas.png`. Os níveis de arestas não são comparáveis entre linguagens, então não há modelo geral. PELT não entra (o protocolo registra que, com 10 pontos, ele sinalizou mudança em 85% de passeios aleatórios). Tudo `exploratoria`.

### RQ3: `rq3_principal.csv`, `rq3_secundarias.csv`, `rq3_robustez.csv`

Colunas: `modelo`, `termo`, `coeficiente`, `erro_padrao_agrupado`, `erro_padrao_classico`, `ic95_baixo`, `ic95_alto`, `p`, `n`, `n_repos`, `r2`, `status`, `descartados`, `mensagem`, `classe` (e, em `rq3_principal.csv`, `efeito_padronizado`, `efeito_ic_baixo`, `efeito_ic_alto`, `bootstrap_dp`, `bootstrap_ic_baixo`, `bootstrap_ic_alto`, `bootstrap_validas` e `bootstrap_status`, preenchidas só na linha de `sar_residual`).

**Principal.** OLS de `log1p(churn_total)` sobre `sar_residual`, `log_linhas`, `log_arquivos`, `n_modulos` e `tipo_pr` (uma dummy por tipo, `tipo_pr_<tipo>`, com a primeira categoria em ordem alfabética como referência), com `erro_padrao_agrupado` por repositório (correção de poucos clusters; p e IC usam t com G−1 graus de liberdade) e `erro_padrao_classico` ao lado, só para comparação. O coeficiente de `sar_residual` é a variação esperada de `log1p(churn_total)` por unidade de SAR residual. O `sar_residual` é o resíduo do SAR sobre tamanho, módulos tocados, tipo e repositório, então o efeito lido é o do SAR além do que o tamanho e o repositório explicam.

**Secundárias** (`rq3_secundarias.csv`, todas as linhas de todos os termos): `duas_partes_logistica` (logística para `churn_total > 0`; `r2` é o pseudo-R² de McFadden), `duas_partes_magnitude` (OLS só nos PRs com churn), `estrato_tamanho_pequeno` (até 50 linhas alteradas), `estrato_tamanho_medio` (até 500) e `estrato_tamanho_grande` (acima), `interacao_sar_linguagem` (SAR residual × linguagem; com uma só linguagem nos dados é o modelo principal repetido) e as respostas `resposta_log1p_churn_entre`, `resposta_log1p_churn_intra` e `resposta_delta_fronteira` (esta com sinal e sem log). Os cortes de 50 e 500 linhas são uma escolha desta implementação.

**Robustez** (`rq3_robustez.csv`, só a linha da explicativa): `sem_python`, `sem_typescript`, `sem_criacao_ou_remocao_de_modulo`, `sem_prs_grandes`, `so_revisados`, `sem_bots`, `sem_agentes_ia`, e `indice_sar`, `indice_sar_minmax` e `indice_sar_winsor`, que trocam o `sar_residual` pelo SAR por ranks, min-max e winsorizado (sem residualizar), mantendo os controles.

### RQ4: `rq4_principal.csv`, `rq4_secundarias.csv`, `rq4_robustez.csv`

Colunas: `modelo`, `termo`, `coeficiente`, `erro_padrao`, `erro_padrao_classico` (só nas linhas OLS), `ic95_baixo`, `ic95_alto`, `p`, `n`, `n_repos`, `n_modulos`, `variancia_repo`, `variancia_modulo`, `variancia_residual`, `status`, `mensagem`, `classe` (e, em `rq4_principal.csv`, `efeito_padronizado`, `efeito_ic_baixo`, `efeito_ic_alto`, `bootstrap_estimativa_ols`, `bootstrap_dp`, `bootstrap_ic_baixo`, `bootstrap_ic_alto`, `bootstrap_validas` e `bootstrap_status`).

Unidade: módulo × janela de 30 dias de `metricas_modulo_janela` com `n_prs >= min_prs_per_unit` (3), `sar_encolhido` e crescimento relativo definidos (o crescimento fica indefinido sem janela anterior com snapshot ou com fronteira anterior 0). O crescimento é limitado aos percentis `growth_clip_percentiles` (p1 e p99, calculados nas unidades analisadas). **Principal:** modelo misto (REML) do crescimento limitado sobre `sar_encolhido`, com intercepto aleatório por repositório e por módulo aninhado; erro padrão, IC e p são de Wald (normal), e as variâncias vão nas colunas `variancia_*` (`n_repos` são os repositórios e `n_modulos` os pares repositório × módulo). **Secundárias** (só a linha de `sar_encolhido`): `janelas_60_dias`, `minimo_2_prs`, `minimo_5_prs`, `defasagem_1_janela` (o crescimento da janela `w` contra o SAR encolhido da janela `w − 1` do módulo) e `sem_tres_maiores_crescimentos`. **Robustez:** `ols_agrupado_repositorio` (erro padrão agrupado e clássico lado a lado) e o modelo misto `sem_python` e `sem_typescript`. Gráfico `rq4_sar_encolhido_crescimento.png`.

### Poder e confiabilidade: `poder.csv` e `confiabilidade_sar.csv`

Colunas de `poder.csv`: `rq`, `teste`, `status_modelo`, `n`, `n_repos`, `n_efetivo_kish`, `n_efetivo_conservador`, `rho_min_80_kish`, `rho_min_90_kish`, `rho_min_80_conservador`, `rho_min_90_conservador`, `rho_min_alvo`, `g10`, `efeito_observado`, `efeito_ic_baixo`, `efeito_ic_alto`, `confiabilidade`, `efeito_construto`, `construto_ic_baixo`, `construto_ic_alto`, `ic_exclui_030_observado`, `ic_exclui_030_construto`, `classe`. Colunas de `confiabilidade_sar.csv`: `escopo`, `n_unidades`, `n_repos`, `status`, `split_half_r`, `spearman_brown`, `corte`, `g8`, `classe`. Como ler cada uma está nas seções 5 e 6 acima. Sem nenhuma análise principal rodando, as duas tabelas não são gravadas.

### Limites das análises do protocolo

1. **Nada foi observado com dados reais.** Os cortes **[calibrar]** (`reliability_min`, `mde_target`, `min_prs_per_unit`, `growth_clip_percentiles`) são propostas do protocolo.
2. **A população principal inclui bots e agentes de IA** (veja a seção 1).
3. **Um PR que toca vários módulos entra em várias unidades módulo × janela** do RQ4 e da confiabilidade, então as unidades não são independentes entre si além do repositório.
4. **O SAR por ranks e o `sar_encolhido` são ajustados sobre a população inteira**, de todos os repositórios e linguagens juntos; o ajuste de cada um não é refeito dentro do bootstrap.
5. **A janela de 60 dias é uma aproximação:** as unidades de 60 dias são montadas de duas janelas de 30 (`2k − 1` e `2k`), o crescimento é `(b[2k] − b[2k−2]) / b[2k−2]` e o SAR é a média dos SAR encolhidos de 30 dias ponderada por `n_prs`; não há snapshot, extração nem encolhimento próprios de 60 dias.
6. **O efeito padronizado não é o ρ do protocolo** (seção 3), e o IC de `efeito_construto` não propaga a incerteza da confiabilidade.
7. **O bootstrap do RQ4 refaz o OLS, não o modelo misto.**
8. **Os gráficos** são histogramas (RQ1), linhas (RQ2) e dispersões com reta ajustada (RQ3 e RQ4). Não há gráfico de concentração nem de efeito com IC.

## Análises do piloto (exploratórias)

As seções abaixo descrevem as tabelas `piloto_*`, que mantêm o cálculo do piloto. Cada uma ganhou a coluna final `classe` = `exploratoria_piloto`.

### Piloto, RQ1: distribuição da atividade de revisão

#### `analise/piloto_rq1_descritivas.csv`

Uma linha por escopo e métrica. Colunas: `escopo`, `metrica`, `n`, `media`, `desvio`, `minimo`, `q1`, `mediana`, `q3`, `maximo`, `assimetria`.

- `metrica`: `dr`, `ti`, `ar`, `sar` e `n_revisores`.
- Quartis por interpolação linear. `desvio` é o desvio padrão amostral (precisa de `n` ≥ 2) e `assimetria` é a assimetria amostral (precisa de `n` ≥ 3 e desvio diferente de zero). Sem dados suficientes, a célula fica vazia.
- Como ler: média muito acima da mediana e `assimetria` positiva indicam cauda longa (poucos PRs com muita atividade).

#### `analise/piloto_rq1_concentracao.csv`

Colunas: `escopo`, `n_prs`, `prs_top20`, `fracao_sar_top20`. `prs_top20` é o número de PRs que formam os 20% de maior SAR (arredondado para cima) e `fracao_sar_top20` é a fração da soma do SAR que esses PRs concentram. Com 20% dos PRs, uma distribuição uniforme daria 0,2; quanto maior o valor, mais concentrada a atividade. Vazio se a soma do SAR é zero.

#### Gráficos

`graficos/piloto_rq1_hist_dr.png`, `piloto_rq1_hist_ti.png`, `piloto_rq1_hist_ar.png`, `piloto_rq1_hist_sar.png` e `piloto_rq1_hist_n_revisores.png`: histogramas (20 faixas) de cada métrica, com todos os PRs titulares.

### Piloto, RQ2: instabilidade por release e tendência

#### `analise/piloto_rq2_asi_por_release.csv`

Colunas: `repo_id`, `linguagem`, `release` (`R0` a `R5`), `asi`, `delta_i_release`. Uma linha por repositório e release.

#### `analise/piloto_rq2_tendencia_por_repo.csv`

Colunas: `repo_id`, `linguagem`, `n`, `tau`, `p`, `tendencia`.

Teste de tendência de Mann-Kendall sobre o ASI de `R0` a `R5` de cada repositório, a 5% de significância (`p` menor que 0,05). `n` é o número de releases com ASI. `tau` é o tau-b de Kendall do ASI contra a posição da release (positivo: instabilidade crescente). `tendencia` é `crescente`, `decrescente` ou `sem_tendencia`. Quando há menos de 4 pontos ou todos os valores são iguais, `tau` e `p` ficam vazios e a tendência é `sem_tendencia`.

#### `analise/piloto_rq2_resumo_linguagem.csv`

Colunas: `linguagem`, `repos`, `crescente`, `decrescente`, `sem_tendencia`, `tau_mediano`, `n_ignorados`. Contagem dos repositórios por tendência em cada linguagem, a mediana do `tau` e quantos repositórios ficaram sem `tau`.

#### Gráfico

`graficos/piloto_rq2_asi_linhas.png`: uma linha por repositório com o ASI de `R0` a `R5`. Releases sem ASI aparecem como lacunas.

### Piloto, RQ3: atividade de revisão e ΔI por PR

Usa só os PRs da amostra de ΔI com `status_calculo = ok`.

#### `analise/piloto_rq3_correlacao.csv`

Colunas: `par`, `rho`, `p`, `n`, `n_ignorados`. Duas linhas: `sar~delta_i` e `sar~delta_relativo`. É a correlação de Spearman (bicaudal) entre SAR e a variável de ΔI. `rho` vai de −1 a 1; `p` menor que 0,05 é o limiar adotado para chamar de significativo. `n_ignorados` conta PRs da amostra sem `delta_relativo`. Com menos de 3 pares ou uma série constante, `rho` e `p` ficam vazios.

#### `analise/piloto_rq3_regressao.csv`

Colunas: `termo`, `coeficiente`, `erro_padrao`, `p`, `r2`, `n`, `descartados`, `referencia_tipo_pr`, `n_ignorados`.

Regressão linear por mínimos quadrados (OLS) de `delta_relativo` sobre `sar`, `linhas_alteradas`, `modulos_prop` e `tipo_pr`. Uma linha por termo (`intercept`, `sar`, `linhas_alteradas`, `modulos_prop` e uma dummy por tipo, como `tipo_pr_fix`). `descartados` lista as variáveis constantes que saíram do modelo. `referencia_tipo_pr` é o tipo usado como referência das dummies. Se a regressão não for estimável (poucas observações, resposta constante, colinearidade perfeita), a tabela fica só com o cabeçalho.

#### Gráfico

`graficos/piloto_rq3_sar_delta_relativo.png`: dispersão de SAR por ΔI relativo, com a reta ajustada.

### Piloto, RQ4: atividade de revisão e ΔI por release

#### `analise/piloto_rq4_correlacao.csv`

Colunas: `escopo`, `rho`, `p`, `n`, `n_ignorados`. Spearman entre `sar_medio_periodo` e `delta_i_release`, no geral e por linguagem. Os pares são as releases com os dois valores e cuja release anterior existe nos dados (na prática `R1` a `R5`, 5 pares por repositório, a unidade da decisão D7). `n_ignorados` conta as demais releases (como `R0`).

#### `analise/piloto_rq4_regressao.csv`

Colunas: `termo`, `coeficiente`, `erro_padrao`, `p`, `r2`, `n`. OLS de `delta_i_release` sobre `sar_medio_periodo`, com todos os pares.

#### Gráfico

`graficos/piloto_rq4_sar_delta_release.png`: dispersão do SAR médio do período por ΔI da release, com a reta ajustada.

## Decisões estatísticas (análises do piloto)

- **Valores ausentes.** Nenhuma imputação. Cada análise usa só as observações com todos os valores necessários, e a contagem do que ficou de fora vai em `n_ignorados` (e `n` mostra quantos entraram). Estatísticas que não podem ser calculadas ficam como célula vazia, nunca como zero.
- **Limiar de significância.** p menor que 0,05. Só a tendência de Mann-Kendall aplica o limiar no código (coluna `tendencia`). Nas demais tabelas o limiar é uma convenção de leitura.
- **Categoria de referência das dummies.** É o primeiro `tipo_pr` em ordem alfabética entre os presentes nos dados da regressão (coluna `referencia_tipo_pr`). Com `chore`, `feat`, `fix`, `other` e `refactor` presentes, a referência é `chore`. Se o tipo é constante, `tipo_pr` é descartado e a referência fica vazia.
- **Mann-Kendall.** Sem empates, o p é o exato do tau de Kendall. Com empates, usa-se a aproximação normal de Mann-Kendall com correção de empates e de continuidade. O código calcula a tendência com 4 pontos ou mais, mas com 4 pontos o menor p possível já é maior que 0,05, então na prática só se detecta tendência com pelo menos 5 releases com ASI.

## Limitações das análises do piloto

1. **OLS com erros padrão clássicos.** A regressão supõe observações independentes. Na RQ3 os PRs vêm agrupados por repositório (3 por repositório) e na RQ4 os pares são 5 por repositório, então as observações de um mesmo repositório não são independentes. Os erros padrão e os valores de p são otimistas (pequenos demais). Não há erros padrão robustos nem agrupados. `linhas_alteradas` tem cauda longa e entra na regressão sem transformação, o que dá peso grande a poucos PRs.
2. **Mann-Kendall com poucos pontos.** Cada repositório tem no máximo 6 pontos. O limite efetivo é 5 pontos (veja acima), e com tão poucos pontos o teste tem pouco poder.
3. **Referência das dummies.** A categoria de referência é definida pela ordem alfabética dos tipos presentes, não por um critério do estudo. Os coeficientes de `tipo_pr` são diferenças em relação a essa categoria, e a referência pode mudar se um tipo deixar de aparecer nos dados.
4. **Precisão dos números.** Os CSVs de `analise/` guardam 6 dígitos significativos. Não use esses arquivos como entrada de novos cálculos que exijam mais precisão.
5. **Escopo.** Os extratores diferem entre linguagens, então as análises de acoplamento (RQ2 a RQ4) devem ser lidas também por linguagem (RQ2 e RQ4 trazem o resumo por linguagem; a regressão da RQ3 e a da RQ4 são gerais).

## Calendário e métricas do estudo (documento v1.3, seções 6.2 a 6.4)

O pacote `revarq.domain.study` guarda as definições do v1.3 como funções puras, ainda **sem ligação com as etapas do pipeline** (que seguem na grade antiga de 30 dias, ancorada no fim):

- **Calendário** (`calendar.py`): período 2023-07-01 a 2026-10-23, inclusive (corte *as-of* em `2026-10-24T00:00Z`), com 13 janelas de 90 dias em `[início, fim)` ancoradas no início e um resto de 41 dias que só serve de sensibilidade. Os 14 snapshots intermediários são `T0` a `T13`, e o final é o corte. O RQ3 usa 13 pares `(S_{k-1}, S_k)`; o RQ4, os `k` de 1 a 12 com `x_k` válido e `g_{k+1}` definido, não necessariamente consecutivos.
- **Reviews** (`reviews.py`): autor humano (nem bot, nem agente de IA, nem `ghost`) e review humano válido (de humano diferente do autor, `submittedAt <= mergedAt` e antes do corte; `APPROVED` e `CHANGES_REQUESTED` sempre contam, `COMMENTED` com corpo ou comentário inline, `DISMISSED` não; os pós-merge ficam à parte).
- **Repositório** (`repository_metrics.py`): `DR`, `TI` (mediana em horas), `AR` e `NR`, com `NA` quando o denominador é zero.
- **Estrutura** (`structure.py`): arestas `entre` módulos, fronteira `b` (soma igual ao dobro de `E_k`), `churn_entre` (diferença simétrica com renomeações mapeadas), crescimento relativo `g`, `ASI` e truncamento em p1/p99.

Fora destas funções, ainda faltam: o `SAR` residual e o encolhido, o `x_k` por janela, a ligação do calendário às etapas de snapshot e de PRs, e os modelos das RQs.
