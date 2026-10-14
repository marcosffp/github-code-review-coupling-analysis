# Diagnóstico metodológico e estatístico das RQ3 e RQ4 (TypeScript, 29 repositórios)

Data: 2026-10-14. Conjunto principal: 29 repositórios TypeScript (20 do P3 e 9 exclusivos do P1), 11.241 PRs na RQ3 e
1.891 unidades módulo × janela na RQ4. **Nenhum dado foi coletado nem alterado.** Tudo parte do SQLite consolidado já
existente e dos CSVs do `revarq-analyze`, que ficam preservados em `resultados/pipeline_29_repos/`.

Como repetir: `run_all.sh` (variáveis no cabeçalho). Os números citados estão em `resultados/*.csv`.

## 0. Resumo

| | RQ3 (PR) | RQ4 (módulo × janela) |
|---|---|---|
| Cálculo do pipeline | **Correto.** SAR, resíduo e modelos reproduzidos | **Correto.** Reproduzido (mesma estimativa, status `singular` confirmado como instabilidade das variâncias) |
| Direção em relação à hipótese | **Contrária a H3** (mais revisão, mais churn de arestas) | Estimativas ≈ 0 ou positivas; **não** na direção de H4 |
| Efeito (escala padronizada) | 0,050 [0,011; 0,089]; ρ parcial de Spearman 0,076 [0,036; 0,111] | 0,044 [−0,012; 0,100] |
| p (inferência prevista) | 0,014 (CR1, t com 28 g.l.); 0,021 (bootstrap selvagem) | 0,125–0,157 (misto); 0,45 (OLS agrupado) |
| Relevância prática (\|ρ\| ≥ 0,30 do protocolo) | Excluída pelo IC | Excluída pelo IC |
| Classificação | **Respondida com ressalvas** | **Respondida com ressalvas** |
| Hipótese | **Não sustentada** (efeito pequeno, direção oposta) | **Não sustentada** (sem evidência de associação) |

O que mudou em relação ao que se dizia antes:

1. A associação da RQ3 é positiva. Como H3 prevê **menos** variação de acoplamento com **mais** revisão, o resultado é
   contrário à hipótese, não "um efeito significativo e pequeno" a favor dela. As conversas anteriores omitiram esse ponto.
2. A confiabilidade 0,13 (G8) **não** é a confiabilidade do SAR de um PR. Ela mede quanto o SAR médio de um módulo numa
   janela se reproduz entre metades dos PRs dele. Para o SAR por PR, a consistência interna é α = 0,78.
3. A correção "efeito do construto = efeito / √confiabilidade" não é justificável nem na RQ3 (unidade errada) nem na RQ4
   (o SAR encolhido já é a correção de ruído). Deve ser retirada da interpretação.
4. O "poder" do pipeline (rho mínimo detectável 0,50–0,61) usa o número de repositórios como n efetivo. Para exposições
   que variam dentro do repositório isso é excessivamente conservador. Pelo erro padrão observado, o efeito mínimo
   detectável (80%) é 0,053 na RQ3 e 0,091 na RQ4, ambos bem abaixo de 0,30.

## 1. O SAR: cálculo, construção e validade

**Definição implementada** (`domain/metrics/rank_review_activity_scorer.py`): média simples dos ranks percentis
(empate pela média dos ranks) de DR, TI, AR e NR sobre toda a população do estudo. A residualização
(`application/residual_sar.py`) é o resíduo do OLS do SAR sobre `log1p(linhas)`, `log1p(arquivos)`, módulos tocados,
tipo de PR e repositório (efeito fixo).

| Verificação (`01_auditoria_sar.py`) | Resultado | Leitura |
|---|---|---|
| SAR armazenado × recomputado dos 4 ranks | diferença máxima 1,1·10⁻⁵ | Fórmula, sinais e empates corretos |
| Resíduo armazenado × resíduo recomputado | diferença máxima 1,0·10⁻⁶ | Residualização correta |
| DR = comentários / arquivos de produção | 0 divergências em 11.888 PRs | Denominador consistente |
| Componentes com muitos zeros | DR 51%, TI 54%, AR 70%, NR 9% | O SAR distingue sobretudo "teve discussão" de "não teve" |
| Correlação entre componentes (Spearman) | 0,37 a 0,68 (dentro do repositório: 0,34 a 0,68) | Compartilham um fator, sem redundância total |
| Consistência interna (α de Cronbach, ranks) | **0,78** | PR a PR, o composto é razoavelmente consistente |
| Primeiro componente principal | 61% da variância; cargas 0,54 / 0,49 / 0,54 / 0,41 | Predominantemente unidimensional |
| SAR × min-max / winsorizado / residual (Spearman) | 0,965 / 0,970 / 0,861 | As variantes são quase a mesma ordenação |
| Variância do SAR explicada por repositório / tamanho+tipo / tudo | 14% / 11% / 23% | A residualização remove 23% (cultura do repositório e tamanho) |
| ICC do SAR por repositório | 0,145 | Há diferença de cultura entre repositórios |

