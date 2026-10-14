# Respostas às questões de pesquisa

## Identificação do estudo

**Objetivo.** Analisar a relação entre a atividade de revisão de código e a evolução do acoplamento entre módulos
ao longo das versões do repositório.

**Dados analisados.** Repositórios TypeScript de código aberto no GitHub, com todos os pull requests (PRs) integrados
na branch padrão, seus reviews e comentários, e o grafo de dependências entre arquivos extraído com dependency-cruiser.
Os repositórios passaram por critérios de seleção (entre eles: ≥ 1.000 estrelas, ≥ 500 PRs integrados, ≥ 6 releases
estáveis, atividade recente e revisão humana) e por validação da coleta e da extração.

| Item | Valor |
|---|---|
| Repositórios | **29** (TypeScript) |
| Janelas de estudo | 24 janelas fixas de 30 dias, terminando em 31/12/2024 (696 pares repositório × janela) |
| Releases estáveis | 174 (6 por repositório) |
| PRs coletados | 24.547, dos quais 20.013 caem nas janelas |
| PRs no estudo (RQ1) | **11.888** (nas janelas e com ao menos um arquivo de produção) |
| PRs com arestas medidas (RQ3) | **11.241** |
| Unidades módulo × janela (RQ4) | **1.891** (≥ 3 PRs; 348 módulos) |
| Pares repositório × janela (RQ2) | **696** |
| PRs com ΔI calculado | 65, em 22 repositórios |

**Exclusões.** Dez PRs com dados incompletos no GitHub (conexão de arquivos ou comentários truncada) foram excluídos,
9 deles nos 29 repositórios. Cinco repositórios não passaram na validação (extração de dependências com falha, janelas de
release degeneradas ou ΔI não amostrável) e ficaram fora: nuxt, ohif, hono, gitpod e umi. Três repositórios dos 29
(matrix-js-sdk, vuejs/core e react-native-gesture-handler) ficaram abaixo do corte de concordância do diff local
(0,89; 0,67; 0,75, com 9, 3 e 4 PRs sorteados) e foram mantidos; a análise sem eles está reportada nas RQ3 e RQ4.

### Medidas

| Medida | Definição |
|---|---|
| **NR** | Revisores humanos distintos (review ou comentário inline), sem o autor e sem bots |
| **DR** | Comentários humanos (sem o autor e sem bots) ÷ arquivos de produção do PR |
| **TI** | Commits depois do primeiro review humano ÷ dias abertos (mínimo de 1 dia) |
| **AR** | Arquivos de produção com comentário inline humano ÷ arquivos de produção do PR |
| **SAR** | Média dos ranks percentis (0 a 1) de DR, TI, AR e NR sobre todos os PRs do estudo |
| **SAR residual** | SAR sem o efeito de tamanho (linhas e arquivos), módulos tocados, tipo de PR e repositório |
| **Churn do PR** | Arestas de dependência adicionadas ou removidas pelo PR (conjunto de arestas de saída dos arquivos de produção alterados, entre o commit de merge e o pai) |
| **Fronteira b do módulo** | Arestas entre módulos que entram no módulo ou saem dele, no fim de cada janela |
| **Crescimento da fronteira** | (b − b da janela anterior) ÷ b da janela anterior, limitado aos percentis 1 e 99 |
| **SAR encolhido** | Média do SAR dos PRs que tocaram o módulo na janela, puxada em direção à média geral conforme o número de PRs (empirical Bayes) |

### Como ler os resultados

- **IC 95%:** faixa de valores compatíveis com os dados. Se inclui 0, os dados não permitem afirmar efeito.
- **p:** probabilidade de resultado tão extremo se não houvesse efeito. Critério do protocolo: p < 0,05, bicaudal.
- **Erro padrão agrupado por repositório:** corrige o fato de PRs do mesmo repositório não serem independentes.
- **Efeito padronizado:** o coeficiente em unidades de desvio-padrão (coeficiente × dp da exposição ÷ dp do desfecho,
  com os controles). Serve de referência de magnitude.
- **Limiar de relevância do protocolo:** |ρ| ≥ 0,30. Foi definido para a correlação entre SAR e ΔI. Aqui o desfecho é
  outro (churn e crescimento da fronteira), e o efeito padronizado do modelo não é o ρ de Spearman; por isso o 0,30
  é usado só como referência de magnitude, nunca como teste do critério original.
