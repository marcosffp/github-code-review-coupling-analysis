# Revisão de código e acoplamento entre módulos: relatório da coleta oficial (1.000 repositórios)

Trabalho Interdisciplinar de Pesquisa em Engenharia de Software · PUC Minas · 2026-2

**Base dos resultados.** Consolidação de 03/11/2026 dos sete bancos da coleta (P1 a P7), pipeline `revarq` no commit `a079d59`, corte de observação em 2026-10-24 00:00 UTC. Os números vêm de `revarq_consolidacao_f/analise/*.csv`; os modelos principais da RQ3 e da RQ4 foram **reproduzidos de forma independente** (n e coeficientes idênticos) em `Artefatos/normalidade_coleta.py`.

> **Este relatório substitui os resultados do PDF "TIS – Entrega 3 V2.0" (29 repositórios TypeScript).** Aquele PDF era preliminar, com outro desenho (janelas de 30 dias, outras medidas). Na coleta oficial, **RQ3 e RQ4 mudam de conclusão** (ver seção 8).

---

## 1. Resumo em uma página

| RQ | Pergunta | Hipótese de pesquisa | Teste | Resultado | Conclusão |
|---|---|---|---|---|---|
| **RQ1** | Como a atividade de revisão de código está relacionada às características dos repositórios e de suas comunidades? | **H0:** não existe associação. **H1:** existe associação (sem direção definida) | Spearman, `q_BH` | 77% dos PRs são revisados (22,8% sem revisão válida); associações de magnitude variada (maior: NR × autores, ρ = 0,66) | Sem rótulo de decisão (protocolo): H0 rejeitada em vários pares |
| **RQ2** | Como evolui, ao longo do tempo, o número de dependências entre módulos? | O número de dependências entre módulos tende a crescer | Mann-Kendall por repositório | Crescente em 876 de 979 repositórios (89%) | Sem rótulo de decisão (protocolo). Resultado consistente com o esperado |
| **RQ3** | Dentro do repositório, módulos com mais revisão do que o habitual têm menor probabilidade de alterar suas dependências? | Mais revisão está associada a menor probabilidade de alteração | Regressão logística | Razão de chances por DP = 1,02 [0,99; 1,05], p = 0,199 | **Nulo informativo** |
| **RQ4** | Dentro do repositório, janelas com mais revisão do que o habitual precedem menor crescimento das dependências na janela seguinte? | Mais revisão está associada a menor crescimento posterior | Modelo misto | β padronizado = −0,011 [−0,031; 0,010], p = 0,308 | **Nulo informativo** |

**Em uma frase.** Com 1.000 repositórios, o número de dependências entre módulos cresce em quase todos e a maioria dos PRs é revisada, mas não se detecta associação entre a atividade de revisão e a mudança ou o crescimento das dependências: nenhum efeito acima do limiar de relevância adotado. Isso é diferente de "não deu significativo por falta de dados": o estudo tem poder para efeitos pequenos.

---

## 2. Dados e seleção

| Item | Valor |
|---|---|
| Candidatos (TypeScript e Python, ≥ 50 estrelas) | 161.531 |
| Candidatos avaliados até fechar 1.000 aprovados (prefixo global) | 84.256 |
| **Repositórios no estudo** | **1.000** (532 Python, 468 TypeScript) |
| PRs mesclados coletados | 1.336.052 |
| PRs com SAR calculado (autor humano, com arquivo de produção) | 733.876 |
| Reviews registrados | 3.341.896 |
| Módulos | 17.906 |
| Janelas de 90 dias (período comum 2023-07-01 a 2026-10-23) | 13 |
| Unidades RQ3 (módulo × par de snapshots, ≥ 3 PRs) | 55.059 |
| Unidades RQ4 (repositório × janela) | 7.933 |

"Aprovado" significa elegível à RQ4 (a mais exigente), então os mesmos 1.000 repositórios servem às RQ1, RQ3 e RQ4.

---

## 3. As métricas

**Do repositório (RQ1).**

