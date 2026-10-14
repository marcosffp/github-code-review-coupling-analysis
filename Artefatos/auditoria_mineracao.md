# Auditoria da mineração v2: funil, tempo e validade para as RQs

Auditoria **somente de leitura**, com os números fixados no instantâneo de **2026-10-12 19:10Z (613 candidatos avaliados)**, feita sobre a coleta que estava em execução (branch `coleta`, `dados_coleta_v2/`). Nada foi alterado: nem código, nem configuração, nem banco, nem checkpoints. A coleta não foi interrompida.

Convenção: **[F]** fato medido ou lido no código/dados; **[H]** hipótese; **[D]** desconhecido. Quando um número vem de uma amostra pequena, o texto diz o tamanho.

Fontes: `dados_coleta_v2/revarq_P1.sqlite` (tabelas `selecao_candidatos`, `candidatos_funil`, `candidatos_estrutura`, `candidatos_rejeitados`, `progresso`), `dados_coleta_v2/logs/execucao_P1.log`, `dados_coleta_v2/revarq_2026-10-12.sqlite` (lista de candidatos), `Codigo/revarq.toml`, o código em `Codigo/src/revarq`, `Codigo/docs/etapas.md`, `Codigo/docs/analise.md`, `Artefatos/plano_piloto.md`, `Artefatos/respostas_rqs.md` e os CSVs do piloto em `dados/`.

---

## 1. Resumo executivo

1. **[F] A mineração v2 hoje aceita 2 de 613 candidatos avaliados (0,33%), ambos TypeScript.** Python não foi avaliado (o percurso só chega nele depois que o TypeScript atinge a meta).
2. **[F] A configuração em uso já é uma versão afrouxada do protocolo.** Com os limiares padrão do protocolo (os do código, `funnel_thresholds.py` e `structure_thresholds.py`), a simulação sobre os dados gravados dá **0 aceitos** em 613 (2 chegariam ao gate, nenhum o passa). Com a configuração atual, 2. Os dois aceitos só existem porque os limiares foram relaxados. Isso precisa constar como desvio do protocolo.
3. **[F] Três falhas minhas ou de configuração distorcem o funil e foram achadas na auditoria:**
   - U5 (disjunção do piloto) **não está ativo**: `excluded_repos_file` aponta para um arquivo vazio. 27 dos 46 repositórios do piloto estão na lista de candidatos.
   - O fallback do tsconfig (commit `958a2b3`) falha com `TS18003` quando o `tsconfig` do repo depende do `include` herdado. O erro técnico foi gravado como reprovação de estrutura (1 repo).
   - 4 de 16 repositórios no gate têm `module_count = 0` por regra de definição de módulo (D2), não por estrutura real.
4. **[F] O custo está concentrado em poucos repositórios.** 71% do tempo de worker (medido) vai para 34 repos que baixaram PRs e depois foram reprovados no A4 ou na estrutura. Os 573 que saem cedo consomem 17%.
5. **[F] A cota da API é o teto de vazão.** Em 138 min de janela medida, 71 min (51%) foram pausas de mais de 5 min.
6. **[F] Nenhuma etapa depois da seleção (2 a 11 e a medição nova) rodou contra dados reais.** A documentação do projeto diz isso (`mudancas_da_coleta.md`, linha 5) e a auditoria confirma: não há tabela `pr_dados`, `snapshots`, `modulos` nem `pr_arestas` no banco. Hoje há **0 repositórios com dados válidos para qualquer RQ na v2**.
7. **[F] O piloto dá evidência direta para um limiar:** repositórios com 5 a 8 módulos tiveram ΔI diferente de zero em **13%** das releases, contra **67%** nos de 30 ou mais. O `min_modules` da configuração atual (5) é mais baixo que o do protocolo (8).

**Recomendação central:** não afrouxar mais critérios de sinal. As melhorias com base mais sólida são (a) tornar o U5 efetivo, (b) corrigir o fallback do tsconfig e classificar falha técnica como inconclusiva, (c) validar a consulta leve em repositórios grandes, e (d) decidir, no desenho, se repositórios que só falham na estrutura entram numa camada própria para a RQ1.

---

## 2. Diagnóstico do funil

### 2.1 Reconstrução (613 avaliados, 2026-10-12 19:10Z)

A ordem real vem de `funnel_criteria()` em `application/selection/funnel_criteria.py:33`. A avaliação para no primeiro critério que falha (`CriteriaEvaluator.evaluate`, `domain/criteria/criteria_evaluator.py:40`), então os critérios posteriores **não foram calculados** para quem reprovou antes.