**Conclusões.**

- **Não há erro de fórmula, de sinal ou de tratamento de ausentes.** As variantes "original, residual, encolhido, ranks,
  min-max e winsorizado" são construções diferentes do mesmo composto, e não resultados inconsistentes. Diferenças de p
  entre elas (rq3_robustez: ranks sem residualizar p = 0,028; min-max e winsorizado p ≈ 0,43–0,48) vêm de a assimetria do
  min-max/winsor reduzir o peso dos PRs de alta revisão, e não de erro.
- **A mistura de escalas é resolvida pelos ranks.** O problema do min-max (caudas pesadas esmagando o composto) já foi
  corrigido pelo desenho por ranks. O que resta é o excesso de empates em zero (principalmente AR e DR).
- **A residualização é defensável** para H3 ("PRs mais revisados contra PRs menos revisados"): tira da exposição a
  parte do SAR que é tamanho e cultura do repositório. Ela não remove o fenômeno, porque o resíduo mantém Spearman 0,86
  com o SAR e 0,53 a 0,75 com cada componente. Não é equivalente a ignorar o tamanho: o desfecho (churn de arestas) é
  também função do tamanho, e o modelo o controla.
- **O composto não é monotônico em relação ao desfecho componente a componente.** No modelo conjunto (ranks
  residualizados), DR tem coeficiente −0,36 (p < 0,001) e AR +0,44 (p < 0,001), TI +0,11 e NR +0,15 (n.s.). DR e AR
  são colineares (ρ = 0,68), então os sinais individuais não são interpretáveis, mas mostram que o composto agrega
  componentes cujas contribuições parciais não são homogêneas. Isso é uma limitação de validade do índice, não de cálculo.

## 2. Confiabilidade (G8): o que o split-half mede

**Implementação** (`adapters/analysis/power_analysis.py`). Para cada unidade módulo × janela com ≥ 2 PRs, os PRs são
repartidos ao acaso em duas metades; as duas médias perdem a média do repositório; a correlação entre elas é calculada
sobre as unidades (100 repetições). Reproduzido: r = 0,0715 e Spearman-Brown = 0,1335 (3.151 unidades, 29 repositórios).

| Verificação (`02_confiabilidade.py`) | Resultado |
|---|---|
| Tamanho da unidade: mediana / média / máximo | 2 / 3,4 / 52 PRs (35% têm exatamente 2) |
| Variância entre unidades (τ²) / dentro da unidade (σ²) | 0,0017 / 0,0314 |
| ICC(1) por unidade (centrado por repositório) | **0,053** |
| Confiabilidade da média de k PRs: k = 3 / 7 / 10 | 0,14 / 0,28 / 0,36 |
| ICC(1) por unidade sem centrar | 0,195 |
| Fator de encolhimento B mediano no RQ4 | 0,53 |

**O que isso significa.**

1. O split-half mede quanto **o contexto módulo-janela** determina o SAR de um PR. Só 5% da variância do SAR
   (dentro do repositório) é "do módulo-janela"; o resto é variação PR a PR. Isso é uma propriedade do **objeto
   de medida** (um módulo num mês), e não de falha de calibragem do índice.
2. É relevante para a **RQ4**, cuja exposição é a média do SAR da unidade (≈ 7 PRs, confiabilidade esperada ≈ 0,28).
3. **Não se aplica à RQ3.** O SAR do PR é uma observação por PR. Dividir os PRs de uma unidade em metades não avalia
   essa medida. Para o PR, a evidência adequada é a consistência interna (α = 0,78) e a estrutura fatorial (seção 1).
4. **Aplicação do G8.** O código compara `split_half_r` **sem** a correção de Spearman-Brown com 0,5; é a leitura mais
   rigorosa. Com a correção também reprova (0,13). O `docs/analise.md` diz que o G8 "só informa": ele não obriga
   exclusão. A consequência metodológica exigida é só declarar o limite da RQ4.
