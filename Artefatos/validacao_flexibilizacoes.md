# Validação das flexibilizações propostas na auditoria

Complementa `auditoria_mineracao.md`. Nada foi aplicado ao pipeline, à configuração, ao banco ou aos checkpoints da coleta em execução. Todos os testes rodaram em um **ambiente isolado** (cópia do código no commit `958a2b3`, cópia dos `brutos/` e dos clones dos candidatos testados, outro `data_dir`, token de uma conta que a coleta não usa). Sem commit, sem push, sem nova mineração: só os candidatos já avaliados, que já estavam em cache ou foram clonados uma vez.

Convenção: **[F]** medido neste teste; **[H]** hipótese; **[D]** desconhecido.

Instantâneo da coleta no início dos testes: 613 avaliados, 2 aceitos, 16 candidatos no gate de estrutura.

---

## 0. Verificação do ambiente de teste

[F] A bancada reproduz os números gravados pela coleta real. Para `react-native-community__cli` (aceito): 14 módulos, maior módulo 0,162, arestas entre módulos 0,269, retidos 0,714, diff 1,0, não resolvidos 0,0017, idênticos aos de `candidatos_estrutura`. O mesmo vale para `azure__cosmos-explorer` (20 módulos, 0,568, 1,0).

---

## 1. A4: janelas fracas de 25% para 35%

### 1.1 Repositórios recuperados no A4 (mesmos candidatos, antes e depois)

Critérios reais do código (`ReviewedVolumeCriterion`, `HumanReviewShareCriterion`, `BotShareFunnelCriterion`, `CommitsWithoutPullRequestCriterion`, `InlineCommentShareCriterion`, `MergeMethodCriterion`) sobre as medidas recomputadas do censo em cache.

| Repo | PRs | Mediana de revisados | Janelas fracas | A4 a 25% | A4 a 35% | R1 a M1 |
|---|---|---|---|---|---|---|
| `asyncapi__studio` | 363 | 12,5 | 7/24 (29%) | falha | **passa** | todos passam |
| `awslabs__generative-ai-cdk-constructs` | 588 | 30,5 | 8/24 (33%) | falha | **passa** | todos passam |
| `react-native-community__cli` (controle) | 401 | 13,0 | 3/24 | passa | passa | passam |

### 1.2 Verificação individual no gate

| Repo | Resultado no gate | Motivo |
|---|---|---|
| `asyncapi__studio` | **reprova** | 6 módulos; arestas entre módulos **0,092** (< 0,10); módulos retidos **0,0** (< 0,60) |
| `awslabs__generative-ai-cdk-constructs` | **não mensurável** | "no commit on the default branch at the first or last window of the grid": o repositório não existia no início da grade (jan./2023) |

[F] **A flexibilização do A4 recupera 2 repositórios no funil e 0 aceitos.** Os dois dependem de condições que o gate não satisfaz.

### 1.3 Achados colaterais

- [F] **O A1 não garante cobertura da grade.** `HistoryLengthCriterion` mede "meses desde a criação até hoje" (24), e a grade de estudo termina em 2024-12-31 e começa em jan./2023. Um repo criado depois de jan./2023 passa o A1 e é inmensurável. É um critério fora de sincronia com o desenho (RQ2 e RQ4 exigem as 24 janelas). [H] precisa ser relativo à grade; não alterado.
- [F] `asyncapi__studio` tem só 53 de 363 PRs com ao menos um arquivo de produção. O volume que importa para RQ1 e RQ3 é bem menor que o número de PRs do funil.

### 1.4 Condições das RQs

Não aplicável a aceitos (nenhum foi aceito por esta mudança).

---

## 2. Detecção de módulos TypeScript fora de `src/` e de workspaces

### 2.1 Regra testada (experimento em ambiente isolado)

Aplica-se **só** quando o layout atual dá **zero módulos** (sem workspace e sem `src/`); nunca altera um repo que já tem módulos. Raízes aceitas: **`lib/`, `source/`, `app/`**, na raiz do repositório. A raiz escolhida é a de maior número de arquivos de produção. Módulo = pasta de primeiro nível da raiz que tem pelo menos um arquivo de **produção** (mesma classificação `classify_file` da regra `src/`: testes, docs, exemplos, CI, scripts, vendorizado e gerado ficam fora). Arquivos soltos na raiz formam `core`.

- **Variante A:** só a regra acima.
- **Variante B:** A, mais "se a raiz tem uma única pasta de produção, desce um nível (uma vez)".

### 2.2 Antes e depois, nos mesmos candidatos (16 do gate)