| Critério | Regra (config atual) | Implementação | Entraram | Reprovaram | Passaram |
|---|---|---|---|---|---|
| U5 | não é repo do piloto | `funnel_universe.py:86` | 613 | 0 | 613 |
| U2 | não é fork/derivado | `funnel_universe.py:42` | 613 | 0 | 613 |
| U1 | linguagem primária ≥ 0,60 | `funnel_universe.py:24` | 613 | 75 | 538 |
| U3 | sem palavras de lista/docs | `funnel_universe.py:57` | 538 | 37 | 501 |
| U4 | licença aberta | `funnel_universe.py:73` | 501 | 78 | 423 |
| U6 | vendorizado ≤ 0,50 | `funnel_universe.py:100` | 423 | 0 | 423 |
| A1 | histórico ≥ 24 meses | `funnel_activity.py` | 423 | 0 | 423 |
| A2 | commit nos últimos 12 meses | `funnel_activity.py:36` | 423 | 38 | 385 |
| **A3** | 300 a 12.000 PRs na janela de 24 meses | `funnel_activity.py:50` | 385 | **345** | 40 |
| **A4** | mediana de revisados/janela ≥ 8 e janelas < 5 em ≤ 25% | `funnel_activity.py:69` | 40 | **20** | 20 |
| R1 | revisados ≥ 0,40 dos PRs de autor humano | `funnel_review.py:16` | 20 | 0 | 20 |
| R2 | bots < 0,40 | `funnel_review.py` | 20 | 1 | 19 |
| R3 | commits sem PR < 0,50 | `funnel_review.py` | 19 | 0 | 19 |
| R4 | inline entre 0,10 e 0,95 dos revisados | `funnel_review.py` | 19 | 2 | 17 |
| M1 | merge ou squash ≥ 0,60 | `funnel_merge.py:11` | 17 | 1 | 16 |
| **estrutura** | módulos 5 a 100, maior ≤ 0,60, cruzam ≥ 0,10, retidos ≥ 0,60, não resolvidos ≤ 0,5, diff ≥ 0,80 | `structure_criterion.py:26` | 16 | **14** | **2** |

[F] Fonte: `selecao_candidatos.criterio_reprovado` e `candidatos_funil`.

### 2.2 Erros técnicos e inconclusivos

| Verificação | Resultado | Fonte |
|---|---|---|
| Unidades com status diferente de `ok` | **0** de 613 | `progresso` |
| Linhas `FAILURE` nas execuções com o código corrigido (após 16:30Z) | **0** | `execucao_P1.log` |
| Candidatos com código terminal (indisponível/erro de dado) | **0** | `selecao_candidatos` |
| Extração falhou no gate | **1** (`hiero-ledger__hiero-json-rpc-relay`, `TS18003`) | `candidatos_estrutura` |
| Linhas `FAILURE` históricas (execução com a query de complemento quebrada) | 106.632, **todas anteriores à correção**, vereditos apagados | log |

[F] **O único erro técnico atual foi tratado como reprovação.** O erro vem do fallback do tsconfig que eu introduzi (`dependency_cruiser_extractor.py:86`, `_run_without_extends`): ao remover o `extends`, o `tsconfig.revarq.json` fica sem `include` e o TypeScript recusa com `TS18003`. O candidato aparece como `estrutura` com valor vazio em `candidatos_rejeitados`. Não é prova de que o repositório é inadequado.

### 2.3 Classificação dos 588 reprovados (pedido da seção 2 do enunciado)

| Grupo | Repos | Detalhe |
|---|---|---|
| 1. Incompatíveis com o protocolo | 597 | U1 75, U3 37, U4 78, A2 38, A3 345, A4 20, R2 1, R4 2, M1 1. São reprovações de critério (no A4, 9 de 20 têm menos de 35% de PRs revisados). |
| 2. Falha técnica / API | **1** | `hiero-json-rpc-relay` (TS18003, causada por mim). |
| 3. Passam o funil de PRs mas reprovam só na estrutura | **13** | Passaram do A3 até o M1 e reprovaram na estrutura com medida válida (o 14º, `hiero`, é falha técnica). Têm dados válidos de revisão (RQ1), não de estrutura (RQ2 a RQ4). |
| 4. Descartados por regra possivelmente flexibilizável | A4 (2), retidos (1), definição de módulo (3, sem o repo sem código) | Seção 5; sobrepõe o grupo 3. |
| 5. Indeterminados | os 345 de A3 e os 20 de A4 para os critérios posteriores | O curto-circuito não calculou R1 a M1 nem estrutura para eles. |