- **Testes confirmatórios:** apenas os modelos principais da RQ3 e da RQ4, fixados antes da análise. RQ1 e RQ2 são
  descritivas, e as demais análises são de robustez ou exploratórias, sem correção para múltiplas comparações.
- **Estudo observacional:** nenhuma associação aqui prova causalidade.

---

## RQ1. Como se distribui a atividade de revisão entre os PRs do repositório?

**Hipótese H1:** a maioria dos PRs tem baixa atividade de revisão, com uma minoria concentrando alta atividade.

**Objetivo.** Descrever a distribuição da atividade de revisão e verificar se ela é concentrada.

**Método.** Estatística descritiva de NR, DR, TI, AR e SAR sobre 11.888 PRs de 29 repositórios; concentração medida pela
parcela do total que cabe aos 20% de PRs com maior valor.

**Resultados.**

| Métrica | Mediana | Média | Máximo | % de zeros | Parcela do total nos 20% maiores |
|---|---|---|---|---|---|
| NR (revisores) | 1 | 1,28 | 9 | 9% | 38% |
| DR (comentários por arquivo) | 0 | 0,88 | 49 | 51% | 81% |
| TI (iterações por dia) | 0 | 0,46 | 22 | 54% | 84% |
| AR (abrangência) | 0 | 0,15 | 1 | 70% | 90% |
| Comentários humanos (total) | 0 | — | — | 51% | 81% |
| SAR (ranks) | 0,446 | 0,500 | 0,982 | 0% | 32% |

- 49% dos PRs têm ao menos um comentário humano; 9% não tiveram revisor humano.
- A distribuição é muito assimétrica (DR 7,1; TI 5,8; AR 2,0).
- O SAR por ranks tem piso (0,23), e por isso a parcela de 32% não mede concentração; ela deve ser lida nos componentes.
- A mediana do SAR fica entre 0,446 e 0,468 ao excluir bots, PRs sem revisão, criação ou remoção de módulo e PRs grandes.

> **Resposta direta.** Sim. A revisão é muito desigual: metade dos PRs não recebe nenhum comentário em arquivo de
> produção, e os 20% mais comentados reúnem 81% de todos os comentários.

**Situação da hipótese: apoiada** (descritiva).

**Limitações.** A população inclui PRs de bots (0,6%) e PRs sem revisão humana (9%). Estão fora PRs sem arquivo de produção
(41% dos PRs nas janelas). Revisores e comentários vêm da plataforma e não capturam revisão feita fora dela.

---

## RQ2. Como o acoplamento entre módulos evolui ao longo das versões do repositório?

**Hipótese H2:** o acoplamento entre módulos tende a crescer ao longo das versões, de forma não linear.

**Objetivo.** Verificar se o acoplamento cresce e se o crescimento é linear.

**Método.** Número de arestas entre módulos no fim de cada uma das 24 janelas de 30 dias, por repositório (696 pares).
Tendência por repositório com Mann-Kendall; trajetória média com modelo misto (intercepto por repositório), comparando
modelo linear e quadrático por razão de verossimilhança, AIC e BIC.

**Resultados.**

| Resultado | Valor |
|---|---|
| Arestas entre módulos, mediana na primeira e na última janela | 222 → 339 |
| Variação relativa por repositório (mediana; quartis) | +29% (+22%; +83%) |
| Repositórios com queda entre a primeira e a última janela | 1 de 29 |
| Mann-Kendall por repositório (p < 0,05) | 26 crescentes, 1 decrescente, 2 sem tendência |
| Inclinação média (modelo linear misto) | +7,2 arestas por janela (erro padrão 0,41) |
| Quadrático × linear | razão de verossimilhança p = 0,31; AIC e BIC preferem o linear |

> **Resposta direta.** O acoplamento medido pelo número de arestas entre módulos cresce de forma consistente: em 26 dos
> 29 repositórios a tendência é de alta. Não há evidência de que o crescimento seja não linear.

**Situação da hipótese: parcialmente apoiada.** O crescimento é apoiado; a não linearidade não é.

**Limitações.**
- É contagem absoluta de arestas, sem normalizar pelo tamanho do código: parte do crescimento reflete o crescimento do próprio repositório.
- O layout de módulos é congelado a partir do último snapshot; módulos que surgem depois entram com zero arestas antes.
- Com a métrica de instabilidade média (ASI) por release, com 6 pontos por repositório, a maioria não mostra tendência
  (26 de 29; 1 crescente, 2 decrescentes). A conclusão de crescimento depende de a métrica ser a contagem de arestas.
