# Texto para o relatório: resultados e discussão das RQ3 e RQ4 (TypeScript)

> Conjunto: 29 repositórios TypeScript. Fonte: `resultados/pipeline_29_repos/` (análise prevista) e
> `resultados/*.csv` (verificações). Os valores entre colchetes são IC de 95%.

## Resultados

### RQ3: atividade de revisão do PR e variação de acoplamento

A análise principal usou 11.241 PRs de 29 repositórios (PRs com ao menos um arquivo de produção e arestas medidas).
O desfecho foi `log1p` do número de arestas de dependência alteradas pelo PR, e a exposição o SAR residual (o SAR sem
o efeito de tamanho, módulos tocados, tipo de PR e repositório). O coeficiente do SAR residual foi **+0,269**
[0,059; 0,479] (erro padrão agrupado por repositório, t com 28 g.l., p = 0,014). Um desvio-padrão a mais de SAR residual
(0,17) associa-se a um aumento de 4,8% em 1 + churn. Em escala padronizada o efeito é 0,050 [0,011; 0,089]; pelo
ρ parcial de Spearman, 0,076 [0,036; 0,111]. O sinal é **oposto** ao previsto por H3 (mais revisão, menos variação
de acoplamento). O intervalo exclui o limiar de relevância do protocolo (|ρ| ≥ 0,30) nas duas escalas.

A associação foi robusta ao tratamento da dependência entre PRs do mesmo repositório (bootstrap selvagem em cluster,
p = 0,021; modelo misto com inclinação aleatória, 0,271 [0,121; 0,420]), à exclusão de cada repositório (as 29 saídas
mantêm p < 0,05, com coeficientes de 0,21 a 0,33) e a valores extremos (sem o 1% maior em linhas: 0,245; resposta limitada
ao percentil 99: 0,279). A inclinação é positiva em 26 de 29 repositórios (heterogeneidade I² = 0,67). Duas ressalvas:
o desfecho tem 73% de zeros e cauda pesada, e a associação aparece na ocorrência de alteração de arestas (coeficiente logístico do SAR
de 0,93, p = 0,0002) e não na quantidade entre os PRs com alteração (0,13, p = 0,42);
com a contagem bruta (Poisson) o efeito não é significativo (razão 1,83, p = 0,15).

**Conclusão: H3 não é sustentada.** Há uma associação positiva e pequena entre atividade de revisão e alteração
estrutural, na direção contrária à hipótese. Ela é compatível com PRs que alteram a estrutura atraindo mais revisão,
e a análise observacional não identifica causa.

### RQ4: atividade média de revisão do módulo e crescimento da fronteira

A análise principal usou 1.891 unidades módulo × janela de 30 dias (≥ 3 PRs; 348 módulos de 29 repositórios), com o
crescimento relativo da fronteira limitado aos percentis 1 e 99 e o SAR encolhido por empirical Bayes. O modelo misto
(intercepto por repositório e por módulo aninhado) deu **+0,069** [−0,027; 0,165], p = 0,157, efeito padronizado 0,040
[−0,015; 0,095], com status `singular` (variâncias dos efeitos aleatórios mal identificadas). Estimativas com OLS
agrupado (0,043; p = 0,45), efeito fixo de módulo (0,058; p = 0,34), efeito fixo de módulo e janela (0,060; p = 0,35),
controles de tamanho da fronteira e de PRs (0,021; p = 0,69) e SAR defasado (0,010; p = 0,88) ficaram entre 0 e +0,06,
nenhuma com p < 0,05. Duas estimativas exploratórias ficam abaixo de 0,05, ambas positivas (portanto contrárias a H4):
a meta-análise das inclinações por repositório, 0,072 [0,008; 0,135] (p = 0,029; 17 de 27 positivas), e o misto do
pipeline com mínimo de 2 PRs por unidade, 0,098 [0,003; 0,192] (p = 0,043; `singular`), que com as mesmas unidades em
OLS agrupado dá 0,025 (p = 0,71). Com mínimo de 5 PRs o misto dá 0,002 (p = 0,97). Entre cerca de 20 verificações,
sem correção de múltiplas comparações, isso não altera a decisão.

O erro padrão observado permite detectar, com 80% de poder, efeitos padronizados a partir de ≈ 0,09; efeitos de
magnitude moderada (0,30) e efeitos negativos acima de ≈ 0,01 em módulo ficam excluídos pelo intervalo.

**Conclusão: H4 não é sustentada.** Não há evidência de que módulos ou períodos com maior atividade média de
revisão cresçam menos em acoplamento; as estimativas pontuais são ≈ 0 ou positivas. Isso não equivale a dizer que a
revisão não importa: a exposição é pouco reprodutível, como mostrado abaixo.

### Confiabilidade da medida

O SAR por PR tem consistência interna α = 0,78, e um primeiro componente que explica 61% da variância dos quatro
ranks. O SAR **médio de um módulo em uma janela** é pouco reprodutível: o split-half dá r = 0,07 (Spearman-Brown
0,13), e a variação atribuível ao módulo-janela é de 5% da variância intrarrepositório (ICC(1) = 0,05). Com cerca de sete
PRs por unidade, a confiabilidade esperada da média é de ≈ 0,28. O critério G8 (r ≥ 0,5) não é atendido para essa
exposição; ele não se aplica ao SAR do PR usado na RQ3.

## Discussão

1. **Direção.** As duas análises apontam para ausência de efeito protetor da atividade de revisão sobre o acoplamento
   no nível do PR e do módulo-janela, e, na RQ3, para uma associação positiva. Uma leitura plausível é que a revisão
   responde à mudança estrutural (PRs que mexem em dependências são mais discutidos) e não que a produza.
2. **Magnitude.** Os efeitos são pequenos (padronizados ≈ 0,04 a 0,05; ρ parcial 0,08) e bem abaixo do limiar de 0,30.
   Mesmo supondo atenuação por ruído de medida, a RQ4 não alcança esse limiar com a medida disponível.
3. **Validade de construto.** O SAR é coerente como índice por PR. A agregação por módulo e mês (RQ4) não é, porque o
   módulo-janela determina só 5% do SAR; resultados negativos nessa agregação são limitados por essa propriedade.
4. **Conjunto de repositórios.** Com 20 repositórios (só P3) o IC da RQ3 inclui zero (β padronizado 0,036); com 26 e 29
   o intervalo exclui zero (0,054 e 0,050). A estimativa é estável e o que muda é a precisão. A exclusão dos três
   repositórios que reprovam no gate G2 não altera a conclusão.

## Limitações

- Estudo observacional em 29 repositórios; sem identificação causal.
- Escopo: PRs com arquivos de produção (59% dos 20.013 PRs nas janelas) e módulos-janelas com ≥ 3 PRs.
- O limiar de 0,30 foi definido para o ρ entre SAR e ΔI; aqui aplica-se a coeficiente padronizado e a ρ parcial
  com churn de arestas como desfecho. A exclusão de 0,30 vale nas duas escalas, mas não são o mesmo estimando.
- O modelo misto da RQ4 é `singular`; o efeito fixo é estável entre estimadores, mas as variâncias não.
- Análises secundárias e de robustez são exploratórias, sem correção de múltiplas comparações.
- Dois repositórios (matrix-js-sdk, vuejs/core) e um da outra máquina (react-native-gesture-handler) reprovam a
  concordância de lista de arquivos do diff local (n pequeno); descartá-los não muda os resultados.