### 2.4 O gate de estrutura em detalhe (16 candidatos)

| Repo | Módulos | Maior módulo | Arestas entre módulos | Retidos | Motivo gravado |
|---|---|---|---|---|---|
| react-native-community/cli | 14 | 0,16 | 0,27 | 0,71 | **aceito** |
| azure/cosmos-explorer | 20 | 0,55 | 0,57 | 1,00 | **aceito** |
| bluesky-social/social-app | 11 | 0,28 | 0,68 | 0,45 | retidos < 0,60 |
| boltzexchange/boltz-web-app | 10 | 0,34 | 0,83 | 0,10 | retidos < 0,60 |
| ohcnetwork/care_fe | 13 | 0,603 | 0,61 | 0,31 | maior módulo > 0,60 e retidos < 0,60 |
| realm/realm-js | 14 | 0,57 | 0,03 | 0,79 | cruzam < 0,10 |
| pixijs/pixijs | 23 | 0,35 | 0,40 | 0,00 | retidos < 0,60 |
| matter-js/matter.js | 19 | 0,28 | 0,24 | 0,00 | retidos < 0,60 |
| nervosnetwork/neuron | 2 | 0,56 | 0,00 | 1,00 | módulos < 5 |
| yorkie-team/yorkie-js-sdk | 3 | 0,78 | 0,03 | 0,00 | módulos < 5 |
| bitrise-io/bitrise-workflow-editor | 0 | | | | módulos = 0 |
| compiler-explorer/compiler-explorer | 0 | | | | módulos = 0 |
| googlecloudplatform/monitoring-dashboard-samples | 0 | | | | módulos = 0 (repo de exemplos JSON, sem código) |
| rocketchat/rocket.chat.reactnative | 0 | | | | módulos = 0 |
| the-via/keyboards | 1 | 1,00 | 0,00 | | módulos < 5 |
| hiero-ledger/hiero-json-rpc-relay | | | | | **falha técnica (TS18003)** |

[F] `retained_share = 0,00` em `pixijs` e `matter.js` **não é defeito de medição**: conferi as listas de arquivos nos dois snapshots. O `pixijs` migrou de `bundles/` e `packages/` para `src/` em 2024; o `matter.js` passou de `src/` para `packages/*`. É restruturação real.

[F] `module_count = 0` vem da regra D2 de TypeScript implementada em `adapters/modules/ts_frozen_layout.py:20` (`TsFrozenLayout.build`): pacotes de workspace, ou pastas de primeiro nível de `src/`; sem nenhum dos dois, **zero módulos**. `bitrise` guarda o código em `source/javascripts/`, `compiler-explorer` em `lib/`.

---

## 3. Principais causas da baixa aceitação

| # | Causa | Evidência | Natureza |
|---|---|---|---|
| 1 | O universo é majoritariamente pequeno: A3 elimina 345 de 385 (90% dos que chegam ao A3) | A3 aceita ≥ 300 PRs em 24 meses | [F] critério do protocolo, já relaxado de 1.000 |
| 2 | Falta de revisão real ou atividade irregular: A4 elimina 20 de 40 (50%) | 9 dos 20 têm < 35% de PRs revisados; 11 têm atividade concentrada em poucos meses | [F] |
| 3 | O gate elimina 14 de 16 (88%; 13 por critério, 1 falha técnica), em repos com revisão saudável | tabela 2.4 | [F] |
| 4 | Definição de módulo TypeScript estreita (workspace ou `src/`) | 4 de 16 com 0 módulos, mais 3 com 1 a 3 | [F] regra D2 |
| 5 | Retenção estrutural em 24 meses | 6 repos com retidos ≤ 0,45 (0,45; 0,31; 0,10; 0,00 ×3); valores observados ≥ 0,71 ou ≤ 0,45 | [F] n = 16 |
| 6 | Pré-viés de popularidade na lista | A3 passa 1,3% (< 100 estrelas) contra 13,3% (≥ 3.000), em 543 avaliados | [F] snapshot de 543 |

[H] Python deve ter distribuição própria (ASI médio 0,55 no piloto contra 0,62 em TS). **Não há nenhum dado v2 de Python.** [D]

---

## 4. Principais causas da lentidão

### 4.1 Tempo medido (log, execuções corrigidas após 16:30Z, 613 repositórios distintos, 151 min de worker)