- Os níveis de arestas não são comparáveis entre repositórios.

---

## RQ3. Qual é a relação entre a atividade de revisão de um PR e a variação de acoplamento que esse PR introduz?

**Hipótese H3:** PRs com maior atividade de revisão introduzem menor variação de acoplamento do que PRs com baixa atividade.
Direção esperada: coeficiente **negativo**.

**Objetivo.** Verificar, no nível do PR, se mais atividade de revisão se associa a menor alteração de dependências.

**Método.** Regressão linear (mínimos quadrados) de `log1p(churn do PR)` sobre o SAR residual, controlando `log1p(linhas)`,
`log1p(arquivos)`, número de módulos tocados e tipo de PR. Erro padrão agrupado por repositório, p e IC pela
distribuição t com 28 graus de liberdade. 11.241 PRs, 29 repositórios. O desfecho é o churn de arestas e não o ΔI por PR
do GQM, porque os 65 ΔI calculados são todos iguais a zero.

**Resultados principais (análise confirmatória).**

| Medida | Valor |
|---|---|
| Coeficiente do SAR residual | **+0,269** [0,059; 0,479] |
| p (erro padrão agrupado) | **0,014**; bootstrap selvagem em cluster: 0,021 |
| Efeito padronizado | **0,050** [0,011; 0,089] |
| Correlação parcial de Spearman (controles e repositório retirados) | **0,076** [0,036; 0,111] |
| Interpretação do coeficiente | +1 desvio-padrão do SAR residual (0,17) ↔ +4,8% em (1 + churn) |

**Robustez e análises exploratórias.**

| Verificação | Coeficiente | p |
|---|---|---|
| Sai um repositório por vez (29 saídas) | 0,21 a 0,33 | < 0,05 em todas |
| Inclinações por repositório: positivas em | 26 de 29 (I² = 0,67) | meta-análise 0,261, p = 0,0003 |
| Misto com inclinação aleatória por repositório | 0,271 | 0,0004 |
| Sem PRs de bots / só PRs revisados / sem PRs grandes | 0,256 / 0,270 / 0,271 | 0,023 / 0,005 / 0,007 |
| Sem os 3 repositórios abaixo do corte do diff local (26 repositórios) | 0,303 | 0,017 |
| Só os 20 repositórios de uma das duas coletas | 0,194 [−0,054; 0,443] | 0,119 |
| Contagem bruta de churn (Poisson) | razão 1,83 | 0,15 |
| Houve alteração de arestas? (logística) / quantidade entre os que alteraram | 0,930 / 0,128 | 0,0002 / 0,42 |

> **Resposta direta.** Não: PRs com mais atividade de revisão não alteram menos as dependências. Ocorre o contrário,
> em pequena escala: mais revisão acompanha mais alteração de arestas. O efeito é pequeno (efeito padronizado 0,05).

**Situação da hipótese: não apoiada.** A associação é estatisticamente distinguível de zero, mas na **direção
contrária** à hipótese, e o intervalo fica bem abaixo da referência de 0,30.

**Limitações.**
- **Causa reversa e confundimento:** PRs que mudam a estrutura tendem a atrair mais revisão. A associação não mostra que
  a revisão cause mais acoplamento, nem que não o reduza.
- **O desfecho tem 73% de zeros e cauda pesada.** O efeito aparece em *haver* alteração, e não em quanto; com a
  contagem bruta não é significativo, e entre PRs com churn positivo não é significativo.
- **Heterogeneidade** entre repositórios (I² = 0,67), embora quase toda no mesmo sinal.
- **Referência de 0,30:** vale a ressalva da identificação do estudo (desfecho e escala diferentes do ρ original).
- Com os 20 repositórios de uma só coleta o intervalo inclui zero; a estimativa padronizada é semelhante (0,036), e o que
  muda é a precisão.

---

## RQ4. Qual é a relação entre a atividade média de revisão por período e a taxa de crescimento do acoplamento nesse mesmo período?

**Hipótese H4:** períodos com maior atividade média de revisão apresentam menor taxa de crescimento do acoplamento.
Direção esperada: coeficiente **negativo**.

**Objetivo.** Verificar, no nível do módulo e da janela de 30 dias, se mais atividade média de revisão se associa a menor
crescimento das dependências do módulo com o resto do sistema.