| Repo | Atual | Variante A | Variante B | Gate com a regra nova |
|---|---|---|---|---|
| `compiler-explorer__compiler-explorer` | 0 módulos | **20 módulos** (raiz `lib`) | igual a A | **passa** |
| `rocketchat__rocket.chat.reactnative` | 0 módulos | **12 módulos** (raiz `app`) | igual a A | **passa** |
| `bitrise-io__bitrise-workflow-editor` | 0 módulos | 1 módulo (`source` → só `javascripts`) | **11 módulos** (`source/javascripts`) | A reprova; **B passa** |
| `yorkie-team__yorkie-js-sdk` | 3 | 3 | 3 | reprova (inalterado) |
| `nervosnetwork__neuron` | 2 | 2 | 2 | reprova (inalterado) |
| `the-via__keyboards` | 1 | 1 | 1 | reprova (inalterado) |
| `googlecloudplatform__monitoring-dashboard-samples` | 0 | 0 | 0 | reprova (sem código) |
| 2 aceitos e 7 demais do gate | com módulos | idêntico (a regra só entra com zero módulos) | idêntico | idêntico |

[F] **A regra não cria módulos em repositórios que não têm raiz reconhecida** (os 4 que seguem abaixo de 5 módulos foram executados nas duas variantes e não mudaram) e **não altera nenhum repo que já tinha módulos**: por construção (retorno antecipado quando o layout atual tem módulos), e os 9 repos com módulos mantêm as mesmas medidas na execução com o layout atual.

### 2.3 Medidas do gate dos repositórios recuperados

| Repo | Módulos | Maior módulo | Arestas entre módulos (medidas) | Retidos | Não resolvidos | Diff | Arquivos de produção no escopo |
|---|---|---|---|---|---|---|---|
| compiler-explorer (A) | 20 | 0,374 | 0,521 (1.126) | 0,85 | 0,0 | 0,90 | 340 de 533 (**64%**) |
| rocketchat.reactnative (A) | 12 | 0,363 | 0,604 (4.777) | 1,00 | 0,0 | 1,00 | 953 de 963 (99%) |
| bitrise-workflow-editor (B) | 11 | 0,414 | 0,452 (823) | 0,636 | 0,0 | 0,90 | 324 de 343 (94%) |

### 2.4 Inspeção dos módulos criados (não são diretórios arbitrários)

- `compiler-explorer` (`lib/`): `compilers` (127 arquivos), `core` (41), `parsers` (24), `tooling` (23), `asm-docs`, `cfg`, `demangler`, `handlers`, `execution`, `formatters`… Pastas coerentes de um servidor. **Ressalva:** 36% do código de produção (front-end em `static/`, `shared/`, `app.ts`) fica fora do escopo; as arestas são só entre os módulos do `lib/`.
- `rocketchat.reactnative` (`app/`): `containers` (346), `lib` (216), `views` (213), `definitions` (81), `actions`, `reducers`, `sagas`, `stacks`… arquitetura de app React Native com Redux; cobertura de 99%.
- `bitrise` (`source/javascripts`): `components` (134), `pages` (86), `core` (48), `hooks` (26), `services` (9), `utils` (8)…

[F] Há módulos muito pequenos (1 a 3 arquivos: `app/selectors`, `lib/sources`, `contexts`, `models`). A regra `src/` atual já se comporta assim; a nova herda o comportamento. [H] Um mínimo de arquivos por módulo seria uma regra nova, fora do protocolo.

### 2.5 Dependências reais entre módulos

[F] As arestas vêm do dependency-cruiser (arquivo a arquivo, imports internos de produção) e são atribuídas aos módulos pelo layout congelado: 1.126, 4.777 e 823 arestas medidas, com 52%, 60% e 45% cruzando fronteira de módulo. Não são contadas bibliotecas externas nem testes. A razão de não resolvidos é 0,0 nos três.

### 2.6 Condições das RQs (repositórios recuperados)

| Condição | compiler-explorer | rocketchat | bitrise |
|---|---|---|---|
| PRs no censo / com arquivo de produção | 1.532 / 671 | 435 / 345 | 555 / 380 |
| Revisores humanos distintos | 53 | 24 | 27 |
| Janelas com PR (de 24) / mínimo / mediana | 24 / 7 / 26 | 24 / 5 / 14 | 23 / 0 / 6 |
| PRs que tocam ≥ 1 módulo / ≥ 2 módulos | 72% / 22% | 100% / 41% | 98% / 52% |
| Unidades módulo × janela com ≥ 3 PRs (RQ4) | 81 em 14 módulos | 79 em 8 módulos | 51 em 8 módulos |
| Snapshots existentes | 24/24 | 24/24 | 24/24 |
| Gate (estrutura e extração) | passa | passa | passa |