| Desfecho | Repos | Mediana (s) | Soma (min) | % do tempo |
|---|---|---|---|---|
| reprovou na estrutura | 14 | 200 | 54,1 | 35,9% |
| reprovou no A4 | 20 | 103 | 52,3 | 34,6% |
| reprovou no A3 | 345 | 1,2 | 23,0 | 15,2% |
| R4, R2, M1 | 4 | 113 a 259 | 13,6 | 9,0% |
| aceitos | 2 | 138 | 4,6 | 3,0% |
| U1, U3, U4, A2 | 228 | 0,9 | 3,4 | 2,2% |

[F] Última execução de cada repo; o tempo inclui esperas por cota. Os repositórios que baixaram PRs tiveram cerca de 4 PRs/s de mediana (inclui clone e extração).

### 4.2 Esperas

[F] Entre as conclusões do log, houve **6 pausas maiores que 5 minutos, somando 71 min dos 138 min** da janela (51%). A mais longa: 32 min (17:15Z). As cotas observadas nos momentos de pausa estavam abaixo do piso de 100 pontos.

[F] O limite é por usuário, não por token: dois tokens da mesma conta dividem a cota. Isso causou uma parada de 27 minutos antes de os tokens serem separados por conta.

### 4.3 Custo por PR, medido em consultas isoladas

| Consulta | Pontos por PR | Observação |
|---|---|---|
| Atual (completa, 25 por página) | 0,60 | 15 pontos por 25 PRs, 1 repo |
| Leve (só o que o funil mede), `first` 20/10, 100 por página | 0,25 | 25 pontos por 100 PRs; medido |
| Leve com `first` 10/5 | 0,15 | 6% dos PRs truncam; mais requisições de complemento |

[F] A consulta leve foi **comparada lado a lado em 9 execuções** (8 repos distintos, de 190 a 480 PRs): conjunto de PRs, 13 medidas do funil e 20 PRs do piloto idênticos. [D] **Não foi validada** em repositórios com milhares de PRs ou muitos PRs grandes. Nove casos não provam equivalência universal. A consulta leve **não está no código em uso** (revertida a pedido).

### 4.4 Outras fontes de custo

| Item | Estado |
|---|---|
| Clone + checkout do último snapshot | [F] 2 a 27 s (3 repos medidos); layout 0 s |
| Extração dependency-cruiser | [F] 1,3 a 4,3 s por commit (15 repos) |
| Contagem de intervalos de busca (A3) | [F] ~4 s por repo em média, máx. 321 s |
| Reaproveitamento do cache pela etapa 4 | [D] A etapa 4 usa `collection_intervals(span, grid)` (`collect_pull_requests.py:191`), que une releases e grade; só reaproveita se o intervalo coincidir com o da seleção. Não verificado. |
| Gravação de checkpoints (SQLite) | [D] Não medido separadamente. |
| Processamento serial | [F] O lote de candidatos espera o mais lento (`ShuffledWalk._walk`, `shuffled_walk.py:133`); um repo de 20 min mantém 3 workers ociosos no fim do lote. Efeito não quantificado. |

---

## 5. Matriz de filtros atuais versus flexibilizações possíveis

Limiares atuais (`Codigo/revarq.toml`) contra os padrões do protocolo no código:

| Parâmetro | Padrão do protocolo | Em uso | Marcado [calibrar] |
|---|---|---|---|
| `min_history_months` | 36 | 24 | não |
| `max_inactive_months` | 6 | 12 | não |
| `min_window_prs` / `max_window_prs` | 1.000 / 8.000 | 300 / 12.000 | não |
| `min_median_reviewed_per_window` | 20 | 8 | **sim** |
| `low_window_prs` / `max_low_window_fraction` | 8 / 0,10 | 5 / 0,25 | **sim** |
| `min_human_review_ratio` | 0,60 | 0,40 | não |
| `max_bot_ratio` | 0,20 | 0,40 | não |
| `max_commits_without_pr_ratio` | 0,30 | 0,50 | **sim** |
| `min_inline_ratio` / `max_inline_ratio` | 0,20 / 0,80 | 0,10 / 0,95 | **sim** |
| `min_conforming_merge_ratio` | 0,80 | 0,60 | não |
| `min_modules` / `max_modules` | 8 / 60 | 5 / 100 | não |
| `max_module_share` | 0,40 | 0,60 | não |
| `min_cross_edge_share` | 0,20 | 0,10 | **sim** |
| `min_retained_share` | 0,80 | 0,60 | não |
| `max_unresolved_ratio` | 0,30 | 0,50 | não |
| `max_extraction_seconds` | 60 | 120 | não |
| `min_diff_agreement` | 0,90 | 0,80 | não |