5. **A correção de atenuação é inadequada.** `efeito_construto = efeito / √confiabilidade` usa a confiabilidade da
   média de unidade, aplicada à RQ3 (PR) onde não vale, e à RQ4 onde o SAR **já** foi encolhido (empirical Bayes,
   regression calibration), o que corrige o ruído de medida da exposição. Aplicar a correção duas vezes não tem
   justificativa, e o IC resultante não propaga a incerteza da confiabilidade (como o próprio `analise.md` admite).
   **Os valores de `efeito_construto` (0,14 e 0,11) não devem ser usados como evidência.**

## 3. RQ3: SAR residual e churn de arestas

Modelo previsto: OLS de `log1p(churn_total)` sobre `sar_residual`, `log1p(linhas)`, `log1p(arquivos)`, módulos tocados e
tipo de PR, erro padrão agrupado por repositório (CR1, t com G−1 = 28 g.l.). **Reproduzido**: β = 0,2692 (EP 0,1025),
IC95% [0,059; 0,479], p = 0,0139, n = 11.241, 29 repositórios.

| Verificação (`03_rq3.py`) | β (ou razão) | IC95% / p | Leitura |
|---|---|---|---|
| Principal (CR1) | 0,269 | [0,059; 0,479] / 0,014 | Positivo, contrário a H3 |
| EP clássico (não usar) | 0,269 | [0,186; 0,352] / 2·10⁻¹⁰ | Ignora a dependência, falsa precisão |
| Bootstrap selvagem em cluster (19.999) | — | p = 0,021 | Confirma com 29 clusters |
| Sai um repositório por vez | 0,207 a 0,325 | p < 0,05 nas 29 saídas | Nenhum repositório conduz o resultado |
| Meta-análise de inclinações por repositório | 0,261 | [0,132; 0,390] / 0,0003 | 26 de 29 inclinações positivas; τ = 0,24, I² = 0,67 |
| Misto, inclinação aleatória por repositório | 0,271 | [0,121; 0,420] / 0,0004 | Mesmo valor com heterogeneidade modelada |
| Efeito fixo de repositório no desfecho | 0,268 | [0,058; 0,478] / 0,014 | Idêntico (o expositor já é intrarrepositório) |
| Sem o 1% de PRs com mais linhas | 0,245 | [0,042; 0,449] / 0,020 | Não é efeito de valores extremos |
| Resposta limitada ao percentil 99 | 0,279 | [0,072; 0,486] / 0,010 | Idem |
| Só PRs com ≥ 1 módulo tocado | 0,280 | [0,061; 0,499] / 0,014 | Idem |
| **Poisson (churn bruto, EP agrupado)** | RR = 1,83 | [−0,23; 1,44 em log] / 0,147 | **Não significativo** |
| log1p(churn por arquivo de produção) | 0,103 | [0,030; 0,177] / 0,007 | Positivo |
| delta_fronteira (com sinal) | 0,209 | [−0,49; 0,91] / 0,54 | Sem direção em ΔI |
| log1p(churn entre módulos) / dentro do módulo | 0,086 / 0,228 | p = 0,18 / 0,032 | Efeito vem de arestas dentro do módulo |
| Duas partes (pipeline): >0 / magnitude | 0,930 / 0,128 | p = 0,0002 / 0,42 | Associação com "mexeu em alguma aresta", não com a quantidade |

**Leitura.**

- **A associação existe e é robusta ao erro padrão, à influência de repositórios e a valores extremos.** O sinal é
  positivo em 26 de 29 repositórios.
- **É pequena.** Um desvio-padrão do SAR residual (0,174) corresponde a +4,8% em (1 + churn). O efeito padronizado
  é 0,050 [0,011; 0,089]; o ρ parcial de Spearman, a escala mais próxima do limiar do protocolo, é 0,076
  [0,036; 0,111]. O IC exclui 0,30 nas duas.
- **O desfecho tem 73% de zeros e cauda extrema** (assimetria 21,5 no bruto). Em log1p há efeito; em contagem bruta
  (Poisson) não, e na parte positiva da duas-partes também não. A associação está em *haver* alteração de
  arestas, e não na *quantidade*.