[F] Pontos de atenção: `bitrise` tem uma janela sem PRs e mediana de 6 PRs por janela (a menor); `compiler-explorer` cobre 64% do código de produção.

---

## 3. Retenção: `min_retained_share` de 0,60 para 0,40

### 3.1 Simulação sobre os 16 candidatos (critério real, mesma medida)

| Repo | Retidos | Gate a 0,60 | Gate a 0,40 |
|---|---|---|---|
| `bluesky-social__social-app` | **0,455** | reprova | **passa** |
| `ohcnetwork__care_fe` | 0,308 | reprova | reprova (também maior módulo 0,603 > 0,60) |
| `boltzexchange__boltz-web-app` | 0,10 | reprova | reprova |
| `pixijs__pixijs`, `matter-js__matter.js` | 0,0 | reprova | reprova |
| `yorkie-team__yorkie-js-sdk`, `realm`, demais | — | reprova | reprova (por outros critérios) |
| `react-native-community__cli`, `azure__cosmos-explorer` | 0,71 / 1,0 | aceitos | aceitos |

[F] **O ganho estimado de 1 repositório se confirma: `social-app`.** Nenhum outro candidato muda de veredito.

### 3.2 Verificação do `social-app`

| Medida | Valor | Corte |
|---|---|---|
| Módulos | 11 | 5 a 100 |
| Maior módulo | 0,282 | ≤ 0,60 |
| Arestas entre módulos | 0,679 | ≥ 0,10 |
| Retidos | **0,455** (5 de 11) | ≥ 0,40 (proposto) |
| Não resolvidos | 0,0056 | ≤ 0,50 |
| Diff | 0,95 | ≥ 0,80 |

Condições das RQs: 3.640 PRs no censo, 3.042 com arquivo de produção, 246 revisores humanos distintos, 24/24 janelas com PR (mínimo 38), 24/24 snapshots, **144 unidades módulo × janela com ≥ 3 PRs, nas 11 módulos** (inclusive nos módulos que não existiam no primeiro snapshot).

### 3.3 O que a mudança altera

[F] O critério `retained_share` garante que o layout congelado no último snapshot exista no primeiro. Com 0,40, até 60% dos módulos podem não existir nas janelas iniciais. [H] Os dados de RQ2 e RQ4 desses módulos nas janelas iniciais ficam ausentes (não zerados); a análise de RQ4 usa unidades com `n_prs ≥ 3`, então tende a descartá-las. O valor observado nos 16 candidatos é bimodal (≥ 0,71 ou ≤ 0,45), então a escolha entre 0,40 e 0,60 é pouco sensível.

**Não aplicado.** Altera o critério e exige registro e aprovação do grupo (seção 6).

---

## 4. Equivalência do funil leve nos dois aceitos

Mesmas entradas, funil completo (consulta atual) contra funil leve (só o que o funil mede, `first` 20/10, 100 por página, PRs do piloto completados por id).

| Verificação | `react-native-community__cli` | `azure__cosmos-explorer` |
|---|---|---|
| Conjunto de PRs (números) | idêntico (401 / 401) | idêntico (476 / 476) |
| 13 medidas do funil (`FunnelMeasures`) | **idênticas** | **idênticas** |
| 20 PRs do piloto | **idênticos** | **idênticos** |
| Medidas do gate (módulos, arestas, retidos, diff, não resolvidos) | **idênticas** | **idênticas** |

[F] Somados aos 8 repositórios do teste anterior (190 a 480 PRs), são **9 repositórios distintos** com equivalência total. [D] Nenhum tem milhares de PRs ou muitos PRs com mais de 100 arquivos (o caso em que a consulta leve precisa buscar o PR completo). Não generalizar.

Custo medido em pontos de GraphQL: 0,60 por PR (completa) contra 0,25 por PR (leve). Nos 40 repositórios que baixaram PRs nesta coleta (35.762 PRs): **~21.500 pontos** contra **~8.900** (economia ~12.500 pontos, 58%) [extrapolação do custo por PR medido, não rodada].

---

## 5. Correção do fallback do tsconfig (efeito colateral dos testes)

[F] Com um segundo nível de fallback (sem `--ts-config` quando a cópia sem `extends` acusa `TS18003`), `hiero-ledger__hiero-json-rpc-relay` passa a ser mensurável: 4 módulos, arestas entre módulos 0,007, maior módulo 0,647, retidos 0,5. **Reprova legitimamente** (módulos < 5, maior módulo > 0,60, arestas < 0,10). A mudança troca "falha técnica registrada como reprovação" por "reprovação medida". Não recupera nenhum repositório.