[F] 12 dos 17 parâmetros afrouxados **não** são marcados [calibrar] no protocolo (Plano 12, `docs/superpowers/plans/2026-10-08-plan-12-selecao.md`, linhas 16 a 19).

### 5.1 Candidatas a flexibilização, com evidência

| Regra | Evidência | Proposta | Recuperação | Tipo |
|---|---|---|---|---|
| **A4: janelas fracas ≤ 0,25** | `asyncapi/studio` (mediana 12,5; 29% de janelas fracas) e `awslabs/generative-ai-cdk-constructs` (30,5; 33%) têm 100% de PRs revisados e passam R1 a M1 com os números gravados | 0,25 para 0,35 | **+2 até o gate (comprovado até M1); gate desconhecido** | possível flexibilização |
| **A4: mediana ≥ 8** | `jupytercad` (mediana 6,0; 38%; passa R/M) | 8 para 6 (com fração 0,40) | +1 potencial | não recomendado isolado |
| **Estrutura: retidos ≥ 0,60** | valores bimodais; `social-app` (0,45) passa os demais critérios do gate | 0,60 para 0,40 | **+1 comprovado no gate** | possível flexibilização |
| **Estrutura: definição de módulo TS** | `compiler-explorer` (heurística `lib/*`: 17 módulos, 15 retidos) e `bitrise` (`source/javascripts/*`) | raiz de código além de `src/` | +2 a +3 **potencial** (arestas entre módulos não medidas) | possível flexibilização (altera D2) |
| **Estrutura: cruzam ≥ 0,10** | `realm-js` tem 0,027 | 0,10 para 0,02 | +1 (acoplamento quase nulo) | **não recomendado** |
| **A3: ≥ 300 PRs** | (543 avaliados) 250: +3; 200: +17; 150: +32; 100: +50 repos passariam | — | potencial; A4 reprova a maioria (a mediana ≥ 8 pede ~190 PRs revisados) | **não recomendado** |
| **U1, U3, U4, A2** | (543 avaliados) U1 a 0,55: +22; A2 a 24 meses: +16; U4 (licença): 71 reprovados | — | ganho esperado ≈ 0,1 a 0,3 aceito por 543 avaliados | **não recomendado** (custam ~1 s) |
| **U5 efetivo** | 27 repos do piloto na lista | `excluded_repos_file = ../Artefatos/repos_antigos.csv` | remove 27 candidatos (0,05% da lista) | **correção**, não flexibilização |

[F] Sensibilidade A4 (40 repos que baixaram PRs; mediana mínima × fração máxima; passam A4 e R1 a M1):

| | fração ≤ 0,25 | ≤ 0,35 | ≤ 0,50 |
|---|---|---|---|
| mediana ≥ 8 | 16 | 18 | 18 |
| mediana ≥ 6 | 16 | 18 | 19 |

[F] Conferência com os padrões do protocolo: dos 613, 7 têm ≥ 1.000 PRs; 2 passariam até o M1 (A4 aproximado, otimista); **0 passam o gate**.

---

## 6. Análise de validade por RQ

Dados necessários a partir de `Codigo/docs/analise.md` (população e modelos) e `etapas.md` (etapas 4 a 11).

| RQ | Dados necessários | Mínimos de validade | Repos com dados válidos agora | Recuperáveis | Ausente / a verificar |
|---|---|---|---|---|---|
| **RQ1** (distribuição da revisão) | Censo de PRs, reviews, comentários, `n_arquivos_producao`, SAR por ranks | Sem estrutura de módulos; população = PRs de titulares com ≥ 1 arquivo de produção | **0** nas tabelas (etapa 4 não rodou). Censo em cache `brutos/` para 40 repos [F] | **13** reprovados só na estrutura passaram R1 a M1 [F] | Tabelas `pr_dados`, `metricas_pr_sar`; semântica do cache vs etapa 4 [D] |
| **RQ2** (arestas entre módulos ao longo do tempo) | 24 snapshots, layout congelado, `arestas_snapshot`, `modulo_janela` | Módulos presentes nas janelas; `retained_share` garante cobertura | **0** (medidos só 2 snapshots por repo no gate) | Repos que falham só no retido ou na definição de módulo | Tudo da medição nova [D] |
| **RQ3** (SAR × arestas por PR) | `pr_arestas` com `status = ok`, `sar_residual`, controles (`n_modulos`, linhas, arquivos, tipo) | ≥ 2 PRs por repo; mais de 1 cluster; `n_modulos` varia | **0** | idem RQ2 | Variação da resposta; poder (G10) [D] |
| **RQ4** (SAR × crescimento da fronteira por módulo × janela) | `modulo_janela`, `n_prs ≥ 3` por unidade, crescimento limitado a p1/p99 | ≥ 2 grupos; confiabilidade split-half do SAR (G8) | **0** | idem RQ2 | G8, G10 e os cortes [calibrar] sem dado real |