- **A heterogeneidade entre repositórios é alta** (I² = 0,67), mas quase toda no mesmo sinal.
- **Interpretação.** PR com alteração estrutural real atrai mais revisão (confundimento por indicação). Por isso a
  associação positiva não é evidência de que revisão causa mais acoplamento, tampouco de que não o reduz. A análise
  não identifica causa, e H3 (efeito de redução) **não é sustentada**.

## 4. RQ4: SAR encolhido e crescimento da fronteira

Unidades: módulo × janela de 30 dias, com ≥ 3 PRs, SAR encolhido e crescimento definidos; crescimento limitado aos
percentis 1 e 99. **1.891 unidades, 29 repositórios, 348 módulos.**

| Estrutura (`04_rq4_estrutura.csv`) | Valor |
|---|---|
| Unidades por repositório (mín / mediana / máx) | 7 / 46 / 224; o maior repositório tem 12% |
| Janelas por módulo (mediana / máx) | 3 / 23; 31% dos módulos têm uma única unidade |
| Variância do crescimento: repositório / módulo / resíduo | 0,0012 / 0,0020 / 0,0101 (ICC 0,09 / 0,15) |
| Crescimento = 0 | 40% das unidades |
| Correlação do crescimento com a janela / com b anterior | −0,07 / +0,09 |

**As 1.891 linhas não são independentes**: um quarto da variância do crescimento é de repositório e módulo, e o
mesmo PR pode aparecer em vários módulos. O modelo previsto trata isso (intercepto por repositório e por módulo).

| Verificação (`04_rq4.py`) | β | IC95% / p | Leitura |
|---|---|---|---|
| Misto REML (pipeline) | 0,069 | [−0,027; 0,165] / 0,157 | Reproduzido; status `singular` |
| Misto refeito no statsmodels | 0,076 | [−0,021; 0,174] / 0,125 | Variâncias mal identificadas, efeito fixo estável |
| OLS agrupado por repositório | 0,043 | [−0,073; 0,159] / 0,45 | Bootstrap selvagem p = 0,47 |
| + efeito fixo de módulo (janelas do mesmo módulo) | 0,058 | [−0,063; 0,179] / 0,34 | Bootstrap selvagem p = 0,29 |
| + efeito fixo de módulo e janela | 0,060 | [−0,070; 0,191] / 0,35 | |
| + controles (log b anterior, log PRs, log arquivos) | 0,021 | [−0,084; 0,125] / 0,69 | |
| SAR médio sem encolher | 0,030 | [−0,030; 0,090] / 0,31 | Atenuado, como esperado |
| log(b / b anterior) | 0,053 | [−0,077; 0,183] / 0,41 | |
| Mínimo de 2 / 5 PRs (OLS agrupado) | 0,025 / −0,016 | p = 0,71 / 0,82 | No misto do pipeline: 0,098 (p = 0,043; singular) / 0,002 (p = 0,97) |
| Defasagem de 1 janela | 0,010 | [−0,131; 0,152] / 0,88 | |
| Sai um repositório (OLS) | 0,016 a 0,085 | nenhum p < 0,05 | Estável |
| Meta-análise por repositório (27) | 0,072 | [0,008; 0,135] / 0,029 | 17 de 27 positivas; exploratório |

**Leitura.**

- **O cálculo está certo.** O aviso `singular` é variância dos efeitos aleatórios mal identificada (a verossimilhança é
  plana entre repositório e módulo); o coeficiente da exposição fica entre 0,04 e 0,08 em todos os estimadores.
- **Não há evidência de associação**, e a direção (positiva ou nula) não é a de H4. O IC padronizado do principal,
  [−0,012; 0,100], exclui |0,30| e exclui qualquer efeito negativo de magnitude apreciável.
- **O poder, pelo erro padrão observado, é suficiente para efeitos ≥ 0,09** (80%); abaixo disso não se distingue de
  zero. O n efetivo do pipeline (Kish ≈ 19; conservador = 29 repositórios) é só uma aproximação por repositório.
- **A exposição é pouco confiável** (seção 2): o SAR médio de um módulo em 30 dias, com ~7 PRs, mede sobretudo variação
  PR a PR. O encolhimento torna o estimador consistente à custa de precisão; ele não torna a medida melhor. Por isso o
  resultado vale como "não há associação detectável com esta operacionalização", e não como "revisão não afeta o
  crescimento do acoplamento".
