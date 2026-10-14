# Análise original, correções e análise final recomendada

Conjunto: 29 repositórios TypeScript. "Original" é a saída do `revarq-analyze` (preservada em
`resultados/pipeline_29_repos/`). A coluna "Correção" diz o que foi verificado ou mudou na interpretação. Nada foi
recoletado e o código do pipeline não foi alterado.

| Item | Original (pipeline) | Verificação ou correção | Final recomendado |
|---|---|---|---|
| SAR por PR | Média dos 4 ranks; confiabilidade 0,13 reprova o G8 | Recomputado (dif. 1·10⁻⁵); α = 0,78; PC1 61%. O 0,13 é do SAR médio por módulo-janela | Manter o SAR; reportar α do PR e o ICC do módulo-janela |
| Residualização | `sar_residual` | Recomputada (dif. 1·10⁻⁶); Spearman 0,86 com o SAR | Manter; descrever o que retira (cultura do repositório e tamanho, 23%) |
| G8 | Aplicado ao SAR geral; reprova | Mede reprodutibilidade da média da unidade; vale para a RQ4; só informa | Indicador da exposição da RQ4; não se aplica à RQ3 |
| Correção por confiabilidade (`efeito_construto`) | 0,14 (RQ3) e 0,11 (RQ4) | Unidade errada na RQ3; dupla correção na RQ4 | **Retirar** da interpretação |
| RQ3 coeficiente | +0,269 [0,059; 0,479]; p = 0,014 | Reproduzido; bootstrap selvagem p = 0,021; sai-um 29/29 com p < 0,05 | Igual; **direção contrária a H3** |
| RQ3 efeito padronizado | 0,050 [0,011; 0,089] "na escala de ρ" | ρ parcial de Spearman 0,076 [0,036; 0,111] | Reportar as duas; ambas < 0,30 |
| RQ3 desfecho | log1p(churn) | 73% zeros; Poisson bruto n.s.; efeito em "mexeu em aresta" | Reportar com a ressalva |
| RQ3 classificação | "associação positiva" | H3 não sustentada (contrária e pequena) | **Respondida com ressalvas** |
| RQ4 coeficiente | +0,069 [−0,027; 0,165]; p = 0,157; `singular` | Misto refeito 0,076; 9 especificações entre −0,02 e +0,10, nenhuma p < 0,05 | Igual; reportar o `singular` |
| RQ4 efeito padronizado | 0,040 [−0,015; 0,095] | MDE observado 0,09 (80%) | Reportar o IC e o MDE; excluir 0,30 |
| RQ4 poder (G10) | MDE 0,50–0,61 ("acima do corte") | n efetivo por repositório é conservador para exposição intrarrepositório | Reportar o MDE por erro padrão (0,05 na RQ3 e 0,09 na RQ4) |
| RQ4 classificação | "nulo" | Sem evidência de associação; exposição pouco reprodutível | **Respondida com ressalvas** |
| 20 / 26 / 29 repositórios | RQ3 p = 0,119 / 0,017 / 0,014 | Cada conjunto recalculado do zero; β padronizado 0,036 / 0,054 / 0,050 | Principal = 29; os outros como sensibilidade |
| Gate G2 (3 repositórios) | Reprovam | Sem efeito na conclusão | Decisão do grupo; manter e declarar |
| Limiar \|ρ\| ≥ 0,30 | Aplicado ao coeficiente padronizado | Definido para ρ(SAR, ΔI); escala e desfecho mudaram | Declarar a mudança; reportar as duas escalas |