### 6.1 Evidência do piloto sobre variabilidade da resposta

[F] Piloto (`dados/metricas/metricas_release_consolidado.csv`, 45 repos com ΔI por release, 225 releases):

| Módulos do repo | Repos | Com ao menos uma release ΔI ≠ 0 | Releases | Releases com ΔI ≠ 0 |
|---|---|---|---|---|
| 5 a 7 | 6 | 2 (33%) | 30 | 4 (13%) |
| 8 a 14 | 7 | 5 (71%) | 35 | 9 (26%) |
| 15 a 29 | 12 | 10 (83%) | 60 | 22 (37%) |
| 30 ou mais | 20 | 17 (85%) | 100 | 67 (67%) |

Nenhum repositório do piloto tem menos de 7 módulos. Esse é o fundamento empírico (no piloto, para ΔI) dos limiares `min_modules` e `min_cross_edge_share`. [H] A resposta da v2 (fronteira entre módulos por janela) é diferente de ΔI, mas depende da mesma estrutura.

### 6.2 Viés de seleção

- [F] O funil favorece repositórios ativos, bem revisados, com licença aberta e com `src/` ou workspace.
- [F] Repositórios que reestruturaram o código em 24 meses caem no `retained_share`.
- [F] A taxa de passagem do A3 sobe com as estrelas (1,3% abaixo de 100; 13,3% acima de 3.000, em 543 avaliados).
- [H] Aumentar a amostra afrouxando só cobertura (definição de módulo, janelas calmas, retenção) pouco altera a comparabilidade entre grupos; afrouxar sinal (módulos, arestas entre módulos) reintroduz o problema do piloto.

---

## 7. Comparação retrospectiva dos filtros

Todas as simulações usam apenas os registros locais (nenhuma chamada nova de API). Distinção:

- **Recuperação comprovada**: o repositório passa **todos** os critérios que foram calculados para ele (incluindo o gate, quando foi medido).
- **Recuperação potencial**: passa o critério alterado, mas critérios posteriores não foram calculados (curto-circuito).

| Alternativa | Original | Alternativa | Comprovada | Potencial |
|---|---|---|---|---|
| Padrões do protocolo | 2 | 0 | n/a | n/a |
| A4 fração 0,35 | 2 | 2 + 2 | 0 | **2** (gate desconhecido) |
| Retidos 0,40 | 2 | 2 + 1 | **1** (`social-app`) | 0 |
| Definição de módulo (fallback `lib/`, `source/`) | 2 | 2 + (2 a 3) | 0 | **2 a 3** |
| Fallback TS18003 em cadeia | 2 | 2 + 1 | 0 | **1** |
| Combinação de A4 0,35 e retidos 0,40 | 2 | 3 a 5 | 1 | até 2 |

[D] Nenhuma dessas alternativas foi testada ponta a ponta. Os 2 aceitos não passaram ainda pelas etapas 2 a 11.

---

## 8. Recomendações priorizadas

### 8.1 Seguras para otimização (não alteram critérios científicos)

| # | Ação | Equivalência | Ganho | Custo / risco |
|---|---|---|---|---|
| S1 | **Tornar o U5 efetivo** (`excluded_repos_file` apontando para `Artefatos/repos_antigos.csv`) | Restaura a regra do protocolo | Validade (disjunção do piloto) | Muda a ordem do percurso, porque a lista passa a ter 27 entradas a menos; vereditos gravados continuam valendo (chave por repo). |
| S2 | **Fallback do tsconfig em cadeia**: com `--ts-config`, depois cópia sem `extends`, depois sem `--ts-config`; e `TS18003` não vira reprovação | Não muda critérios; elimina falso negativo técnico | +1 candidato inconclusivo hoje | Baixo. Teste unitário e 1 repo real. |
| S3 | **Registrar falha de extração como inconclusiva**, com código próprio, e não como reprovação de estrutura | Muda a classificação do registro, não o critério | Rastreabilidade (seção 2 do enunciado) | Baixo; toca `candidate_structure.py:50` e o esquema de rejeições. |
| S4 | **Consulta leve do funil** (equivalência em 9 execuções, não universal) | Medidas idênticas nos casos testados | Pontos ÷2,4; tempo por repo ÷2 a ÷3 (medido em amostra) | **Médio.** Exige validação em repos grandes antes de ligar. Fica condicionada. |