**Método.** Modelo misto (REML) do crescimento da fronteira sobre o SAR encolhido, com intercepto aleatório por
repositório e por módulo aninhado; erro padrão e IC de Wald. 1.891 unidades módulo × janela (módulos com ≥ 3 PRs na
janela e crescimento definido), 348 módulos, 29 repositórios. A métrica do GQM (ΔI da release, uma observação por
repositório e release) não foi o desfecho principal; ela é reportada abaixo como análise exploratória.

**Resultados principais (análise confirmatória).**

| Medida | Valor |
|---|---|
| Coeficiente do SAR encolhido | **+0,069** [−0,027; 0,165] |
| p | **0,157** |
| Efeito padronizado | **0,040** [−0,015; 0,095] |
| Status do ajuste | `singular` (variâncias dos efeitos aleatórios mal identificadas) |
| Menor efeito padronizado detectável com 80% de poder (estimado com o erro padrão observado) | ≈ 0,09 |

**Robustez e análises exploratórias.**

| Especificação | Coeficiente | p |
|---|---|---|
| OLS, erro padrão agrupado por repositório | 0,043 [−0,073; 0,159] | 0,45 (bootstrap selvagem 0,47) |
| + efeito fixo de módulo | 0,058 | 0,34 |
| + efeito fixo de módulo e de janela | 0,060 | 0,35 |
| + controles (fronteira anterior, nº de PRs, nº de arquivos) | 0,021 | 0,69 |
| SAR médio da janela anterior (defasagem de 1 janela) | 0,010 | 0,88 |
| Misto sem os 3 repositórios abaixo do corte do diff local (26) | 0,059 | 0,25 |
| Sai um repositório por vez (OLS) | 0,016 a 0,085 | nenhum < 0,05 |
| Misto, mínimo de 5 PRs por unidade | 0,002 | 0,97 |
| Misto, mínimo de 2 PRs por unidade | 0,098 [0,003; 0,192] | 0,043 (singular); OLS nas mesmas unidades: 0,025, p = 0,71 |
| Média das inclinações por repositório (27 repositórios) | 0,072 [0,008; 0,135] | 0,029 |
| ΔI da release × SAR médio do período (Spearman, 95 pares) | ρ = 0,002 | 0,98 |

> **Resposta direta.** Não há evidência de que módulos em períodos de mais revisão cresçam menos em acoplamento. Nenhuma
> estimativa vai na direção prevista: as pontuais são zero ou positivas. Isso não prova que a revisão não tenha efeito.

**Situação da hipótese: não apoiada.** O teste confirmatório não achou associação (p = 0,157). É ausência de evidência
suficiente, e não prova de ausência: o intervalo exclui efeitos moderados (≥ 0,30) e efeitos negativos acima de
cerca de 0,02, mas não exclui efeitos positivos pequenos (até ≈ 0,10).

**Limitações.**
- **A exposição é pouco reprodutível no nível módulo × janela:** correlação entre metades dos PRs da unidade (split-half)
  r = 0,07 (Spearman-Brown 0,13; 3.151 unidades); ICC(1) = 0,05; confiabilidade esperada da média de uma unidade de
  ≈ 7 PRs: ≈ 0,28. Só 5% da variância do SAR dentro do repositório é atribuível ao módulo-janela. Isso se refere ao SAR
  **médio da unidade**, e não ao SAR de um PR (cuja consistência interna é α = 0,78). O critério de confiabilidade
  do protocolo (r ≥ 0,5) não é atendido para esta exposição.
- O modelo `singular` tem o efeito fixo estável (0,04 a 0,08 entre estimadores), mas variâncias mal identificadas.
- Duas exploratórias têm p < 0,05 (média das inclinações por repositório e misto com mínimo de 2 PRs), ambas positivas,
  portanto contrárias a H4; entre cerca de 20 verificações sem correção, não alteram a conclusão.
- O PR que toca vários módulos entra em várias unidades; 13,5% dos PRs não tocam módulo e ficam fora desta análise.
- **Referência de 0,30:** vale a ressalva da identificação do estudo.

---

## Síntese geral

**O que os resultados permitem afirmar.**
1. A atividade de revisão é muito concentrada: poucos PRs reúnem a maior parte dos comentários e das iterações (RQ1).
2. O número de dependências entre módulos cresce em quase todos os repositórios (RQ2).
3. No nível do PR, mais atividade de revisão acompanha **mais** alteração de dependências, em pequena magnitude (RQ3).
4. No nível do módulo e do mês, não se detecta relação entre a atividade média de revisão e o crescimento das
   dependências (RQ4).

