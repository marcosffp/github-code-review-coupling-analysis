# Respostas às questões de pesquisa (piloto)

Este documento responde às RQs do GQM (`TI_GQM_atualizado(1).docx`) com os resultados da execução do piloto. Os números vêm de `dados/analise/` e `dados/graficos/`, gerados pela etapa 11 do pipeline (veja [`Codigo/docs/analise.md`](../Codigo/docs/analise.md) e [`plano_piloto.md`](plano_piloto.md)).

**Objetivo do GQM:** analisar a relação entre a atividade de revisão de código e a evolução do acoplamento entre módulos, ao longo das versões do repositório.

## Base de dados do piloto

| Item | Valor |
|---|---|
| Repositórios analisados | 46 (19 Java, 13 Python, 14 TypeScript) |
| Releases por repositório | 6 (R0 a R5), formando 5 janelas de PRs |
| PRs analisados (RQ1) | 920 (20 por repositório) |
| PRs com ΔI calculado (RQ3) | 135 (3 por repositório; 3 falharam no cálculo) |
| Pares (repositório, release) com ΔI (RQ2 e RQ4) | 225 com SAR e ΔI, mais 51 ignorados (R0 e releases sem PRs) |

O piloto planejava 60 repositórios, e a execução fechou com 46 (`dados/dados/repos_final.csv`). O SAR é `0,25 × (norm(DR) + norm(TI) + norm(AR) + norm(nº de revisores))`, com normalização min-max sobre todos os PRs (decisão D1).

---

## RQ1: Como se distribui a atividade de revisão entre os PRs do repositório?

**Hipótese H1:** a maioria dos PRs tem baixa atividade de revisão, e uma minoria concentra a alta atividade.

**Resposta: a H1 é sustentada.** A atividade de revisão é muito assimétrica e concentrada em poucos PRs.

| Métrica | Mediana | Média | Máximo | Assimetria |
|---|---|---|---|---|
| Nº de revisores | 1 | 1,30 | 4 | 2,05 |
| DR (comentários por arquivo alterado) | 0,50 | 1,28 | 33 | 5,14 |
| TI (iterações por dia aberto) | 0 | 0,50 | 14,1 | 5,25 |
| AR (arquivos discutidos / alterados) | 0 | 0,12 | 1 | 2,34 |
| SAR | 0,018 | 0,074 | 0,60 | 1,92 |

- A mediana de TI e de AR é 0: a maioria dos PRs não teve nova rodada de ajuste nem comentário em arquivo.
- A mediana de revisores é 1 em todos os escopos. Só Java e Python chegam a Q3 = 2.
- Os 20% de PRs com maior SAR (184 de 920) concentram **69,5%** da soma do SAR. Uma distribuição uniforme daria 20%. Por linguagem: Java 66,6%, Python 70,6%, TypeScript 68,8%.
- Python tem a revisão mais intensa (DR médio 1,75, SAR médio 0,090). TypeScript tem a mais leve (DR médio 0,71, SAR médio 0,053).

Gráficos: `dados/graficos/rq1_hist_{dr,ti,ar,sar,n_revisores}.png`. O histograma do SAR mostra a assimetria: cerca de 500 dos 920 PRs ficam perto de 0, com uma cauda longa até 0,6. O número de concentração (69,5%) vem da tabela `rq1_concentracao.csv`, não do histograma:

![Histograma do SAR](../dados/graficos/rq1_hist_sar.png)

---

## RQ2: Como o acoplamento entre módulos evolui ao longo das versões do repositório?

**Hipótese H2:** o acoplamento tende a crescer ao longo das versões, de forma não linear.

**Resposta: a H2 é sustentada só em parte.** Há uma alta pequena no conjunto, mas ela vem de poucos repositórios, e a maioria não mostra tendência.

- O ASI médio sobe de 0,643 em R0 para 0,657 em R5 (+0,014), mas a mediana quase não muda (0,641 em R0 e 0,648 em R5). Entre os 45 repositórios com ASI em R0 e R5, 19 subiram, 14 caíram e 12 ficaram iguais.
- A variação entre releases consecutivas é quase sempre nula ou minúscula. Dos 225 ΔI por release, **54,7%** são exatamente 0, 24,4% são positivos e 20,9% são negativos. O ΔI médio é +0,002. O maior em módulo é 0,09 (`apache__nifi`, que cai em R4 e volta em R5).
- No teste de Mann-Kendall por repositório (p < 0,05), só **4 de 46** têm tendência, e as quatro são crescentes. Nenhum repositório tem tendência decrescente.

| Linguagem | Repositórios | Crescente | Decrescente | Sem tendência | τ mediano | ASI médio |
|---|---|---|---|---|---|---|
| Java | 19 | 2 | 0 | 17 | −0,11 | 0,73 |
| Python | 13 | 1 | 0 | 12 | 0,23 | 0,55 |
| TypeScript | 14 | 1 | 0 | 13 | 0,67 | 0,62 |

- Os repositórios com tendência crescente são `agentscope`, `hadoop`, `shardingsphere` e `vitest`.
- A **não linearidade** não foi testada. Os dados mostram patamares longos sem mudança e saltos pontuais (por exemplo `lerobot`: 0,41, 0,41, 0,41, 0,47, 0,55, 0,53), o que é compatível com crescimento em degraus, mas o pipeline só roda Mann-Kendall, que é monotônico.
- Cada repositório tem só 6 pontos, e o teste tem pouco poder. Os "sem tendência" podem esconder tendências reais.
- `tradingview__lightweight-charts` só tem ASI em R5, e 6 repositórios de TypeScript, 3 de Java e 3 de Python ficaram fora do teste por falta de variação ou de pontos.