### 8.2 Possíveis flexibilizações (exigem validação e autorização do grupo)

| # | Mudança | Recuperação | RQs | Risco |
|---|---|---|---|---|
| F1 | A4: janelas fracas 0,25 para 0,35 | +2 potencial | todas | baixo; tolera meses calmos |
| F2 | Retidos 0,60 para 0,40 | +1 comprovado | RQ2, RQ4 | menos cobertura de módulos nas janelas iniciais |
| F3 | **Camada por RQ**: manter repos que só falham na estrutura como elegíveis à RQ1 | +13 para RQ1 | RQ1 | exige novo status no código e na análise (hoje só `titular`); SAR por ranks é ajustado sobre a população inteira |
| F4 | Definição de módulo TS com raiz de código além de `src/` | +2 a +3 potencial | RQ2 a RQ4 | altera D2; precisa ser registrada no protocolo |

### 8.3 Não recomendadas

| # | Mudança | Por quê |
|---|---|---|
| N1 | Reduzir `min_modules` abaixo de 5, ou `min_cross_edge_share` abaixo de 0,10 | Piloto: 13% das releases variam com 5 a 7 módulos. Reintroduz a resposta degenerada. |
| N2 | Baixar o A3 abaixo de 300 | O A4 reprova a maioria; ganho potencial pequeno. |
| N3 | Pré-filtro do A4 por `review:none comments:0` | **Medido como não sólido:** 51 violações em 648 janelas (14 de 27 repos) |
| N4 | Relaxar licença, nome/tópicos, linguagem primária ou inatividade | Custam ~1 s e quase não recuperam repositórios; só enfraquecem o universo. |
| N5 | Aceitar o A4 por amostra de PRs sem validação estatística | Muda a regra de decisão; não foi testado. |

---

## 9. Plano de validação antes de qualquer alteração

| Alteração | Testes | Estimativa de tempo [estimativa, não medida] |
|---|---|---|
| S1 (U5) | `load_excluded_repos` com o arquivo; teste unitário de lista; conferir que `tradingview__lightweight-charts` e os 27 saem | 0,5 h |
| S2/S3 (tsconfig e classificação) | Teste unitário com fake runner (três níveis); reproduzir em `hiero-json-rpc-relay` já em `work/` | 1 a 2 h |
| S4 (consulta leve) | Comparação lado a lado em ≥ 3 repos com > 2.000 PRs e PRs com > 100 arquivos; comparar `FunnelMeasures` e piloto campo a campo | 2 a 4 h (e ~1.000 pontos) |
| F1, F2 | Reaplicar o gate e o funil sobre os registros locais; reavaliar só os afetados (cache) | 0,5 h cada |
| F3 | Desenho no protocolo; novo status; testes de análise | 1 a 2 dias [H] |
| F4 | Teste de layout em ≥ 10 repos TS (com e sem `src/`); comparar com a regra atual; registrar no protocolo | 0,5 a 1 dia [H] |
| **Teste ponta a ponta nos 2 aceitos** (etapas 2 a 11 em cópia da pasta de dados) | Roster mínimo de teste; rodar medição nova; conferir tabelas e RQs | 0,5 a 1 dia [H]; **o item que mais reduz risco** |

---

## 10. Arquivos e funções relevantes

| Assunto | Referência |
|---|---|
| Ordem do funil | `Codigo/src/revarq/application/selection/funnel_criteria.py:33` |
| Curto-circuito | `domain/criteria/criteria_evaluator.py:40` |
| A3, A4, A2 | `domain/criteria/funnel_activity.py:50`, `:69`, `:36` |
| Limiares padrão do funil | `domain/criteria/funnel_thresholds.py:43` |
| Limiares do gate | `domain/criteria/structure_thresholds.py:22` |
| Critério de estrutura | `domain/criteria/structure_criterion.py:26` |
| Medidas do funil | `application/selection/funnel_measurement.py:19` |
| Evidência (PRs por candidato) | `application/selection/funnel_github_evidence.py:104` |
| Piloto de PRs do gate | `application/selection/structure_measurer.py:57` |
| Avaliação de estrutura | `application/selection/candidate_structure.py:50`, `:56` |
| Definição de módulo TS (D2) | `adapters/modules/ts_frozen_layout.py:20` |
| Fallback do tsconfig | `adapters/extractors/dependency_cruiser_extractor.py:70`, `:86` |
| Percurso e roster | `application/selection/shuffled_walk.py:133`, `:179`, `:239` |
| Query de PRs | `adapters/github/graphql/pull_request_source.py:56` |
| Complemento de conexões | `adapters/github/graphql/connection_completion.py:102` |
| Intervalos da etapa 4 | `application/stages/collect_pull_requests.py:191` |
| Configuração de seleção | `config/loader.py:121`, `Codigo/revarq.toml` |
| Análise (população e modelos) | `Codigo/docs/analise.md` (seções 1, RQ1 a RQ4, limites) |

