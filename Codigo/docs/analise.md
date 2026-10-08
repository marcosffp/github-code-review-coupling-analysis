# Análise estatística

Esta página explica como rodar a etapa 11 (`revarq-analyze`) e como ler cada tabela e cada gráfico. Voltar para o [README](../README.md). As fórmulas das métricas estão na página de [etapas](etapas.md).

> **Esta análise é a do piloto.** A coleta corrigida (censo, DR sem o autor) alimenta as mesmas tabelas, mas a análise ainda não filtra bots, agentes de IA nem PRs sem revisão, usa o SAR por min-max, a janela por release e erros padrão clássicos. Os números dela sobre a coleta nova não respondem às hipóteses do protocolo novo; a análise estatística nova (SAR por ranks, residual e encolhido, erros padrão agrupados, modelos mistos, bootstrap e poder) é o Plano 10. Veja [mudanças da coleta](mudancas_da_coleta.md).

## Como rodar

Antes: etapas 9 (consolidar) e 10 (métricas) concluídas.

```bash
uv run revarq-analyze --config revarq.toml
```

O comando lê os arquivos consolidados, usa só os repositórios titulares de `repos_consolidado.csv` e grava as tabelas em `analise/` e os gráficos em `graficos/`. Não usa rede. Ignora `--only` e `--force`. Se a regressão de uma análise não puder ser estimada, o motivo vai para `logs/execucao_Pn.log` e a tabela fica só com o cabeçalho. Se uma análise falha por outro erro, as demais ainda rodam e o comando termina com código 1.

As tabelas são CSV em UTF-8. Célula vazia significa valor ausente (por exemplo, estatística que não pôde ser calculada). Números decimais saem com 6 dígitos significativos, e não com casas fixas como nos CSVs do contrato.

Escopos: onde a coluna `escopo` existe, o valor é `geral` (todos os titulares) ou a linguagem (`python`, `typescript`).

## RQ1: distribuição da atividade de revisão

### `analise/piloto_rq1_descritivas.csv`

Uma linha por escopo e métrica. Colunas: `escopo`, `metrica`, `n`, `media`, `desvio`, `minimo`, `q1`, `mediana`, `q3`, `maximo`, `assimetria`.

- `metrica`: `dr`, `ti`, `ar`, `sar` e `n_revisores`.
- Quartis por interpolação linear. `desvio` é o desvio padrão amostral (precisa de `n` ≥ 2) e `assimetria` é a assimetria amostral (precisa de `n` ≥ 3 e desvio diferente de zero). Sem dados suficientes, a célula fica vazia.
- Como ler: média muito acima da mediana e `assimetria` positiva indicam cauda longa (poucos PRs com muita atividade).

### `analise/piloto_rq1_concentracao.csv`

Colunas: `escopo`, `n_prs`, `prs_top20`, `fracao_sar_top20`. `prs_top20` é o número de PRs que formam os 20% de maior SAR (arredondado para cima) e `fracao_sar_top20` é a fração da soma do SAR que esses PRs concentram. Com 20% dos PRs, uma distribuição uniforme daria 0,2; quanto maior o valor, mais concentrada a atividade. Vazio se a soma do SAR é zero.

### Gráficos

`graficos/piloto_rq1_hist_dr.png`, `piloto_rq1_hist_ti.png`, `piloto_rq1_hist_ar.png`, `piloto_rq1_hist_sar.png` e `piloto_rq1_hist_n_revisores.png`: histogramas (20 faixas) de cada métrica, com todos os PRs titulares.

## RQ2: instabilidade por release e tendência

### `analise/piloto_rq2_asi_por_release.csv`

Colunas: `repo_id`, `linguagem`, `release` (`R0` a `R5`), `asi`, `delta_i_release`. Uma linha por repositório e release.

### `analise/piloto_rq2_tendencia_por_repo.csv`

Colunas: `repo_id`, `linguagem`, `n`, `tau`, `p`, `tendencia`.

Teste de tendência de Mann-Kendall sobre o ASI de `R0` a `R5` de cada repositório, a 5% de significância (`p` menor que 0,05). `n` é o número de releases com ASI. `tau` é o tau-b de Kendall do ASI contra a posição da release (positivo: instabilidade crescente). `tendencia` é `crescente`, `decrescente` ou `sem_tendencia`. Quando há menos de 4 pontos ou todos os valores são iguais, `tau` e `p` ficam vazios e a tendência é `sem_tendencia`.

### `analise/piloto_rq2_resumo_linguagem.csv`

Colunas: `linguagem`, `repos`, `crescente`, `decrescente`, `sem_tendencia`, `tau_mediano`, `n_ignorados`. Contagem dos repositórios por tendência em cada linguagem, a mediana do `tau` e quantos repositórios ficaram sem `tau`.

### Gráfico

`graficos/piloto_rq2_asi_linhas.png`: uma linha por repositório com o ASI de `R0` a `R5`. Releases sem ASI aparecem como lacunas.

## RQ3: atividade de revisão e ΔI por PR

Usa só os PRs da amostra de ΔI com `status_calculo = ok`.