- Três estimativas exploratórias ficam em p ≤ 0,05, todas positivas (contrárias a H4): a meta-análise por repositório
  (p = 0,029), o misto do pipeline com mínimo de 2 PRs por unidade (0,098; p = 0,043; `singular`, e 0,025 com p = 0,71 em
  OLS agrupado) e, no limite, o SAR centrado por repositório (p = 0,052). Entre ~20 verificações sem correção de
  multiplicidade, não alteram a decisão.

## 5. Alternativas avaliadas (A a E)

**A. Erros de implementação.** Nenhum encontrado em SAR, residualização, RQ3 ou RQ4. Há um problema de **interpretação**
em `poder.csv` (seção 2, item 5) e de escala no limiar (seção 6).

**B. Operacionalização alternativa** (`05_construtos_alternativos.py`; exploratória, nenhuma escolhida pelo p):

| Exposição (PR, resíduo intrarrepositório) | β padronizado [IC95%] | p | Zeros / ICC repositório |
|---|---|---|---|
| **SAR (principal)** | 0,050 [0,011; 0,089] | 0,014 | 0% / 0,147 |
| DR (rank) | 0,001 [−0,029; 0,030] | 0,96 | 0% / 0,12 |
| TI (rank) | 0,043 [0,019; 0,066] | 0,0008 | 0% / 0,09 |
| AR (rank) | 0,066 [0,031; 0,101] | 0,0006 | 0% / 0,07 |
| NR (rank) | 0,045 [−0,009; 0,098] | 0,098 | 0% / 0,30 |
| Houve discussão em arquivo de produção (AR>0 ou DR>0) | 0,037 [0,003; 0,070] | 0,033 | 50% / 0,11 |
| log1p(comentários humanos) | 0,100 [0,061; 0,138] | 1·10⁻⁵ | 50% / 0,11 |
| ≥ 2 revisores humanos | 0,040 [0,001; 0,080] | 0,047 | 72% / 0,24 |
| Houve changes_requested | 0,014 [−0,027; 0,055] | 0,49 | 90% / 0,07 |

Nenhuma alternativa é melhor por validade teórica que o SAR para o construto "atividade de revisão" do GQM (que
pede uma combinação de revisores, comentários, iterações e abrangência). O SAR tem α = 0,78 e estrutura essencialmente
unidimensional. **Todas as medidas têm o mesmo sinal positivo e tamanho padronizado ≤ 0,10**, então a conclusão não
depende da operacionalização. A melhor associação (volume de comentários) é a que mais se confunde com o tamanho do PR.

**C. Especificação estatística.** O modelo previsto é adequado para a RQ3 (OLS com EP agrupado, confirmado por bootstrap
selvagem, misto com inclinação aleatória e efeito fixo). Para a RQ4, o misto é adequado e é confirmado por OLS
com efeitos fixos de módulo e janela. Nenhuma troca de modelo muda a conclusão.

**D. Confirmatório e exploratório.** Confirmatório: apenas as linhas `principal` de `rq3_principal.csv` e
`rq4_principal.csv` (modelo, conjunto e limiares do protocolo). Tudo o mais, inclusive as seções 3 a 5 deste
documento, é exploratório e identificado como tal na coluna `classe` de `tabela_coeficientes.csv`.

**E. Resposta parcial.** Ambas as RQs podem ser respondidas no escopo em que foram medidas: PRs com ≥ 1 arquivo
de produção (11.888 dos 20.013 PRs que caem nas 24 janelas fixas; 11.241 com arestas medidas) e módulos-janelas com ≥ 3 PRs. Fora disso (PRs só de
documentação ou teste, módulos pouco ativos) não há nada a afirmar.

## 6. Auditoria dos números e das escalas reportados