| Sigla | O que mede |
|---|---|
| **DR** | PRs humanos mesclados com ≥ 1 review válido ÷ PRs humanos mesclados. **1 − DR** é a fração mesclada sem revisão |
| **TI** | Mediana, em horas, da abertura do PR até o primeiro review válido |
| **AR** | Reviews válidos ÷ PRs revisados |
| **NR** | Revisores humanos distintos no período |

**Do PR e do módulo (RQ2 a RQ4).**

| Medida | O que é |
|---|---|
| **SAR** | Índice de 0 a 1 da atividade de revisão do PR: média ponderada das **posições** (ranks) de comentários (0,30), abrangência (0,30), revisores (0,25) e iterações (0,15) |
| **SAR residual** | SAR sem o efeito de tamanho do PR, módulos tocados e repositório. Mede **mais ou menos revisão que o habitual naquele projeto** |
| **`x_k`** | Média do SAR residual dos PRs mesclados na janela *k* |
| **`E_k`** | Arestas de dependência entre módulos no snapshot *k* |
| **`g_{k+1}`** | Crescimento relativo: (E_{k+1} − E_k) ÷ E_k, truncado em p1/p99 |
| **`churn_entre`** | Arestas entre módulos adicionadas ou removidas por um módulo entre dois snapshots |
| **Instabilidade `I`** | Ce ÷ (Ca + Ce) do módulo (Martin) |

Confiabilidade do SAR agregado na unidade da RQ4: **0,70** (ICC 0,059; mediana de 37 PRs por unidade), acima do critério do protocolo (≥ 0,5). No piloto de 29 repositórios era ≈ 0,28.

---

## 4. Como ler um teste de hipótese neste estudo

Seguindo o guia da disciplina (partes 8 e 9):

1. **H0** é a hipótese "nada acontece" (sem efeito). **H1** é o que se quer evidenciar. As duas falam de **parâmetros da população** (β, ρ, razão de chances), nunca da amostra, e a igualdade fica em H0.
2. **α = 0,05**, definido antes de olhar os dados. O teste é **bicaudal**: H1 aceita efeito para qualquer lado.
3. **p-valor:** a probabilidade de ver um resultado tão extremo se H0 fosse verdade. **p < α rejeita H0; p ≥ α não rejeita.**
4. **Não rejeitar H0 não prova que H0 é verdadeira.** Por isso o protocolo exige mais: só se pode dizer "não há efeito relevante" quando o **intervalo de confiança inteiro** cai dentro de ±SESOI (o menor efeito que importaria).
5. **SESOI** (menor efeito de interesse): |β padronizado| ≥ 0,10; na logística, razão de chances por desvio-padrão ≥ 1,20 ou ≤ 0,83.
6. **Holm:** os testes principais da RQ3 e da RQ4 formam uma família, e o p é corrigido para duas decisões.
7. **Rótulos do protocolo:** Apoiada · Contrária · Nulo informativo · Inconclusiva. Nunca "refutada". O protocolo atribui rótulo de decisão apenas aos testes principais da RQ3 e da RQ4; a RQ1 e a RQ2 são reportadas sem rótulo formal, com a leitura do resultado em palavras.

**Hipótese de pesquisa × hipótese estatística.** A hipótese de pesquisa diz o que se espera (por exemplo, "mais revisão está associada a menos mudança"); H0 e H1 dizem o que o teste decide (por exemplo, "β = 0" contra "β ≠ 0"). Na RQ1 e na RQ2 não há direção definida ou esperada para cada par; nas RQ3 e RQ4 a hipótese de pesquisa tem direção (mais revisão → **menos** alteração das dependências), mas o teste é bicaudal. Isso é mais rigoroso, porque exige evidência contra "sem efeito" nos dois sentidos. Para conferir que a escolha não decide o resultado: com teste unicaudal à esquerda (H1: efeito < 0) os p seriam **0,90** (RQ3, estimativa positiva) e **0,154** (RQ4), e **nenhum rejeita H0 a 5%**.

---

## 5. As questões de pesquisa, hipóteses e testes

