# Desvios e decisões da coleta TypeScript (faixa 10.001+)

Registro de decisões tomadas durante a coleta, para o grupo aprovar e para constar no relatório.
Data: 2026-10-13. Etapas: seleção (1) e coleta/extração (2 a 10).

## D-A. PRs truncados: excluir da análise e reportar a contagem

- **Fato:** 10 PRs (de ~18 mil coletados) ficaram com `truncado = 1`, isto é, a conexão de arquivos, commits ou
  comentários do GitHub voltou incompleta. Com isso, o controle de qualidade da coleta
  (`collection_qc_failed`, protocolo 7.12) reprova os repositórios que os contêm.
- **Decisão proposta:** manter os PRs no armazenamento (marcados) e **excluí-los das tabelas consolidadas antes
  de `revarq-compute-metrics`**, reportando a contagem por repositório. A regra deve ser **a mesma nas duas
  máquinas** (a do colega e a nossa), para os conjuntos serem comparáveis.
- **Por quê:** 0,05% dos PRs; a lista de arquivos ou comentários desses PRs é incompleta, então as medidas deles
  seriam subestimadas. Recoletar com limite maior não está garantido e custa dias.

| Repositório | PRs truncados | PRs totais |
|---|---|---|
| marigold-ui/marigold | 4 (#2970, #5304, #5638, #5691) | 1.697 |
| vivid-planet/dextinity | 2 (#1411, #2347) | 1.036 |
| smart-village-solutions/smart-village-app-app | 1 (#1068) | 361 |
| source-academy/frontend | 1 (#1363) | 2.093 |
| lablup/backend.ai-webui | 1 (#8626) | 1.488 |
| nuxt/nuxt | 1 (#23296) | 3.302 (descartado, ver D-B) |

## D-B. Repositórios descartados por validação

- **nuxt/nuxt:** a extração de dependências (dependency-cruiser) falha em 2 de 6 janelas de snapshot (W02, W03)
  por erro de análise em um arquivo de template. Descartado pelo gate de validação. Registrado, não é desvio de
  critério.
- **ohif/viewers:** amostra de ΔI vazia (`delta_sample_consistency`) e 3 falhas no `diff_local_gate`. Descartado
  pelo gate de validação.
- **honojs/hono:** as 6 "últimas releases estáveis" são pacotes secundários (`@hono/cloudflare-workers`,
  `@hono/deno`, ...) publicados no mesmo dia (2026-10-08). As janelas de release ficam degeneradas: 0 de 758 PRs
  caem em janela, e a amostra de ΔI fica com 0 de 3 PRs (`delta_sample_consistency`). Não é recuperável sem mudar a
  escolha de releases. Descartado.
- **gitpod-io/gitpod:** as 6 releases são builds diários (`main-gha.34562`...) entre 2026-09-18 e 2026-10-06; só 5
  de 3.306 PRs caem em janela, e a amostra de ΔI fica com 0 de 3 PRs. Descartado.
- **umijs/umi:** 12 PRs com blobs compilados acima de 2 MB não são lidos pelo extrator, e a amostra de ΔI fica
  com 2 de 3 PRs. A decidir (excluir os PRs ou descartar).
- A seleção continua e os substitui para chegar a 25.

## D-F. `diff_local_gate` (G2) em matrix-js-sdk e vuejs/core: mantidos, reavaliar após a consolidação

- **Fato:** a regra G2 reprova um repositório quando a lista do `git diff --name-only` coincide com a de
  `pr_arquivos` em menos de 90% dos PRs sorteados. `matrix-org/matrix-js-sdk`: 8/9 (0,889). `vuejs/core`: 2/3
  (0,667).
- **Causa (investigada):** um PR em cada repositório.
  - `matrix-js-sdk` #3160: a API lista 2 arquivos, mas o commit de merge só altera o `spec`; a mudança em
    `src/models/poll.ts` já estava na base por outro caminho.
  - `vuejs/core` #8062: PR de 20 arquivos integrado por rebase; o `merge_commit_sha` é só o último commit (2
    arquivos), e o método de merge fica `unknown`.
  - Nos 12 PRs sorteados dos dois repositórios, a concordância de arestas é 1,0 em 11 e 0,992 no outro. A
    divergência é só na lista de arquivos.
- **Por que não é defeito:** com n = 3 e n = 9, um único PR decide o resultado.
- **Correção (2026-10-14):** a versão anterior deste texto dizia que o sorteio é global e que o n por repositório
  mudaria ao refazer o `validate-diff-local` na base consolidada. Isso está errado: o sorteio (100 PRs por
  linguagem, estratificado por janela fixa e faixa de tamanho) é feito **por integrante**, e `revarq-validate`
  valida os arquivos de um integrante. Refazer na base combinada não aumenta o n por repositório.
- **Estado após a consolidação:** reprovam a G2 `matrix-js-sdk` (0,889), `vuejs/core` (0,667) e, do colega,
  `react-native-gesture-handler` (0,750, 3/4). Os três têm n pequeno. Ver a sensibilidade em D-I.
- **Decisão pendente do grupo:** manter como gate (e excluir os três) ou reportar a concordância por repositório
  e manter. Como D-I mostra que o resultado não depende dessa escolha, a recomendação é manter os três e
  declarar a limitação.
- **Limitação a citar no relatório:** PRs integrados por rebase (`metodo_de_merge = unknown`) têm o commit de
  merge cobrindo só parte do PR, o que afeta o ΔI deles. A proporção é de 2% a 36% por repositório (30% no
  `vuejs/core`, 29% no `fabric.js`, 28% no `io-backend`), então vale para a amostra inteira.

## D-C. Candidatos não avaliáveis (INDISPONIVEL)

Candidatos que a API do GitHub não permitiu avaliar. Ficam fora do funil, registrados em
`candidatos_rejeitados` com `criterio = INDISPONIVEL`:

| Candidato | Motivo |
|---|---|
| bibliothecadao/eternum | HTTP 502 persistente |
| dust-tt/dust | HTTP 502 persistente |
| googleapis/google-cloud-node | HTTP 504 persistente |

**Alinhado com o colega (2026-10-13):** os dois lados tratam erro transitório ou persistente do GitHub da mesma
forma: marcam o candidato como não avaliável e seguem para o próximo, sem abortar a execução. Aqui o rótulo é
`INDISPONIVEL` (tabela `candidatos_rejeitados`); no lado dele é `UNAVAILABLE`. Na consolidação o rótulo é
normalizado para um só nome, e a lista de candidatos indisponíveis dos dois lados vai para o relatório. Na entrega
de 2026-10-13 a base dele registra 1 candidato nessa situação: `bitgo/bitgojs` (HTTP 502 persistente).
| kilcekru/dcc | repositório não existe mais |
| find-xposed-magisk/cloudflare_temp_email | repositório não existe mais |

## D-D. Contornos técnicos (não alteram critérios)

- **`devEngines` do package.json:** o `matrix-org/matrix-js-sdk` exige `pnpm` em `devEngines` e o npm 11 recusa
  (`EBADDEVENGINES`). Um wrapper de `npx` remove a chave só durante a chamada e restaura o arquivo. Não afeta
  dados.
- **tsconfig sem arquivos (TS18003) e caminho de arquivo duplicado em `collect-prs`:** correções aplicadas
  apenas na cópia de trabalho do pipeline desta máquina (ver relatórios de teste).
- **Limiares unificados com o colega:** retenção de estrutura 0,40; D2 variante A; demais limiares iguais aos do
  `ts_ajuda`.

## D-E. Seleção encerrada em 22 aceitos (meta original: 25)

- A seleção desta máquina foi encerrada manualmente em 2026-10-13T14:50Z com 22 aceitos e 3.574 candidatos
  avaliados (de 10.238 na lista), por falta de tempo. A configuração previa 25. O roster usa os N primeiros do
  percurso, então parar antes é compatível com o desenho. Os 22 aceitos incluem o nuxt, descartado na validação (D-B).
- Houve 2h30 sem novo aceito antes da parada (taxa de aceitação de ~0,5%).
- O colega terminou com 13 titulares e 7 rejeitados, em 4.598 candidatos avaliados (meta original 25).

## D-G. Repositórios presentes nas duas bases (P1 e P3)

- **Fato:** `keplergl/kepler.gl`, `ohif/viewers`, `react-native-community/cli` e `vueuse/vueuse` são titulares nas
  duas bases. Os dados coincidem (mesmo número de PRs, releases e módulos). A divisão "colega nas posições
  1–10.000 do percurso, esta máquina de 10.001 em diante" não se refletiu nos dados.
- **Tratamento:** o consolidador aborta com chave repetida. Para a rodada combinada, a cópia do P1 desses
  repositórios é removida e fica a do P3, que tem mais PRs no sorteio do diff-local. O `ohif` é descartado de
  qualquer forma (D-B).
- **Pendência:** o colega confirmar quais posições do percurso ele cobriu, para o relatório descrever a
  partição real.

## D-H. `min_window_prs` diferente entre as máquinas

- **Fato:** A3 exige um mínimo de PRs integrados na janela de estudo. O valor foi 50 no P1, 104 no P3 e é 300 no
  `revarq.toml` do repositório.
- **Efeito:** nenhum no conjunto aceito do colega: os 9 repositórios exclusivos dele têm de 327 a 2.524 PRs na
  janela. Do lado do P3, três repositórios têm menos de 300 e só entram por causa do 104:
  `pagopa/io-backend` (194), `temporalio/sdk-typescript` (244) e `terascope/teraslice` (297).
- **A citar no relatório:** o limiar efetivo difere entre as máquinas; três repositórios do P3 dependem do 104.

## D-I. Rodada combinada provisória (P1 + P3, 2026-10-14)

- **Conjunto:** P3 com os 5 descartes (nuxt, ohif, hono, gitpod, umi) e os 10 PRs truncados excluídos (D-A) mais
  os 9 repositórios exclusivos do P1 (sem PRs truncados, 0 de 13 em `qc_coleta`): 29 repositórios.
- **Validação:** `revarq-validate` roda por integrante. Não foi refeita na base combinada. Falhas conhecidas:
  G2 em matrix-js-sdk, vuejs/core e gesture-handler (D-F).
- **Sensibilidade ao gate G2:**

| Conjunto | Repos | RQ3 SAR residual (p) | RQ4 SAR encolhido (p) |
|---|---|---|---|
| 29 repositórios | 29 | +0,269 (0,014) | +0,069 (0,16), singular |
| sem os 3 que reprovam G2 | 26 | +0,303 (0,017) | +0,059 (0,25), singular |

- **Leitura:** a conclusão qualitativa da RQ3 e da RQ4 não muda com a exclusão. O modelo misto da RQ4 aparece como
  `singular` (variância dos efeitos aleatórios na fronteira), a reportar como está.
- **Status:** provisório. Os valores finais dependem das decisões abertas (umi, G2, D-A no lado do colega).

## Pendências

- Aprovação do grupo para D-A (e envio da mesma regra ao colega; a base dele tem 0 PRs truncados).
- Filtro D-A aplicado só no script `rodar_limpo.sh` (rodada provisória); falta formalizá-lo no fluxo final.
- Decidir `umi` (12 PRs com blobs > 2 MB) e o tratamento da G2 (D-F).
- Confirmar com o colega as posições do percurso (D-G) e o `min_window_prs` (D-H).
- Revogar todos os tokens expostos ao final da coleta.