**Hipóteses.**

| RQ | Hipótese | Situação | Natureza da evidência |
|---|---|---|---|
| RQ1 | H1 | Apoiada | Descritiva |
| RQ2 | H2 | Parcialmente apoiada (cresce; não linearidade não apoiada) | Descritiva e exploratória |
| RQ3 | H3 | Não apoiada (efeito pequeno, direção contrária) | Confirmatória |
| RQ4 | H4 | Não apoiada (ausência de evidência; exposição pouco reprodutível) | Confirmatória |

Nenhuma hipótese ficou classificada como inconclusiva; a RQ4 é a mais próxima disso, pela baixa reprodutibilidade da
medida e por não excluir efeitos positivos pequenos.

**O que depende de mudança na operacionalização do GQM.**
- RQ2 usa a contagem de arestas entre módulos por janela fixa de 30 dias, e não a instabilidade média (ASI) por release.
- RQ3 usa o churn de arestas do PR como desfecho, porque o ΔI por PR do GQM é igual a zero nos 65 PRs em que foi calculado.
- RQ4 usa o crescimento da fronteira por módulo e janela, e não o ΔI da release.
- O SAR é calculado por ranks, e não por normalização min-max.

**O que impede conclusões mais fortes.**
- O estudo é observacional, em 29 repositórios; a atividade de revisão responde à mudança, e não só a influencia.
- O SAR é um índice consistente por PR, mas pouco reprodutível quando agregado por módulo e mês; o resultado da RQ4
  vale para esta medida.
- A referência de 0,30 foi definida para outra relação e não é diretamente comparável.
- As análises de robustez e exploratórias não têm correção para múltiplas comparações.
- Escopo: PRs com arquivo de produção, em repositórios TypeScript com revisão humana ativa.

**Em uma frase.** Neste conjunto de dados, mais atividade de revisão não aparece associada a menos mudança de
acoplamento: no PR a associação é pequena e na direção oposta, e no módulo não há evidência detectável.

---

## Resumo para os slides

| | RQ1 | RQ2 | RQ3 | RQ4 |
|---|---|---|---|---|
| **Pergunta resumida** | Como a atividade de revisão se distribui entre os PRs? | Como o acoplamento entre módulos evolui? | Mais revisão no PR, menos mudança de acoplamento? | Mais revisão no período, menor crescimento do acoplamento? |
| **Amostra** | 11.888 PRs, 29 repositórios | 696 repositório × janela | 11.241 PRs | 1.891 módulo × janela |
| **Resultado principal** | 20% dos PRs reúnem 81% dos comentários; 51% sem comentário em arquivo de produção | Arestas crescem em 26 de 29 repositórios (mediana +29%); quadrático p = 0,31 | β = +0,269 [0,059; 0,479], p = 0,014; efeito padronizado 0,05 | β = +0,069 [−0,027; 0,165], p = 0,157; efeito padronizado 0,04 |
| **Resposta em uma frase** | A revisão é concentrada em poucos PRs. | O acoplamento cresce de forma quase linear em quase todos os repositórios. | Não: mais revisão acompanha um pouco mais de alteração de dependências. | Não há evidência de relação entre revisão e crescimento do módulo. |
| **Hipótese** | Apoiada | Parcialmente apoiada | Não apoiada (direção contrária) | Não apoiada (sem evidência) |
| **Ressalva indispensável** | SAR por ranks não mede concentração; ver os componentes | É contagem absoluta de arestas, sem normalizar pelo tamanho | Estudo observacional: revisão responde à mudança estrutural | SAR médio por módulo e mês é pouco reprodutível (ICC 0,05) |

**Mensagem final para a apresentação.** Mais revisão não reduziu a mudança de acoplamento nos dados observados. O que
aparece é pequeno e na direção oposta ao esperado no PR, e indistinguível de zero no módulo. Isso não prova que a
revisão não tenha efeito: a medida, a escala e o desenho observacional limitam o que se pode afirmar.

---

## Rastreabilidade

Resultados em `Artefatos/analise_rq3_rq4/resultados/` (tabela de todos os coeficientes: `tabela_coeficientes.csv`;
saída do `revarq-analyze`: `pipeline_29_repos/`). Scripts: `Artefatos/analise_rq3_rq4/01_*.py` a `07_*.py` e
`run_all.sh`. Definições das métricas: `Codigo/docs/etapas.md` e `Codigo/docs/analise.md`.