| Item | Estado | Observação |
|---|---|---|
| Coeficientes e EP da RQ3 | Conferido | Reproduzidos até 4 dígitos |
| Coeficientes da RQ4 | Conferido | O misto reproduzido difere em 0,007 (instabilidade das variâncias) |
| IC e p | Conferido | t com G−1 g.l. (RQ3); Wald normal (RQ4) |
| Bootstrap por repositório | Coerente | IC RQ3 [0,077; 0,479] contra [0,059; 0,479] agrupado; p do selvagem 0,021 |
| Efeito padronizado × limiar \|ρ\| ≥ 0,30 | **Ressalva de escala** | O limiar vem do protocolo para ρ(SAR, ΔI). O pipeline reporta coeficiente padronizado do modelo com controles, de resposta distinta (churn). O ρ parcial de Spearman (0,076) foi adicionado; a exclusão de 0,30 vale nas duas escalas, mas não são o mesmo estimando |
| Correção por confiabilidade | **Não usar** | Seção 2, item 5 |
| Poder (Kish e conservador) | **Pessimista demais** | n efetivo = 19 (Kish) ou 29 (repositórios) para exposição intrarrepositório; EP observado dá MDE 0,053 (RQ3) e 0,091 (RQ4) |
| Variantes de 20, 26 e 29 repositórios | Identificadas | Tabela abaixo; recalculadas do zero |
| Gate G2 (3 repositórios) | Sem efeito na conclusão | 26 contra 29 repositórios: β padronizado 0,054 contra 0,050 |
| Gate G8 | Re-escopado | Informativo; vale para a exposição da RQ4 |
| Secundárias e robustez do pipeline | Exploratórias | Sem correção de multiplicidade, como declarado |
| PRs sem módulo (13,5%) e sem arquivo de produção (41% dos PRs nas janelas) | Escopo | Não entram no RQ4/RQ3; declarar |
| `n_arquivos_producao` de `pr_dados` e de `pr_arestas` | Diferem em 15,6% dos PRs | O SAR usa `pr_dados`; a medição de arestas usa outra classificação. Sem efeito no SAR, afeta "churn por arquivo" |

**Comparação por conjunto de repositórios** (`06_variantes_conjuntos.csv`; cada conjunto recalculado do zero, SAR e
encolhimento incluídos):

| Conjunto | RQ3 n | β (p) | β padronizado [IC] | RQ4 n | β (p) | β padronizado [IC] |
|---|---|---|---|---|---|---|
| 20 repos (só P3) | 8.196 | 0,194 (0,119) | 0,036 [−0,010; 0,082] | 1.371 | 0,057 (0,302) | 0,032 [−0,029; 0,094] |
| 26 repos (sem os 3 do G2) | 9.896 | 0,303 (0,017) | 0,054 [0,010; 0,098] | 1.678 | 0,059 (0,245) | 0,035 [−0,024; 0,095] |
| **29 repos (principal)** | 11.241 | 0,269 (0,014) | 0,050 [0,011; 0,089] | 1.891 | 0,069 (0,157) | 0,040 [−0,015; 0,095] |

A estimativa é estável (0,036 a 0,054); a única diferença é a precisão: com 20 repositórios o IC da RQ3 inclui 0.

## 7. Decisões

**SAR.** Manter como exposição principal, sem substituir. Justificativa: recomputação exata, α = 0,78, estrutura
unidimensional, alternativas com a mesma direção e tamanho. Registrar como limitação a quantidade de empates em zero
e a heterogeneidade parcial entre componentes (DR e AR). Não usar a correção por confiabilidade.

**G8.** Manter como indicador **informativo da exposição da RQ4** (confiabilidade do SAR médio por módulo-janela),
reportando r = 0,07, ICC(1) = 0,05 e a confiabilidade esperada da média de unidade (≈ 0,28 com ~7 PRs). Não o usar
como critério sobre a RQ3 nem para descartar a análise. Ajustar o texto do relatório: "o SAR do PR é consistente
(α = 0,78); o SAR médio de um módulo em 30 dias é pouco reprodutível (ICC = 0,05)".

**Mudanças de protocolo identificadas** (nada foi alterado retroativamente; só registro):
(i) o limiar 0,30 passou de ρ(SAR, ΔI) para coeficiente padronizado com churn de arestas; (ii) G8 foi desenhado para
a RQ4, não para o PR; (iii) a correção de atenuação foi proposta sem cobrir o encolhimento. As três ficam como
**ressalvas do relatório**, e não como novos testes principais.

## 8. Pendências que impedem o fechamento

1. **Decisão do grupo** sobre `matrix-js-sdk`, `vuejs/core` e `react-native-gesture-handler` (G2) e sobre `umi`. A análise
   mostra que a decisão não altera a conclusão (seção 6), mas ela precisa constar.
2. **Confirmação do colega** sobre a partição do percurso (4 repositórios coletados nas duas máquinas) e sobre o
   `min_window_prs` (50 contra 104).
3. **Texto do relatório.** Substituir "poder insuficiente" e "efeito do construto" pelo conteúdo da seção 6. O texto
   pronto está em `TEXTO_RESULTADOS_RQ3_RQ4.md`.

Itens que **não** bloqueiam: revogar tokens, `.gitignore` dos dados do colega e a limpeza dos arquivos de trabalho.