### `analise/piloto_rq3_correlacao.csv`

Colunas: `par`, `rho`, `p`, `n`, `n_ignorados`. Duas linhas: `sar~delta_i` e `sar~delta_relativo`. É a correlação de Spearman (bicaudal) entre SAR e a variável de ΔI. `rho` vai de −1 a 1; `p` menor que 0,05 é o limiar adotado para chamar de significativo. `n_ignorados` conta PRs da amostra sem `delta_relativo`. Com menos de 3 pares ou uma série constante, `rho` e `p` ficam vazios.

### `analise/piloto_rq3_regressao.csv`

Colunas: `termo`, `coeficiente`, `erro_padrao`, `p`, `r2`, `n`, `descartados`, `referencia_tipo_pr`, `n_ignorados`.

Regressão linear por mínimos quadrados (OLS) de `delta_relativo` sobre `sar`, `linhas_alteradas`, `modulos_prop` e `tipo_pr`. Uma linha por termo (`intercept`, `sar`, `linhas_alteradas`, `modulos_prop` e uma dummy por tipo, como `tipo_pr_fix`). `descartados` lista as variáveis constantes que saíram do modelo. `referencia_tipo_pr` é o tipo usado como referência das dummies. Se a regressão não for estimável (poucas observações, resposta constante, colinearidade perfeita), a tabela fica só com o cabeçalho.

### Gráfico

`graficos/piloto_rq3_sar_delta_relativo.png`: dispersão de SAR por ΔI relativo, com a reta ajustada.

## RQ4: atividade de revisão e ΔI por release

### `analise/piloto_rq4_correlacao.csv`

Colunas: `escopo`, `rho`, `p`, `n`, `n_ignorados`. Spearman entre `sar_medio_periodo` e `delta_i_release`, no geral e por linguagem. Os pares são as releases com os dois valores e cuja release anterior existe nos dados (na prática `R1` a `R5`, 5 pares por repositório, a unidade da decisão D7). `n_ignorados` conta as demais releases (como `R0`).

### `analise/piloto_rq4_regressao.csv`

Colunas: `termo`, `coeficiente`, `erro_padrao`, `p`, `r2`, `n`. OLS de `delta_i_release` sobre `sar_medio_periodo`, com todos os pares.

### Gráfico

`graficos/piloto_rq4_sar_delta_release.png`: dispersão do SAR médio do período por ΔI da release, com a reta ajustada.

## Decisões estatísticas

- **Valores ausentes.** Nenhuma imputação. Cada análise usa só as observações com todos os valores necessários, e a contagem do que ficou de fora vai em `n_ignorados` (e `n` mostra quantos entraram). Estatísticas que não podem ser calculadas ficam como célula vazia, nunca como zero.
- **Limiar de significância.** p menor que 0,05. Só a tendência de Mann-Kendall aplica o limiar no código (coluna `tendencia`). Nas demais tabelas o limiar é uma convenção de leitura.
- **Categoria de referência das dummies.** É o primeiro `tipo_pr` em ordem alfabética entre os presentes nos dados da regressão (coluna `referencia_tipo_pr`). Com `chore`, `feat`, `fix`, `other` e `refactor` presentes, a referência é `chore`. Se o tipo é constante, `tipo_pr` é descartado e a referência fica vazia.
- **Mann-Kendall.** Sem empates, o p é o exato do tau de Kendall. Com empates, usa-se a aproximação normal de Mann-Kendall com correção de empates e de continuidade. O código calcula a tendência com 4 pontos ou mais, mas com 4 pontos o menor p possível já é maior que 0,05, então na prática só se detecta tendência com pelo menos 5 releases com ASI.

## Limitações

1. **OLS com erros padrão clássicos.** A regressão supõe observações independentes. Na RQ3 os PRs vêm agrupados por repositório (3 por repositório) e na RQ4 os pares são 5 por repositório, então as observações de um mesmo repositório não são independentes. Os erros padrão e os valores de p são otimistas (pequenos demais). Não há erros padrão robustos nem agrupados. `linhas_alteradas` tem cauda longa e entra na regressão sem transformação, o que dá peso grande a poucos PRs.
2. **Mann-Kendall com poucos pontos.** Cada repositório tem no máximo 6 pontos. O limite efetivo é 5 pontos (veja acima), e com tão poucos pontos o teste tem pouco poder.
3. **Referência das dummies.** A categoria de referência é definida pela ordem alfabética dos tipos presentes, não por um critério do estudo. Os coeficientes de `tipo_pr` são diferenças em relação a essa categoria, e a referência pode mudar se um tipo deixar de aparecer nos dados.
4. **Precisão dos números.** Os CSVs de `analise/` guardam 6 dígitos significativos. Não use esses arquivos como entrada de novos cálculos que exijam mais precisão.
5. **Escopo.** Os extratores diferem entre linguagens, então as análises de acoplamento (RQ2 a RQ4) devem ser lidas também por linguagem (RQ2 e RQ4 trazem o resumo por linguagem; a regressão da RQ3 e a da RQ4 são gerais).