---

## 6. Resumo: alteração, recuperados, custo, impacto por RQ, testes, decisão

| Alteração | Candidatos recuperados (mesmos candidatos) | Custo economizado | Impacto por RQ | Testes realizados | Decisão necessária do grupo |
|---|---|---|---|---|---|
| **A4: janelas fracas 0,25 → 0,35** | Funil: **+2** (`asyncapi`, `awslabs`). Aceitos: **0** (reprovam no gate; um não é mensurável) | Nenhum (custo extra de ~1 min de clone e extração por repo) | Nenhum direto. RQ1 ganha 2 repos com revisão regular, mas `asyncapi` só tem 53 PRs com código de produção | Critérios reais antes e depois; gate individual com clone e extração; condições de RQ | **Não recomendo.** Ganho zero em aceitos. Se aprovado, só vale para RQ1 |
| **Definição de módulo TS: `lib/`, `source/`, `app/`** | **+3 no gate** (`compiler-explorer`, `rocketchat.reactnative` com variante A; `bitrise` com variante B) | Nenhum direto. Pré-checagem de módulos pouparia ~10 min de worker e ~1.600 PRs nos 4 repos que seguem < 5 módulos | Amplia a população de RQ2 a RQ4 com repos de arquitetura não convencional; condições de RQ verificadas (≥ 51 unidades RQ4 e 24/24 snapshots em todos); risco de cobertura parcial (64% no `compiler-explorer`) | Regressão (por construção) em 9 repos com módulos; 4 sem raiz reconhecida permanecem; inspeção dos módulos; arestas reais; condições de RQ | **Sim:** registrar como extensão da D2; escolher A ou B; aceitar módulos pequenos e cobertura parcial |
| **Retenção 0,60 → 0,40** | **+1** (`bluesky-social__social-app`) | Nenhum | RQ2 e RQ4 perdem cobertura de módulos nas janelas iniciais (5 de 11 existem no primeiro snapshot); 144 unidades RQ4 cobrem os 11 módulos | Simulação com critério real em 16 candidatos; verificação individual do `social-app` | **Sim:** altera um critério do protocolo ([não marcado como calibrar]); justificar e aprovar |
| **Funil leve** (verificação, sem aplicar) | 0 (não altera o conjunto) | **~12.500 pontos** (58%) nos 40 repos que baixaram PRs; **~2,4× menos pontos por PR** | Nenhum (medidas idênticas nos 9 repos testados) | Equivalência de PRs, 13 medidas, piloto e gate em 2 aceitos; 9 repos no total | Autorizar o uso após validar ≥ 3 repos com > 2.000 PRs |
| **Fallback do tsconfig em cadeia** (correção) | 0 aceitos; 1 falha técnica vira reprovação medida | Nenhum | Nenhum | Reprodução em `hiero-json-rpc-relay` | Nenhuma (correção) |

### Efeito combinado nos 16 candidatos do gate

| Cenário | Aceitos / 16 |
|---|---|
| Atual | 2 |
| + módulos (A + B) | 5 |
| + módulos + retenção 0,40 | **6** |
| + A4 0,35 | 6 (sem mudança) |

---

## 7. Limites desta validação

- [F] n = 16 candidatos no gate; os 3 repos recuperados por módulos e o `social-app` não passaram ainda pelas etapas 2 a 11 (snapshots completos, arestas por PR, métricas, análise). Hoje há 0 repositórios com dados da v2 prontos para qualquer RQ.
- [F] Os 6 candidatos recuperáveis passaram o funil com a configuração **relaxada** atual, não com os padrões do protocolo (com os padrões, nenhum candidato passa o gate).
- [H] A variante B (descer um nível quando há uma única pasta) é uma heurística de um caso (`bitrise`); não foi testada em outros repositórios com raiz única.
- [D] Python: nenhuma medida.
- [D] A equivalência do funil leve em repositórios muito grandes.

## 8. Decisões recomendadas

1. **Aprovar a extensão da D2 para TypeScript** (`lib/`, `source/`, `app/`, com variante B), com registro do risco de cobertura parcial. É a única das três que recupera repositórios sem tocar nenhum limiar.
2. **Decidir `min_retained_share`** (0,40) com justificativa de cobertura, ou manter 0,60 e declarar o viés contra repositórios que reestruturaram.
3. **Não adotar** a mudança do A4 (ganho zero em aceitos).
4. **Corrigir o A1** para ser relativo ao início da grade (fora do escopo desta validação).
5. **Autorizar o funil leve** depois de uma validação em repositórios com milhares de PRs.