Cada RQ segue a mesma ordem: pergunta, métricas, hipótese, teste, resultado, conclusão.

### RQ1. Como a atividade de revisão de código está relacionada às características dos repositórios e de suas comunidades?

**Métricas.** Atividade de revisão, por repositório: DR (fração de PRs revisados; 1 − DR é a fração sem revisão), TI (horas até a primeira revisão), AR (reviews por PR revisado), NR (revisores distintos) e NR por 100 PRs. Características: log das linhas de produção (tamanho), log dos autores de PR (comunidade), idade, linguagem e presença de CI.

**Hipótese de pesquisa.** A atividade de revisão está associada às características dos repositórios e de suas comunidades. Não há direção definida, pois não há teoria que justifique um sinal para cada par.

**Hipóteses estatísticas.**
- **H0 (nula):** não existe associação entre a atividade de revisão de código e as características dos repositórios e de suas comunidades (ρ = 0 em todos os pares métrica × característica).
- **H1 (alternativa):** existe associação entre a atividade de revisão de código e as características dos repositórios e de suas comunidades (ρ ≠ 0 em ao menos um par).

**Teste.** Correlação de Spearman (não exige normalidade) entre cada métrica e cada característica (5 × 5 = 25 pares), com IC por bootstrap de repositórios (B = 2.000) e correção `q_BH`. A decisão é feita **par a par** (`q_BH` < 0,05); não há um p-valor global único para H0, e ele não foi calculado.

**Caracterização descritiva da atividade de revisão.** Antes da associação, os dados são descritos (não entram em H0/H1).

| Medida | Mediana por repositório | Média | Quartis (Q1 – Q3) |
|---|---|---|---|
| 1 − DR (PRs sem revisão) | **10,0%** | 19,4% | 1,1% – 29,8% |
| TI (horas até a 1ª revisão) | 7,1 | 14,1 | 2,6 – 17,8 |
| AR (reviews por PR revisado) | 1,88 | 2,12 | 1,51 – 2,48 |
| NR (revisores distintos) | 16 | 25,1 | 10 – 28 |
| NR por 100 PRs | 2,9 | 3,8 | 1,6 – 4,8 |

Agregando todos os repositórios, **22,8%** dos PRs humanos mesclam sem revisão válida e **77%** são revisados. A distribuição é muito assimétrica (TI e NR têm cauda longa). TypeScript responde mais rápido (mediana de TI 5,0 h contra 9,3 h em Python).

**Resultado da associação.** Associações mais fortes (todas com `q_BH` < 0,001):

| Par | ρ |
|---|---|
| NR × log(autores de PR) | **+0,66** |
| NR por 100 PRs × log(linhas de produção) | −0,38 |
| NR × log(linhas de produção) | +0,27 |
| TI × idade do repositório | +0,23 |
| TI × ser TypeScript | −0,19 |
| AR × ser TypeScript | −0,16 |
| AR × log(autores) / AR × idade | +0,15 / +0,15 |

A presença de CI não mostra associação com nenhuma métrica (todos os `q_BH` > 0,09).

**Leitura (sem rótulo formal de decisão, conforme o protocolo).** H0 é rejeitada em vários pares: a atividade de revisão está associada ao tamanho, ao número de autores, à idade e à linguagem dos repositórios, com magnitudes que vão de pequenas a fortes; a presença de CI não se associa a nenhuma métrica. NR cresce com o número de autores quase por construção, por isso a versão "por 100 PRs" também é reportada. São associações marginais, par a par, sem controle mútuo entre as características (que são correlacionadas entre si), e não indicam causa.

### RQ2. Como evolui, ao longo do tempo, o número de dependências entre módulos?

**Métricas.** `E_k`: número de arestas de dependência entre módulos no snapshot da janela *k* (13 janelas de 90 dias). Para a relação complementar com a revisão: instabilidade `I` do módulo (Ce ÷ (Ca + Ce)) e fronteira `b` (arestas que entram no módulo ou saem dele).

