# Respostas às questões de pesquisa: piloto TypeScript, coleta v2 (versão 2)

Este documento responde às RQ1 a RQ4 do GQM (`TI_GQM_atualizado(1).docx`) com os dados da coleta v2 em TypeScript
(29 repositórios) e **substitui, após revisão, `respostas_rqs.md`**, que trata do piloto anterior (46 repositórios,
3 linguagens, 20 PRs por repositório). As respostas do piloto anterior estão preservadas na seção
[Piloto anterior](#piloto-anterior-46-repositórios-preservado-do-v1).

Fontes dos números: `Artefatos/analise_rq3_rq4/resultados/` (verificações) e
`Artefatos/analise_rq3_rq4/resultados/pipeline_29_repos/` (saída original do `revarq-analyze`). Detalhes
metodológicos: `Artefatos/analise_rq3_rq4/DIAGNOSTICO.md`. Intervalos entre colchetes são IC de 95%.

**Estado.** Provisório até as decisões de grupo da seção [Decisões pendentes](#decisões-de-protocolo-pendentes).
As análises que respondem às hipóteses são só as marcadas como **confirmatórias** (as duas linhas `principal` de RQ3 e
RQ4, fixadas antes pelo protocolo). O restante é robustez ou exploratório.

## Síntese

| RQ | Hipótese | Resultado | Hipótese | Classe da evidência |
|---|---|---|---|---|
| RQ1 | H1: a maioria dos PRs tem baixa atividade de revisão, com uma minoria concentrando a alta | 51% dos PRs sem comentário em arquivo de produção; os 20% de PRs com mais comentários reúnem 81% deles | **Sustentada** (descritiva) | Exploratória |
| RQ2 | H2: o acoplamento cresce ao longo das versões, de forma não linear | Arestas entre módulos crescem em 26 de 29 repositórios (mediana +29%); o termo quadrático não melhora o ajuste (p = 0,31) | **Parcialmente sustentada** (cresce; não linear não sustentada) | Exploratória |
| RQ3 | H3: PRs com mais revisão introduzem menos variação de acoplamento | Associação **positiva e pequena**: β = +0,269 [0,059; 0,479], p = 0,014; padronizado 0,050 | **Não sustentada** (direção contrária) | Confirmatória |
| RQ4 | H4: períodos com mais revisão têm menor crescimento do acoplamento | Sem evidência de associação: β = +0,069 [−0,027; 0,165], p = 0,157; padronizado 0,040 | **Não sustentada** (sem evidência) | Confirmatória |

**Conclusão geral.** A atividade de revisão é muito desigual entre PRs (RQ1), e o acoplamento entre módulos cresce
de forma constante nesses repositórios (RQ2). Não há evidência de que mais atividade de revisão se associe a menos
variação ou menor crescimento de acoplamento: no nível do PR a associação é positiva e pequena, e no nível do módulo
não se distingue de zero (RQ3, RQ4). Isso não mostra que a revisão não tenha efeito, e a análise observacional não
identifica causa.

## Base de dados

| Item | Valor |
|---|---|
| Repositórios | 29 TypeScript (20 da máquina P3 e 9 exclusivos do P1; 4 repositórios foram coletados nas duas máquinas, 3 deles entram nos 29 e o `ohif` foi descartado, e cada um entra uma vez) |
| PRs coletados (censo) | 24.547, dos quais 20.013 caem nas 24 janelas fixas de 30 dias |
| PRs no estudo (RQ1) | 11.888, com ao menos um arquivo de produção |
| PRs com arestas medidas (RQ3) | 11.241 (SAR residual calculado) |
| Unidades módulo × janela (RQ4) | 1.891 (≥ 3 PRs; 348 módulos) |
| Janelas para RQ2 | 696 pares repositório × janela (29 × 24) |
| PRs com ΔI por PR calculado | 65 (22 repositórios), todos com ΔI = 0; 22 PRs falharam no cálculo (8 repositórios) |
| PRs truncados excluídos (regra D-A) | 9 PRs em 5 repositórios entre os 29 (10 PRs em 6 repositórios contando o nuxt, descartado) |
| Descartados na validação | nuxt, ohif, hono, gitpod, umi |

O SAR é a média dos ranks percentis de DR, TI, AR e NR sobre a população do estudo (o SAR por min-max do piloto
anterior permanece como `sar_minmax`). `sar_residual` é o SAR sem o efeito de tamanho, módulos tocados, tipo de PR e
repositório; `sar_encolhido` é a média do SAR da unidade módulo × janela encolhida por empirical Bayes.

## Correspondência GQM, métricas e protocolo

| RQ | Métrica no GQM | Operacionalização usada aqui | Mudança |
|---|---|---|---|
| RQ1 | Revisores, comentários, iterações, tempo, arquivos discutidos, DR, TI, AR | Mesmas métricas sobre o censo; SAR por ranks | SAR por ranks em vez de min-max |
| RQ2 | ASI por release e ΔI por release | Arestas entre módulos por janela fixa de 30 dias (24 janelas); a versão em ASI por release fica como exploratória | Unidade de tempo e métrica |
| RQ3 | ΔI por PR = ASI pós − ASI pré; variação relativa | **Churn de arestas do PR** (`log1p(churn_total)`) com SAR residual | **ΔI por PR não é estimável** (todos os 65 ΔI são 0) |
| RQ4 | SAR médio por período × ΔI da release; Spearman | Crescimento relativo da fronteira do módulo na janela de 30 dias × SAR encolhido | Unidade (módulo × janela) e métrica |

Os desvios da operacionalização em RQ2 a RQ4 decorrem do desenho da coleta v2 e foram fixados no protocolo antes da
análise. Eles mudam o significado do desfecho em relação ao GQM e devem aparecer no relatório.

---

## RQ1: Como se distribui a atividade de revisão entre os PRs do repositório?

**Hipótese H1:** a maioria dos PRs tem baixa atividade de revisão, com uma minoria concentrando alta atividade.

**Resposta: a H1 é sustentada** (análise descritiva, exploratória). A atividade é muito assimétrica e concentrada.

| Métrica (n = 11.888 PRs) | Mediana | Média | Máximo | Assimetria | % zeros |
|---|---|---|---|---|---|
| Nº de revisores humanos (NR) | 1 | 1,28 | 9 | 1,35 | 9% |
| DR (comentários por arquivo de produção) | 0 | 0,88 | 49 | 7,10 | 51% |
| TI (iterações por dia aberto) | 0 | 0,46 | 22 | 5,83 | 54% |
| AR (arquivos discutidos / de produção) | 0 | 0,15 | 1 | 1,97 | 70% |
| SAR (ranks, 0 a 1) | 0,446 | 0,500 | 0,982 | 0,47 | 0% |

- 49% dos PRs têm algum comentário humano; a mediana de DR, TI e AR é 0.
- Os 20% de PRs com mais atividade reúnem **81% dos comentários**, 84% da taxa de iteração e 90% da abrangência.
- **O SAR por ranks não serve para medir concentração**: tem piso (0,23) e, por construção, cada PR contribui com
  ao menos um rank. Por isso os 20% de maior SAR reúnem só 32% da soma, e esse número não deve ser lido como ausência de
  concentração. A concentração deve ser lida nos componentes.
- O nº de revisores tem mediana 1 e é o componente menos concentrado (20% reúnem 38%).
- O SAR varia pouco entre as sensibilidades (só revisados, sem bots, sem agentes de IA, sem criação ou remoção de
  módulo, sem PRs grandes): mediana entre 0,446 e 0,468.
- **Limitação:** a população principal inclui PRs de bots (0,6%) e PRs sem revisão humana (9%), e o escopo exclui PRs
  sem arquivo de produção (41% dos PRs nas janelas).

## RQ2: Como o acoplamento entre módulos evolui ao longo das versões do repositório?

**Hipótese H2:** o acoplamento tende a crescer ao longo das versões, de forma não linear.

**Resposta: a H2 é sustentada em parte.** O número de arestas entre módulos cresce quase em todos os repositórios,
mas não há evidência de não linearidade.

| Resultado (29 repositórios × 24 janelas) | Valor |
|---|---|
| Mediana de arestas entre módulos, primeira e última janela | 222 → 339 |
| Variação relativa por repositório (mediana; quartis) | +29% (+22%; +83%) |
| Repositórios com queda entre a primeira e a última janela | 1 de 29 (`lablup/backend.ai-webui`) |
| Mann-Kendall por repositório | 26 crescentes, 1 decrescente, 2 sem tendência (τ mediano 0,91) |
| Misto linear: inclinação | +7,16 arestas por janela (EP 0,41) |
| Linear × quadrático | LRT p = 0,31; AIC e BIC preferem o linear; termo quadrático p = 0,31 |

- O crescimento é do **número absoluto** de arestas entre módulos. Não foi normalizado pelo tamanho do código, e parte
  dele pode refletir o crescimento do repositório.
- Na métrica do GQM (ASI por release, 6 pontos por repositório), o resultado é diferente: 26 de 29 repositórios sem
  tendência, 1 crescente e 2 decrescentes (τ mediano 0,09; 14 ignorados). Com 6 pontos o teste tem pouco poder
  (análise exploratória do piloto, `piloto_rq2_*`).
- **Limitação:** a ordem de grandeza das arestas difere muito entre repositórios (variância entre repositórios na
  ordem de 10⁵), e o extrator é o mesmo para todos, mas o layout de módulos é congelado por repositório.

## RQ3: Qual é a relação entre a atividade de revisão de um PR e a variação de acoplamento que ele introduz?

**Hipótese H3:** PRs com maior atividade de revisão introduzem menor variação de acoplamento do que PRs com baixa
atividade.

**Resposta: a H3 não é sustentada.** Há uma associação estatisticamente distinguível de zero, **pequena e na direção
contrária à prevista**: mais atividade de revisão, mais alteração de arestas.

**Análise confirmatória (protocolo).** OLS de `log1p(churn_total)` sobre o SAR residual, com `log1p(linhas)`,
`log1p(arquivos)`, módulos tocados e tipo de PR; erro padrão agrupado por repositório; 11.241 PRs, 29 repositórios.

| Medida | Valor |
|---|---|
| Coeficiente do SAR residual (escala `log1p` do churn) | **+0,269** [0,059; 0,479] |
| Erro padrão agrupado (CR1); p com t de 28 g.l. | 0,103; **p = 0,014** |
| Bootstrap selvagem em cluster (19.999 reamostragens) | p = 0,021 |
| Bootstrap de repositórios (pipeline), IC do coeficiente | [0,077; 0,479] |
| **Efeito padronizado** (coeficiente × dp(x)/dp(y), com controles) | **0,050** [0,011; 0,089] |
| **Correlação parcial de Spearman** (ranks; controles e repositório retirados) | **0,076** [0,036; 0,111] (IC por bootstrap de 500 reamostras de repositórios) |
| Em palavras | +1 desvio-padrão do SAR residual (0,17) ↔ +4,8% em (1 + churn) |

**Robustez** (exploratória; mesma exposição, outras escolhas):

| Verificação | Coeficiente | p | n |
|---|---|---|---|
| Sai um repositório por vez (29 saídas) | 0,207 a 0,325 | < 0,05 em todas | — |
| Meta-análise das inclinações por repositório | 0,261 [0,132; 0,390] | 0,0003 | 29 repositórios; 26 positivos; I² = 0,67 |
| Misto com inclinação aleatória por repositório | 0,271 [0,121; 0,420] | 0,0004 | 11.241 |
| Sem criação ou remoção de módulo | 0,262 | 0,014 | 11.165 |
| Sem PRs grandes | 0,271 | 0,007 | 11.127 |
| Só PRs revisados | 0,270 | 0,005 | 10.188 |
| Sem bots | 0,256 | 0,023 | 11.179 |
| Sem 1% dos PRs com mais linhas | 0,245 | 0,020 | 11.128 |
| SAR por ranks, sem residualizar | 0,187 | 0,028 | 11.241 |
| SAR por min-max / winsorizado, sem residualizar | 0,101 / 0,074 | 0,48 / 0,43 | 11.241 |

**Exploratórias sobre o desfecho** (o desfecho tem 73% de zeros e cauda extrema):

| Verificação | Coeficiente | p |
|---|---|---|
| Duas partes: houve alteração de arestas (logística) | 0,930 | 0,0002 |
| Duas partes: magnitude entre os PRs com alteração | 0,128 | 0,42 |
| Poisson com churn bruto (razão 1,83) | 0,606 (em log) | 0,15 |
| log1p do churn entre módulos / dentro do módulo | 0,086 / 0,228 | 0,18 / 0,032 |
| delta da fronteira (com sinal) | 0,209 | 0,54 |
| Estrato de tamanho: pequeno / médio / grande | 0,049 / 0,171 / 0,873 | 0,081 / 0,098 / 0,006 |

**Leitura.**

- **Direção.** Como H3 prevê menos variação com mais revisão, o coeficiente positivo é **contrário** à hipótese. Não é
  um efeito "a favor" que falhou em magnitude.
- **Magnitude.** O efeito é pequeno nas duas escalas (padronizado 0,05; ρ parcial 0,08). Em termos práticos, o SAR
  residual explica uma parte mínima da variação do churn.
- **Comparação com o limiar de 0,30.** O protocolo define |ρ| ≥ 0,30 como relevância prática para a correlação entre
  SAR e ΔI. Aqui o desfecho é o churn de arestas e a medida é um coeficiente padronizado com controles (e, à parte, um
  ρ parcial de Spearman). **Essas escalas não são idênticas ao ρ do protocolo**; o 0,30 é usado como referência
  de magnitude, e o intervalo fica claramente abaixo dele nas duas escalas, mas isso não equivale a um teste do critério
  original.
- **Onde está a associação.** Ela aparece na ocorrência de alteração de arestas (logística), e não na quantidade entre
  PRs com alteração; com a contagem bruta o efeito não é significativo. O efeito é concentrado em arestas dentro do
  módulo e nos PRs grandes.
- **Interpretação.** PRs que alteram a estrutura tendem a atrair mais revisão (confundimento por indicação). A
  análise é observacional; a associação não indica que a revisão cause mais acoplamento, nem que não o reduza.
- **ΔI por PR (métrica do GQM).** Não pôde ser analisada: os 65 PRs com ΔI calculado têm ΔI = 0, e a correlação
  de Spearman não é definida. É a mesma degeneração do piloto anterior (97,8% de ΔI nulo).

## RQ4: Qual é a relação entre a atividade média de revisão por período e a taxa de crescimento do acoplamento no mesmo período?

**Hipótese H4:** períodos com maior atividade média de revisão apresentam menor taxa de crescimento do acoplamento.

**Resposta: a H4 não é sustentada.** Não há evidência estatística de associação entre o SAR do módulo na janela e o
crescimento da fronteira. As estimativas pontuais são zero ou positivas, e não na direção da hipótese.

**Análise confirmatória (protocolo).** Modelo misto (REML) do crescimento relativo da fronteira (limitado aos
percentis 1 e 99) sobre o SAR encolhido, com intercepto por repositório e por módulo aninhado; 1.891 unidades módulo ×
janela de 30 dias, 348 módulos, 29 repositórios.

| Medida | Valor |
|---|---|
| Coeficiente do SAR encolhido | **+0,069** [−0,027; 0,165] |
| p (Wald, normal) | **0,157** |
| Efeito padronizado | **0,040** [−0,015; 0,095] |
| Status do ajuste | `singular` (variâncias dos efeitos aleatórios na fronteira) |
| Variâncias: repositório / módulo / resíduo | 0,0013 / 0,0020 / 0,0101 |
| Menor efeito detectável (80% de poder, pelo erro padrão do OLS agrupado, padronizado) | ≈ 0,09 |

**Robustez e exploratórias.**

| Especificação | Coeficiente | p | n |
|---|---|---|---|
| OLS com erro padrão agrupado por repositório | 0,043 [−0,073; 0,159] | 0,45 (bootstrap selvagem 0,47) | 1.891 |
| + efeito fixo de módulo | 0,058 [−0,063; 0,179] | 0,34 (selvagem 0,29) | 1.891 |
| + efeito fixo de módulo e janela | 0,060 [−0,070; 0,191] | 0,35 | 1.891 |
| + controles (log da fronteira anterior, log de PRs, log de arquivos) | 0,021 [−0,084; 0,125] | 0,69 | 1.891 |
| SAR médio, sem encolher | 0,030 [−0,030; 0,090] | 0,31 | 1.891 |
| log(b / b anterior) | 0,053 [−0,077; 0,183] | 0,41 | 1.890 |
| SAR da janela anterior (OLS agrupado) | 0,010 [−0,131; 0,152] | 0,88 | 1.129 |
| Misto, janelas de 60 dias | 0,181 [−0,057; 0,419] | 0,14 | 1.577 |
| Misto, sem os 3 maiores crescimentos | 0,057 [−0,027; 0,140] | 0,18 | 1.888 |
| Misto, mínimo de 5 PRs | 0,002 [−0,097; 0,100] | 0,97 | 1.002 |
| **Misto, mínimo de 2 PRs** | **0,098 [0,003; 0,192]** | **0,043** (`singular`) | 2.871 |
| Mínimo de 2 PRs, OLS agrupado | 0,025 [−0,108; 0,157] | 0,71 | 2.871 |
| Sai um repositório por vez (OLS) | 0,016 a 0,085 | nenhum < 0,05 | — |
| Meta-análise das inclinações por repositório | 0,072 [0,008; 0,135] | 0,029 | 27 repositórios; 17 positivos |

**Leitura.**

- **Ausência de evidência, e não evidência de ausência.** O intervalo do efeito padronizado [−0,015; 0,095] exclui
  efeitos negativos acima de ≈ 0,02 em módulo e efeitos moderados (≥ 0,30), mas **não** exclui efeitos positivos
  pequenos (até ≈ 0,10) nem permite afirmar que o efeito seja exatamente zero.
- **Nenhuma estimativa vai na direção de H4.** Há duas exploratórias com p < 0,05 (meta-análise por repositório e
  o misto com mínimo de 2 PRs), ambas **positivas**; a segunda não se confirma com OLS nas mesmas unidades
  (p = 0,71). Entre cerca de 20 verificações sem correção de multiplicidade, elas não alteram a conclusão.
- **Comparação com o limiar de 0,30.** Valem as mesmas ressalvas da RQ3: é o coeficiente padronizado do modelo (e
  não o ρ entre SAR e ΔI por release), usado como referência de magnitude.
- **Confiabilidade da exposição no nível módulo × janela.** O SAR médio de uma unidade se reproduz pouco: split-half
  r = 0,07 (Spearman-Brown 0,13; 3.151 unidades), ICC(1) = 0,05, e a confiabilidade esperada da média de uma unidade
  com ≈ 7 PRs é de ≈ 0,28. Só 5% da variância do SAR dentro do repositório é atribuível ao módulo-janela. **Essa
  confiabilidade se refere ao SAR médio da unidade; não é a confiabilidade do SAR de um PR**, cuja consistência
  interna é α = 0,78 (RQ3 usa o SAR por PR). O encolhimento corrige o ruído de medida no valor esperado, mas não
  dá precisão à exposição. O gate G8 (r ≥ 0,5) não é atendido para esta exposição.
- **Poder.** Pelo erro padrão observado, o estudo distingue de zero efeitos padronizados a partir de ≈ 0,09 (80%).
  O `poder.csv` do pipeline (efeito mínimo 0,50 a 0,61) usa o número de repositórios como n efetivo e é pessimista
  para exposições que variam dentro do repositório.
- **Modelo `singular`.** As variâncias dos efeitos aleatórios são mal identificadas; o coeficiente da exposição fica
  entre 0,04 e 0,08 em todos os estimadores.
- **A correção `efeito_construto` do `poder.csv` (0,14 e 0,11) não deve ser usada**, porque divide pela
  confiabilidade da média de unidade e o SAR encolhido já é a correção de ruído.
- **ΔI por release (métrica do GQM).** Na análise do piloto sobre a coleta nova (95 pares, 79 ignorados): ρ de
  Spearman = 0,002 (p = 0,98) e coeficiente da regressão 0,015 (p = 0,72). É exploratória e não responde à hipótese do
  protocolo.

---

## Conclusão geral

1. **H1 é sustentada (exploratória):** a maior parte da atividade está em uma minoria de PRs (81% dos comentários nos
   20% de PRs mais comentados).
2. **H2 é sustentada em parte:** o acoplamento entre módulos (arestas) cresce em 26 de 29 repositórios; a hipótese de
   não linearidade não é sustentada.
3. **H3 não é sustentada:** a associação entre SAR residual e churn de arestas é pequena e positiva (contrária).
4. **H4 não é sustentada:** não há evidência de que o SAR do módulo na janela se associe ao crescimento da fronteira;
   as estimativas pontuais são zero ou positivas.
5. **Leitura conjunta.** Nos dados observados, a quantidade de revisão acompanha a mudança estrutural, e não a
   reduz. Qualquer efeito protetor da revisão, se existir, é pequeno demais para aparecer com esta medida
   (RQ4 não consegue distinguir efeitos pequenos) ou está confundido pela própria alteração estrutural (RQ3).
6. **A afirmação não é causal.** O estudo é observacional, em 29 repositórios.

## Limitações

- **Escopo:** PRs com arquivo de produção (59% dos PRs nas janelas) e unidades com ≥ 3 PRs; PRs de bots e sem revisão
  humana permanecem na população principal.
- **Desfecho da RQ3** é o churn de arestas, não o ΔI do GQM (que é degenerado: 65 de 65 iguais a 0); o desfecho tem
  73% de zeros e cauda pesada, e o resultado depende da escala (log1p contra contagem bruta).
- **Limiar de 0,30:** definido para outra relação (ρ entre SAR e ΔI); aplicado aqui a um coeficiente padronizado e a
  um ρ parcial com outro desfecho. Serve como referência de magnitude.
- **Validade da exposição na RQ4:** o SAR médio por módulo e mês tem baixa reprodutibilidade (ICC 0,05). As
  operacionalizações alternativas (nove, em `05_construtos_alternativos.csv`) têm todas sinal positivo e efeito
  padronizado ≤ 0,10, o que mostra que a conclusão não depende da forma de calcular, mas **não valida o SAR** como medida
  da qualidade da revisão.
- **Dependência:** PRs e unidades do mesmo repositório não são independentes; os erros padrão são agrupados
  por repositório e há apenas 29 repositórios.
- **Layout de módulos:** a associação entre arquivos e módulos usa um layout congelado por repositório e 13,5% dos PRs não
  tocam módulo (ficam fora do RQ4).
- **Duas coletas:** P1 e P3 foram coletados em datas diferentes (12 e 13/10) e com `min_window_prs` diferente (50 e
  104); 4 repositórios foram coletados nas duas máquinas (dados idênticos; entra uma cópia).
- **Exploratórias:** cerca de 60 estimativas sem correção de múltiplas comparações; um p < 0,05 isolado entre elas
  não tem valor confirmatório.

## Decisões de protocolo pendentes

Nenhuma foi tomada por este documento.

1. **Repositórios com `diff_local_gate` G2 reprovado** (`matrix-js-sdk`, `vuejs/core`, `react-native-gesture-handler`)
   e **`umi`** (12 PRs com blobs acima de 2 MB). Com 26 repositórios (sem os três do G2) o resultado não muda
   (RQ3: 0,303, p = 0,017, padronizado 0,054; RQ4: 0,059, p = 0,25).
2. **Regra D-A** (excluir PRs truncados): aplicada nesta análise (9 PRs nos 29 repositórios); falta a aprovação do grupo.
3. **Partição do percurso** entre as duas máquinas e `min_window_prs` (50 contra 104): confirmação do colega.
4. **Uso do limiar 0,30 com o churn de arestas** e do **critério G8**: reconhecer, no protocolo, que o G8 mede a
   exposição da RQ4 e não o SAR do PR, e que a correção de atenuação não é aplicável.
5. **Substituição de `respostas_rqs.md`** por esta versão, e atualização do README do repositório.

## Piloto anterior (46 repositórios, preservado do v1)

Preservado do `respostas_rqs.md`. Desenho distinto: 20 PRs por repositório sorteados, ΔI por PR, SAR por min-max, três
linguagens. **Os números não são comparáveis com a coleta v2.**

| RQ | Hipótese | Resultado do piloto anterior | Avaliação |
|---|---|---|---|
| RQ1 | H1 | 20% de maior SAR reúnem 69,5% da soma (920 PRs); mediana de revisores 1; mediana de TI e de AR 0 | Sustentada |
| RQ2 | H2 | ASI médio de 0,643 (R0) para 0,657 (R5); 4 de 46 repositórios com tendência (todas crescentes); não linearidade não testada | Parcial |
| RQ3 | H3 | ρ(SAR, ΔI) = 0,145 (p = 0,094; n = 135); 97,8% de ΔI nulo; sinal contrário à hipótese | Não sustentada |
| RQ4 | H4 | ρ(SAR médio, ΔI da release) = 0,031 (p = 0,647; n = 225); coeficiente −0,0043 (p = 0,77) | Não sustentada |

## Reprodutibilidade

Pasta `Artefatos/analise_rq3_rq4/`: `run_all.sh`, scripts `01` a `07`, `pipeline/rodar_variantes.sh`,
`resultados/tabela_coeficientes.csv` e os documentos `DIAGNOSTICO.md`, `TEXTO_RESULTADOS_RQ3_RQ4.md`,
`TABELA_COMPARATIVA.md` e `REGISTRO_VERIFICACOES.md`. Os valores deste documento foram conferidos contra os CSVs
(ver o registro de validação do v2 na mensagem de entrega).

## Histórico de versões

| Versão | Mudança |
|---|---|
| v1 (`respostas_rqs.md`) | Respostas às RQ1 a RQ4 com o piloto anterior (46 repositórios) |
| v2 (este) | Respostas com a coleta v2 em TypeScript (29 repositórios); RQ3 e RQ4 recalculadas e verificadas; piloto anterior preservado |