Gráfico: `dados/graficos/rq2_asi_linhas.png`.

![ASI por release](../dados/graficos/rq2_asi_linhas.png)

---

## RQ3: Qual é a relação entre a atividade de revisão de um PR e a variação de acoplamento que ele introduz?

**Hipótese H3:** PRs com maior atividade de revisão introduzem menor variação de acoplamento.

**Resposta: a H3 não é sustentada.** Não há relação significativa, e o sinal estimado vai na direção contrária à hipótese.

| Teste (n = 135) | ρ de Spearman | p |
|---|---|---|
| SAR × ΔI | 0,145 | 0,094 |
| SAR × ΔI relativo | 0,028 | 0,743 |

- Na regressão OLS de ΔI relativo sobre SAR, com controle de linhas alteradas, proporção de módulos tocados e tipo de PR, o coeficiente do SAR é +0,0072 (p = 0,094, R² = 0,053). Nenhum controle é significativo, e a categoria de referência de `tipo_pr` é `chore`.
- Nenhum resultado chega a p < 0,05. Como o sinal é positivo, mais revisão não aparece associada a menos acoplamento.
- **Limitação importante:** 97,8% dos PRs da amostra têm ΔI exatamente 0. A variável resposta quase não varia, então o teste tem pouquíssimo poder. O resultado não mostra "revisão não importa". Mostra que, nesta amostra, a maioria dos PRs não mexe no ASI.
- Os 3 PRs por repositório não são independentes entre si, e os erros padrão do OLS são otimistas (veja as limitações em `Codigo/docs/analise.md`).

Gráfico: `dados/graficos/rq3_sar_delta_relativo.png`.

![SAR por ΔI relativo](../dados/graficos/rq3_sar_delta_relativo.png)

Quase todos os pontos ficam em ΔI = 0. A reta sobe só por causa de dois PRs isolados (SAR ≈ 0,29 com ΔI relativo ≈ 0,06 e SAR ≈ 0,04 com ΔI relativo ≈ 0,014), então o coeficiente positivo não indica uma tendência.

---

## RQ4: Qual é a relação entre a atividade média de revisão por período e a taxa de crescimento do acoplamento no mesmo período?

**Hipótese H4:** períodos com maior atividade média de revisão têm menor taxa de crescimento do acoplamento.

**Resposta: a H4 não é sustentada.** Não há correlação detectável entre o SAR médio do período e o ΔI da release.

| Escopo | ρ de Spearman | p | n |
|---|---|---|---|
| Geral | 0,031 | 0,647 | 225 |
| Java | −0,027 | 0,793 | 95 |
| Python | 0,158 | 0,210 | 65 |
| TypeScript | 0,040 | 0,753 | 65 |

- Na regressão linear de ΔI da release sobre o SAR médio, o coeficiente é −0,0043 (p = 0,769, R² = 0,0004). O sinal é negativo, como a H4 prevê, mas o efeito é praticamente zero e não significativo.
- O R² mostra que o SAR médio do período explica menos de 0,1% da variação do ΔI.
- Como na RQ2, mais da metade dos ΔI por release é exatamente 0, o que limita o que a correlação consegue detectar.
- Os pares do mesmo repositório (5 por repositório) não são independentes, e os p-valores são otimistas.

Gráfico: `dados/graficos/rq4_sar_delta_release.png`.

![SAR médio por ΔI da release](../dados/graficos/rq4_sar_delta_release.png)

---

## Síntese para o objetivo do GQM

| RQ | Hipótese | Resultado |
|---|---|---|
| RQ1 | H1: poucos PRs concentram a revisão | **Sustentada.** Os 20% de maior SAR têm 69,5% da atividade. |
| RQ2 | H2: acoplamento cresce, de forma não linear | **Parcial.** Alta pequena (+0,014 de ASI), com tendência em 4 de 46 repositórios. Não linearidade não testada. |
| RQ3 | H3: mais revisão, menos ΔI por PR | **Não sustentada.** ρ = 0,03 a 0,14, não significativo, com 97,8% de ΔI nulo. |
| RQ4 | H4: mais revisão, menos crescimento por período | **Não sustentada.** ρ = 0,03 (p = 0,65). |

Neste piloto, **a atividade de revisão não apresenta relação detectável com a evolução do acoplamento entre módulos**. A revisão em si é muito desigual (RQ1), e o acoplamento entre módulos é quase estático entre releases (RQ2). Com pouca variação nos dois lados, qualquer efeito de revisão fica difícil de enxergar, tanto por PR quanto por período.

## Limitações

1. **Amostra do piloto.** São 46 repositórios, 20 PRs por repositório e 3 PRs de ΔI por repositório. A RQ3 usa só 135 PRs.
2. **Variável resposta degenerada.** O ΔI é 0 em 97,8% dos PRs (RQ3) e em 54,7% das releases (RQ4), o que reduz o poder dos testes.
3. **Independência.** Os PRs e as releases do mesmo repositório são tratados como independentes, e os erros padrão do OLS são clássicos. Os p-valores são otimistas, e os resultados nulos seriam ainda menos significativos com erros agrupados.
4. **Poucos pontos por série.** Mann-Kendall com 6 pontos por repositório tem pouco poder.
5. **Extratores diferentes por linguagem** (Depends, dependency-cruiser e grimp), então os níveis de ASI não são comparáveis entre linguagens. Java tem ASI médio de 0,73 contra 0,55 em Python.
6. **Correlação não é causalidade.** Mesmo um efeito significativo não provaria que a revisão causa menos acoplamento.
7. **Precisão.** Os CSVs de `analise/` guardam 6 dígitos significativos, e os valores aqui estão arredondados.