**Hipótese de pesquisa.** O número de dependências entre módulos tende a crescer ao longo do tempo.

**Hipótese estatística.** **H0:** não há tendência monotônica de `E_k` no repositório. **H1:** há tendência.

**Teste.** Mann-Kendall de `E_k` em cada repositório (≥ 8 snapshots), com correção `q_BH`. Como complemento, a relação entre a revisão acumulada do módulo e `I` (ou `b`) usa Spearman por repositório e meta-análise de efeitos aleatórios (**H0:** ρ = 0; **H1:** ρ ≠ 0; sem direção definida).

**Resultado.** Dos 1.000 repositórios, 980 entram no teste (≥ 8 snapshots) e 979 têm τ calculado. Destes, **876 têm tendência crescente** (89%), 8 decrescente e 95 sem tendência (q < 0,05). Python: 451 de 520. TypeScript: 425 de 459. τ mediano = 0,92.

| Relação complementar com a revisão | Escopo | Repositórios | ρ [IC 95%] | p |
|---|---|---|---|---|
| Instabilidade `I` | geral | 600 | −0,028 [−0,051; −0,006] | 0,015 |
| | TypeScript | 274 | −0,057 [−0,090; −0,025] | 0,0005 |
| | Python | 326 | +0,004 [−0,028; +0,035] | 0,82 |
| Fronteira `b` | geral | 634 | +0,075 [0,052; 0,097] | 7 × 10⁻¹¹ |

**Leitura (sem rótulo formal de decisão, conforme o protocolo).** O resultado é **consistente com o esperado**: o número de dependências entre módulos cresce em quase todos os repositórios. O protocolo não fixa um critério numérico para "tende a crescer"; por isso a fração é reportada e não classificada. A métrica é contagem absoluta de arestas, sem normalizar pelo tamanho do código (ver limitações). A relação complementar com a revisão é pequena (|ρ| < 0,10): módulos mais revisados têm um pouco mais de arestas na fronteira, o que pode refletir módulos maiores e mais centrais. Essas relações não têm correção para múltiplas comparações.

### RQ3. Dentro do repositório, módulos com mais revisão do que o habitual têm menor probabilidade de alterar suas dependências?

*Dentro do repositório, módulos com mais revisão do que o habitual numa janela têm menor probabilidade de alterar suas dependências para outros módulos nessa janela?*

**Métricas.** SAR residual (exposição), `churn_entre` (desfecho: arestas entre módulos adicionadas ou removidas pelo módulo entre dois snapshots), número de arquivos e de PRs do módulo e linguagem (controles).

- **Hipótese de pesquisa H3:** mais SAR residual está associado a **menor** probabilidade de `churn_entre > 0` (direção esperada: negativa). "Apoiada" significaria menos alteração de dependências; `churn_entre` mede volume de mudança, não degradação.
- **Hipótese estatística. H0:** razão de chances (OR) por +1 DP de SAR residual = 1. **H1:** OR ≠ 1 (bicaudal).
- **Modelo:** regressão logística de `churn_entre > 0` sobre SAR residual, `log(arquivos do módulo)`, `log(PRs do módulo)` e linguagem. Erro padrão agrupado por repositório (1.000 grupos).
- **Amostra:** 55.059 pares módulo × snapshot, 1.000 repositórios; 59,5% têm alteração de arestas (guarda de viabilidade aprovada).

| Medida | Valor |
|---|---|
| Log da razão de chances por DP | **+0,019** [−0,010; +0,049] |
| Razão de chances por DP | 1,02 [0,99; 1,05] |
| p (bicaudal) | **0,199** |
| p com Holm | 0,397 |
| SESOI | ±0,186 (OR 0,83 a 1,20) |
| **Rótulo** | **Nulo informativo** |

**Conclusão.** Não rejeita H0 (p = 0,199 ≥ 0,05; com Holm, 0,397). Como o IC está inteiramente dentro de ±SESOI, o protocolo autoriza dizer: **nenhuma associação acima do limiar de relevância adotado (SESOI, uma convenção de efeito pequeno)** entre a revisão e a probabilidade de o módulo alterar suas dependências. O estudo é observacional, e a frase não é causal.