---

## 11. Fatos, hipóteses e desconhecidos

### Fatos comprovados

- 613 avaliados, 2 aceitos; funil da seção 2.1.
- Os padrões do protocolo aceitariam 0 dos 613 com os registros disponíveis.
- U5 não está ativo na configuração em uso (arquivo vazio); 27 repos do piloto estão na lista.
- 1 falha técnica tratada como reprovação (`TS18003`), causada pelo fallback do tsconfig.
- 4 de 16 candidatos no gate têm 0 módulos pela regra D2.
- `retained_share = 0,00` em `pixijs` e `matter.js` é restruturação real, conferida por listas de arquivos.
- 71% do tempo de worker vai para repos que baixam PRs e reprovam depois.
- 51% da janela medida foi pausa por cota ou espera de lote.
- A consulta leve foi equivalente nas 9 execuções comparadas.
- O limite `review:none` não é um limite superior sólido (51 violações em 648 janelas).
- Piloto: repos com 5 a 7 módulos tiveram ΔI ≠ 0 em 13% das releases; com 30 ou mais, 67%.
- Não há dados v2 para nenhuma RQ nas tabelas finais.

### Hipóteses

- A taxa de aceitação do Python é diferente da do TypeScript.
- O reaproveitamento do cache do censo pela etapa 4 é parcial.
- A resposta da v2 (fronteira por módulo × janela) depende da estrutura de módulos como o ΔI do piloto.
- Uma camada por RQ (F3) é compatível com o desenho, mas exige alteração de código e de protocolo.

### Desconhecidos

- Comportamento das etapas 2 a 11 em dados reais (custo, falhas).
- Taxa de aceitação com Python.
- Equivalência da consulta leve em repositórios grandes.
- Se os 13 repos que falham só na estrutura passariam as etapas seguintes.
- Poder estatístico (G10) e confiabilidade do SAR (G8) com dados reais.
- Custo de gravação de checkpoints.

---

## Proposta objetiva (seção 9 do enunciado)

**Três mudanças com maior potencial de reduzir o tempo**

| # | Mudança | Efeito (medido ou estimado) |
|---|---|---|
| 1 | Consulta leve do funil (S4), depois de validada em repos grandes | Pontos ÷2,4 e tempo por repo ÷2 a ÷3 [medido em amostra] |
| 2 | Mais cota (tokens de contas distintas) | Linear [medido: 3 contas = 15.000 pontos/h] |
| 3 | Pré-verificação de módulos (layout do último snapshot) antes de baixar PRs | Clone 2 a 27 s contra ~40 a 55 s de PRs leves por repo de 400 PRs [medidos separadamente]; ganho líquido depende da fração com `module_count < 5` (4 de 16 no gate) |

**Três mudanças com maior potencial de recuperar repositórios válidos**

| # | Mudança | Recuperação |
|---|---|---|
| 1 | Camada por RQ para repos que só falham na estrutura (F3) | +13 para a RQ1 [comprovado até M1] |
| 2 | Definição de módulo TS com raiz de código além de `src/` (F4) | +2 a +3 [potencial] |
| 3 | A4 com 0,35 de janelas fracas (F1) | +2 [potencial, até o gate] |

**Aplicáveis sem reiniciar a mineração atual:** nenhuma entra em vigor sem reinício, porque o processo carregou o código e a configuração na memória. Todas podem ser **preparadas e testadas fora** (outro worktree, cópia dos dados) e aplicadas em uma reinicialização planejada. A reinicialização é barata (retoma do checkpoint), mas faz o processo perder as unidades em andamento.

**Impacto por RQ das mudanças acima:** S1 a S4 não alteram RQ nenhuma; F1 e F2 afetam RQ2 a RQ4 (cobertura); F3 cria uma população separada para a RQ1; F4 amplia a população das RQ2 a RQ4 e exige registro da mudança de D2.
