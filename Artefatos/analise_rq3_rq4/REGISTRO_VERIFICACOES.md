# Registro de verificações e limitações

Todas as verificações rodam sobre o SQLite consolidado do conjunto principal (`variante_29`) e não alteram o banco
(`file:...?mode=ro`). Scripts: `01` a `07` (veja `run_all.sh`).

| # | Verificação | Script | Resultado |
|---|---|---|---|
| 1 | SAR recomputado dos 4 ranks percentis | 01 | diferença máxima 1,1·10⁻⁵ |
| 2 | Resíduo do SAR recomputado (OLS com efeito fixo) | 01 | diferença máxima 1,0·10⁻⁶ |
| 3 | DR = comentários / arquivos de produção | SQL | 0 divergências em 11.888 PRs |
| 4 | Consistência interna e estrutura do SAR | 01 | α = 0,78; PC1 = 61% |
| 5 | Split-half do pipeline reproduzido (semente 42) | 02 | r = 0,071509; Spearman-Brown 0,133473 |
| 6 | ICC(1) por unidade módulo × janela | 02 | 0,053 (centrado) e 0,195 (sem centrar) |
| 7 | RQ3 principal reproduzido | 03 | 0,2692 (EP 0,1025; p 0,0139) |
| 8 | Erro padrão: bootstrap selvagem em cluster (19.999) | 03 | p = 0,021 |
| 9 | Influência: sai um repositório | 03 | 29 de 29 com p < 0,05; coeficiente 0,21 a 0,33 |
| 10 | Heterogeneidade por repositório | 03 | I² = 0,67; 26 de 29 positivas |
| 11 | Misto com inclinação aleatória | 03 | 0,271 [0,121; 0,420] |
| 12 | Valores extremos, Poisson, respostas alternativas | 03 | ver DIAGNOSTICO seção 3 |
| 13 | Escala de ρ: parcial de Spearman, bootstrap de repositórios (500) | 03 | 0,076 [0,036; 0,111] |
| 14 | RQ4: estrutura, ICC do crescimento | 04 | ICC repositório 0,09; módulo 0,15 |
| 15 | RQ4: misto reproduzido e 9 especificações | 04 | 0,069 (pipeline); 0,076 (refeito) |
| 16 | RQ4: bootstrap selvagem, sai um repositório | 04 | p = 0,47 / 0,29; 0 de 29 com p < 0,05 |
| 17 | Operacionalizações alternativas (9) | 05 | todas com sinal positivo, padronizado ≤ 0,10 |
| 18 | Conjuntos de 20, 26 e 29 repositórios, recalculados | 06 | ver DIAGNOSTICO seção 6 |
| 19 | Consistência de `n_arquivos_producao` entre tabelas | SQL | difere em 15,6% dos PRs com arestas ok |

## Limitações das verificações

- **Misto da RQ4 refeito no statsmodels** não convergiu com a mesma partida do pipeline; o efeito fixo é estável
  (0,04 a 0,08), as variâncias não. Para o reporte vale o valor do pipeline.
- **Bootstrap selvagem** usa pesos de Rademacher com a hipótese nula imposta e 29 clusters; com poucos clusters, o
  p é aproximado. A inversão do teste para um IC não foi feita.
- **ρ parcial de Spearman** usa ranks globais e retira controles e repositório por OLS; é uma aproximação do ρ do
  protocolo, e o IC vem de 500 reamostras de repositórios.
- **Meta-análise de inclinações por repositório** usa repositórios com n ≥ 60 (RQ3) e n ≥ 20 (RQ4); estimador de
  DerSimonian-Laird, que subestima a incerteza com poucos estudos.
- **Operacionalizações alternativas** não foram validadas externamente; foram comparadas por propriedades e por efeito
  no mesmo modelo, e nenhuma foi escolhida pelo p.
- **Número de comparações:** cerca de 60 estimativas neste diagnóstico, todas exploratórias. Um p < 0,05 isolado nas
  exploratórias não tem valor confirmatório.
- **Os dados do P1 e do P3 vêm de coletas em datas diferentes** (12/10 e 13/10) e de limiares de seleção com
  `min_window_prs` diferente; a análise combinada assume que isso não afeta o SAR nem o churn.
- **O código do pipeline (`Codigo/`) não foi alterado.** As correções propostas estão só nos documentos.