**Verificações adicionais:** SAR encolhido (p = 0,79), exposição defasada (p = 0,61), sem o par final de 41 dias (p = 0,25), sem Python (p = 0,99), sem TypeScript (p = 0,11). **Nenhuma rejeita H0.**

**Outros desfechos** (sem correção para múltiplas comparações; os sinais são mistos):
- Entre os módulos que **tiveram** alteração, mais SAR residual vem com **menos** volume de alteração (coeficiente −0,72; p = 1,6 × 10⁻⁷).
- Mais SAR residual vem com **maior** chance de **adicionar** arestas (+0,52; p = 0,005), e com menor volume adicionado (−0,50; p = 0,0004).
- ΔI do módulo: sem efeito (p = 0,17).

Sinais opostos em desfechos diferentes não sustentam uma conclusão: o resultado principal permanece "nulo".

### RQ4. Dentro do repositório, janelas com mais revisão do que o habitual precedem menor crescimento das dependências na janela seguinte?

*Dentro do repositório, janelas com mais revisão do que o habitual precedem menor crescimento relativo das dependências entre módulos na janela seguinte?*

**Métricas.** `x_k` (média do SAR residual da janela *k*, exposição), `g_{k+1}` (crescimento relativo de `E`, desfecho), `log E_k`, número de PRs e linguagem (controles).

- **Hipótese de pesquisa H4:** `x_k` maior está associado a `g_{k+1}` **menor** (direção esperada: negativa). O defasamento garante a precedência temporal, sem implicar causa.
- **Hipótese estatística. H0:** β padronizado = 0. **H1:** β ≠ 0 (bicaudal).
- **Modelo:** misto (REML), `g_{k+1} ~ x_k + log E_k + log(nº PRs)_k + linguagem + (1 | repositório)`.
- **Amostra:** 7.933 repositório × janela, 1.000 repositórios.

| Medida | Valor |
|---|---|
| Coeficiente de `x_k` (bruto) | −0,079 [−0,232; +0,073] |
| **β padronizado** | **−0,011** [−0,031; +0,010] |
| p (bicaudal) | **0,308** |
| p com Holm | 0,397 |
| SESOI | ±0,10 |
| **Rótulo** | **Nulo informativo** |
| Menor efeito detectável (80% de poder) | |ρ| ≈ 0,094 |

**Conclusão.** Não rejeita H0 (p = 0,308). IC dentro de ±0,10, logo **nenhuma associação acima do limiar de relevância adotado** (SESOI, uma convenção). O estudo tem poder para detectar efeitos a partir de ≈ 0,09, abaixo do SESOI, e por isso o resultado é informativo e não apenas "inconclusivo".

**Verificações adicionais:** OLS com erro padrão agrupado (p = 0,72), sem Python (p = 0,78), sem TypeScript (p = 0,45), truncando em p5/p95 (p = 0,71), `log(E_{k+1}/E_k)` (p = 0,37), controlando o crescimento anterior (p = 0,80). Nenhuma rejeita H0.

**Exceção.** Com a exposição **contemporânea** (`x_{k+1}` × `g_{k+1}`) o coeficiente é −0,258 (p = 0,004). Esta não é a análise planejada, e a medida pode refletir o próprio crescimento (mais PRs e mais mudança na mesma janela), ou seja, causa reversa. O protocolo definiu a versão defasada justamente para evitar isso.

---

## 6. Normalidade dos dados e validade dos testes

**Motivo.** O teste t (e o t/Wald dos coeficientes) só é válido se a distribuição for normal. Por isso a normalidade foi verificada nos dados reais, com Shapiro-Wilk, D'Agostino-K² e Anderson-Darling, além de assimetria, curtose e Q-Q plots (`Artefatos/resultados_normalidade/`). Com n grande, qualquer desvio mínimo rejeita a normalidade, então a leitura se apoia também em assimetria e curtose.

**Resultado.** Nenhuma variável é normal (Shapiro e D'Agostino com p < 10⁻¹⁵ em todas):

| Variável / resíduo | n | Assimetria | Curtose em excesso |
|---|---|---|---|
| DR, 1 − DR (por repositório) | 1.000 | ∓1,3 | 0,9 |
| TI (por repositório) | 1.000 | 4,7 | 31,3 |
| AR / NR (por repositório) | 1.000 | 2,1 / 7,2 | 8,0 / 69,7 |
| SAR residual (exposição RQ3) | 62.664 | −0,06 | 0,9 |
| `churn_entre` (desfecho RQ3) | 185.157 | 45,9 | 3.985 |
| `x_k` (exposição RQ4) | 7.933 | 0,27 | 2,1 |
| `g_{k+1}` (desfecho RQ4) | 7.933 | 5,6 | 35,7 |
| **Resíduo do modelo misto RQ4** | 7.933 | **4,6** | **29,8** |

**O que isso significa, teste a teste:**

| Teste | Depende de normalidade? | Situação |
|---|---|---|
| RQ1 e RQ2 (Spearman) | Não (usa postos) | Válido |
| RQ2 (Mann-Kendall) | Não | Válido |
| **RQ3 (logística)** | **Não é pressuposto**: o p é de Wald com erro padrão agrupado, e não depende de resíduo normal | Válido; o desfecho é binário |
| **RQ4 (modelo misto)** | **Sim, dos resíduos**, e eles não são normais | Exige confirmação por método sem normalidade |

**Alternativa sem normalidade (bootstrap de repositórios).** Reamostrando repositórios inteiros (RQ4: 2.000 reamostras; RQ3: 300), o resultado é o mesmo:

| | p do modelo principal | p do bootstrap | IC 95% do bootstrap | Decisão |
|---|---|---|---|---|
| RQ3 (coef. por unidade de SAR residual) | 0,198 | **0,240** | [−0,134; +0,527] | não rejeita H0 |
| RQ4 (coef. bruto de `x_k`) | 0,308 | **0,734** | [−0,206; +0,143] | não rejeita H0 |

**Conclusão da verificação.** A falta de normalidade **não altera nenhuma decisão**: o teste principal e o bootstrap, que não assume normalidade, concordam em não rejeitar H0 nas duas RQs. Isso responde ao risco levantado em aula (um teste inválido poderia levar a rejeitar H0 indevidamente): aqui o resultado independe do pressuposto, por três razões somadas: n grande (7.933 e 55.059), erro padrão agrupado por repositório, e o bootstrap concordando.

**Observação sobre o Spearman marginal.** O Spearman bruto entre exposição e desfecho dá ρ ≈ 0,03 com p pequeno nas duas RQs, só porque n é enorme. Ele **não controla** o número de PRs, o tamanho do módulo ou a linguagem, e por isso não responde à mesma pergunta dos modelos. Fica apenas como associação bruta, e uma associação de 0,03 é desprezível em magnitude.

---

## 7. Limitações

1. **Estudo observacional.** A atividade de revisão responde à mudança, e não só a influencia. Nenhuma associação aqui prova causalidade.
2. **Acoplamento em contagem absoluta de arestas**, sem normalizar pelo tamanho do código: parte do crescimento da RQ2 reflete o crescimento do próprio repositório.
3. **`churn_entre` só vê arestas de saída** do módulo; entradas novas vindas de outros módulos ficam fora.
4. **O SAR mistura incidência e intensidade** da revisão. O índice é por ranks, então não mede concentração.
5. **Revisão fora do GitHub não é vista**; só entram reviews formais e comentários da plataforma.
6. **Escopo:** repositórios TypeScript e Python com ≥ 50 estrelas, revisão humana ativa e histórico suficiente.
7. **Múltiplas comparações:** só os testes principais da RQ3 e da RQ4 têm correção de Holm. Na RQ1 e na RQ2 vale `q_BH` onde indicado; as verificações adicionais e os outros desfechos não têm correção.
8. **Critério de "tende a crescer" (RQ2).** O protocolo não fixa critério numérico, e nenhum foi criado depois de ver os dados. Por isso a RQ2 é reportada sem rótulo formal de decisão, com a fração de repositórios crescentes.
9. **Associações da RQ1.** São 25 testes marginais, sem controle mútuo entre as características (colineares); a correção `q_BH` vale dentro do conjunto de 25. Não há teste global único.
10. **Consolidação de 03/11.** O protocolo prevê um passe final até 06/11; se ele alterar o conjunto, os números devem ser regerados (os scripts reproduzem tudo).

---

## 8. O que mudou em relação ao PDF preliminar (29 repositórios TypeScript)

| | PDF preliminar | Coleta oficial |
|---|---|---|
| Repositórios | 29 (só TypeScript) | **1.000** (532 Python + 468 TypeScript) |
| Janelas | 24 de 30 dias | **13 de 90 dias** |
| RQ1 | "Apoiada": 20% dos PRs concentram 81% dos comentários (distribuição por PR) | Nova pergunta (relação com as características dos repositórios), com a caracterização descritiva preservada: 22,8% dos PRs sem revisão válida e 77% revisados, outra definição de revisão e outra unidade (repositório) |
| RQ2 | "Parcialmente apoiada" (26 de 29; linear) | **89% crescentes** (876 de 979), consistente com o esperado; a cláusula "não linear" foi retirada do teste |
| RQ3 | "Não apoiada, direção contrária" (β = +0,269; p = 0,014) | **Nulo informativo** (OR 1,02; p = 0,199) |
| RQ4 | "Não apoiada" (p = 0,157) | **Nulo informativo** (β padronizado −0,011; p = 0,308) |
| Medida RQ3 | OLS de `log1p(churn)` por PR | Logística de `churn_entre > 0` por módulo × par |
| Medida RQ4 | SAR do módulo no mês × crescimento no mesmo mês | SAR da janela *k* × crescimento na janela *k+1* |
| Confiabilidade do SAR (RQ4) | ≈ 0,28 | **0,70** |

O efeito "contrário" da RQ3 no preliminar **não se confirma**: com mais dados, o intervalo passa a incluir zero e a ficar dentro da faixa irrelevante. Os rótulos "Não apoiada" do PDF também não são os do protocolo (Apoiada, Contrária, Nulo informativo, Inconclusiva), e o protocolo só atribui rótulo de decisão à RQ3 e à RQ4.

---

## 9. Conclusão

Em 1.000 repositórios de código aberto, o número de dependências entre módulos **cresce** em quase todos (89%), e a maioria dos PRs é revisada (77%). A atividade de revisão está associada ao tamanho, ao número de autores, à idade e à linguagem dos repositórios (RQ1). Nas hipóteses da RQ3 e da RQ4, **não se detecta associação** entre mais revisão e menos mudança ou menor crescimento das dependências: o resultado é "nulo informativo", com intervalos de confiança que excluem efeitos acima do limiar de relevância adotado. A falta de normalidade dos dados foi verificada e **não altera as decisões**. A suposição de que "revisões mais robustas mantêm o sistema organizado" não encontra respaldo nestes dados, nesta forma de medir e neste tipo de estudo observacional; isso não prova que a revisão não tenha nenhum efeito, apenas que ele não é detectável nem relevante aqui.

## 10. Rastreabilidade

- Resultados: `/Users/marcos/revarq_consolidacao_f/analise/` (`confirmatorias_v13.csv`, `rq1_v13_*`, `rq2_v13_*`, `rq3_v13_*`, `rq4_v13_*`, `poder_v13.csv`).
- Normalidade e alternativas: `Artefatos/normalidade_coleta.py` e `Artefatos/resultados_normalidade/` (`normalidade.csv`, `alternativas_sem_normalidade.csv`, `conferencia_modelos.csv`, Q-Q plots).
- Protocolo: `Documentacao/revarq_documento_unico_v1.3.md` (seções 6.1, 6.3 e 7.1). Métricas: `Codigo/docs/`.
