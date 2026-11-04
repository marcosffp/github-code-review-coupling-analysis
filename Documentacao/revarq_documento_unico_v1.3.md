# `revarq` — Documento único e completo da metodologia de mineração · v1.3 consolidada

Data: 2026-10-16 · Coleta: 24/10–06/11/2026 · Fechamento: 13/11/2026 · **Congelamento da configuração e da metodologia: 21/10/2026** · Fim da janela de observação: 2026-10-23 (inclusive).

**Este documento substitui e unifica:** `revarq_decisoes_finais_v1.2.md` (base), `revarq_revisao_funil_proposta_v1.3.md` (funil), `revarq_revisao_1000_repositorios.md` (histórico) e `revarq_plano_1000_v2.md` (meta de 1.000, viabilidade, monitoramento). Nenhum arquivo oficial, script, banco ou dado foi alterado ao escrevê-lo. Ele só vira fonte da verdade depois da aprovação das decisões humanas da seção 12.

**Revisão das RQs, hipóteses e métricas (2026-10-16, registro C-11 a C-19 na seção 13.6).** A seção 6.1 passou a ser a fonte oficial das RQs e hipóteses (com H0/H1, estimando e rastreabilidade para o GQM), a 6.5 traz a matriz de rastreabilidade e a 7.1 o método de cada uma. As RQs do v1.3 **não são** as do GQM (`TI_GQM_atualizado.docx`): a correspondência está em 6.1. Nenhuma estimativa de efeito foi calculada para essa revisão (decisão 17).

## Três diretrizes que organizam este documento

1. **Funil revisado** (seção 3): dois ramos paralelos (cota de API × trabalho local), critérios flexibilizados ou específicos por RQ, elegibilidade em três níveis, descoberta em rodadas e tratamento de falhas com recuperação.
2. **Sem fase piloto** (seção 9): não existem ensaios E0–E4, nem calibração de limiares com dados de teste. Todos os valores são fixados no congelamento. O que era "ensaio" vira **Preflight técnico** (verificação de capacidade, sem alterar o conjunto de dados) e **monitoramento durante a execução real**.
3. **Meta de 1.000 repositórios aprovados** (seção 4): aprovado = decisão final `ELEGIVEL` para pelo menos uma RQ. Subtotais por RQ são resultado do funil, não metas.

**Legenda de status**
- **[D]** decisão de projeto fixada (escolha ou derivação lógica; não muda sem nova versão).
- **[P]** valor fixado no congelamento, sem calibração por ensaio. Depois do congelamento só muda com nova versão registrada, e nunca depois do primeiro pedido da coleta. A validação é feita por **sensibilidades após a coleta**.
- **[H]** entrada humana obrigatória (seção 12).
- Evidência: **[DADO]** contagem registrada nas lições · **[EXTRAP]** derivado de dado antigo com ajuste explícito · **[PREM]** premissa sem dado.

**Fontes e coleta do zero.** Este documento é a única fonte de verdade. As lições do projeto fornecem definições e regras de projeto, **nunca** números de resultado. Nenhum resultado do piloto antigo (janela 2023-01-12→2024-12-31, config v1.0) é usado como calibração; as contagens antigas aparecem apenas para localizar o desperdício do funil antigo (seção 2).

---

## 0. Conclusão qualificada

1. **Meta:** 1.000 decisões finais `ELEGIVEL` para pelo menos uma RQ. Como RQ2–RQ4 exigem tudo que a RQ1 exige, isso equivale a 1.000 repositórios elegíveis à RQ1. Subtotais das demais RQs são resultados.
2. **O volume de trabalho de API cabe na janela:** 1.163 a 1.274 coletas completas de PRs e 1.787 a 4.282 candidatos triados (3,3% a 7,9% do pool de 54.524) nos três cenários de rendimento. O pool só limita se a taxa de aprovação em T6 ficar abaixo de ≈ 2,5%.
3. **Permanece indeterminado, e decide o prazo:** a produtividade real de coleta por conta (o 12,4/h é extrapolação); o nº de contas independentes; o tempo de extração por snapshot (nunca medido) e os núcleos; as taxas de aprovação estrutural (S1/S2), de ≥ 8 módulos e de A2.
4. **Condição de sucesso, não de início:** a meta cabe nas 306 horas úteis se a produtividade sustentada for **≥ ≈ 4,2 coletas completas/h por conta efetiva** (cenário pessimista). Isso é medido na primeira hora da execução definitiva e aciona as contingências da seção 8.
5. **Subtotais por RQ têm faixa larga** (em 1.000 aprovados): RQ3 ≈ 65 a ≈ 476; RQ4 ≈ 10 a ≈ 286. No cenário pessimista a RQ4 fica inutilizável (MDE > 0,5). **A meta de 1.000 não garante poder** para as RQs confirmatórias.
6. **Não declaro a meta garantida.** Declaro: o trabalho necessário cabe na janela **se** produtividade, contas e tempo de extração ficarem acima dos limiares da seção 4.4.

---

## 1. Decisões metodológicas finais

| # | Decisão | Status |
|---|---|---|
| 1 | Endurecer o `revarq` existente; **não** construir sistema distribuído (Postgres/S3/leases/dashboards ficam fora do prazo). | D |
| 2 | Funil de **custo crescente por recurso**, com avaliação preguiçosa; a **evidência bruta de tudo que foi buscado é sempre gravada** (raw-first); a decisão é derivada. | D |
| 3 | Estados de critério: `PASSA`, `REPROVA`, `INDETERMINADO`, `FALHA` (retentável), `FALHA_PERSISTENTE`. Falha técnica nunca vira `REPROVA`. | D |
| 4 | Persistir **evidência bruta** (chave sem `versao_criterio`) e **avaliações derivadas** (chave com `versao_criterio`), tudo append-only. | D |
| 5 | Elegibilidade **por RQ**, com matriz critério×RQ explícita (seção 3.5). **Aprovado** = elegível a ≥ 1 RQ. | D |
| 6 | Um único conjunto de critérios congelado antes da coleta. **Valores [P] são fixados no congelamento; não há calibração por ensaio.** Mudança só com nova versão registrada, nunca depois do primeiro pedido da coleta. | D |
| 7 | Não existe janela única para todas as RQs (seção 6). | D |
| 8 | A cota do GitHub é **por conta e por recurso** (graphql, search, core). Cada `account_id` pertence a exatamente um membro; o Preflight aborta se a mesma conta aparecer em dois membros. | D |
| 9 | Estrelas servem **só à descoberta**. Não são critério de elegibilidade. | D |
| 10 | Toda métrica indisponível é `NA` + motivo, nunca imputada como 0. | D |
| 11 | Multithreading por token: uma pista por token, com fila, sessão HTTP e backoff próprios. Tokens da mesma conta dividem um orçamento e um semáforo de 1 requisição em voo por conta. | D (estrutura) · P (limites) |
| 12 | **Inferência:** só C1 (RQ3-A) e C2 (RQ4) são confirmatórias. RQ1 e RQ2 são descritivas/exploratórias, pré-declaradas. | D |
| 13 | **Linguagem do relatório:** só "associação". Atividade de revisão ≠ qualidade. Nenhuma afirmação causal. | D |
| 14 | Janela calendária; **releases não são requisito nem insumo**. | D |
| 15 | **Sem fase piloto.** Nenhum ensaio E0–E4. Verificação técnica única (Preflight) antes da coleta, em banco temporário que não entra no conjunto de dados. | D |
| 16 | **Meta = 1.000 decisões finais `ELEGIVEL`** para ≥ 1 RQ, com parada por prefixo da ordem de hash (seção 4.5). Não há alvo de 25 por linguagem. | D |
| 17 | Firewall contra ajuste enviesado: nenhuma estimativa de efeito de RQ (ρ, β, IC, p) é calculada antes de a coleta terminar e do passe final; nenhum limiar muda por olhar resultado. | D |

---

## 2. Diagnóstico que fundamenta o funil (evidência e limites)

### 2.1 Comprovado [DADO] (TypeScript; lições 03 e 04)

| Fato | Valor |
|---|---|
| Lista de candidatos TS / Python | 20.258 / 34.266 (pool 54.524) |
| Avaliados / aceitos (TS) | 4.598 / 21 (0,46%); Python: 0 avaliados |
| Passaram A3 antigo; A4 reprovou depois | 994; 854 (85,9%) |
| Rejeições por critérios que o funil novo não tem mais | 2.407 de 4.577 (52,6%): A4, licença, palavras no nome, recência, parcela da linguagem, R1–R4, M1, U2 |
| Estrutura antiga | 95 medidos, 21 aprovados; 74 reprovados (77,9%), 17 com `module_count = 0` |
| v1: duração / espera por cota | 20,72 h / 7,06 h (34,1%); 93.175 requisições |
| v2 | 83.203 e 106.625 PRs descartados por defeito de consulta (`Expected NAME`); 0 aceitos |
| Lista instável e partição sobreposta | 10.231 → 20.238 candidatos em 9 min; 4 repositórios titulares nas duas máquinas |
| Cota por conta, não por token | dois tokens da mesma conta: parada de 27 min |

**Conclusões:** (a) a coleta completa de PRs foi descartada em 86% dos casos que a fizeram; (b) mais da metade das rejeições vinha de critérios sem função para as RQs; (c) o ramo local reprovava por critérios operacionais; (d) um teste real de fumaça teria evitado a perda da v2; (e) limiares mudando durante a execução tornaram o resultado dependente do momento. A taxa de aceitação antiga (0,46%) **não vale** para o funil novo.

### 2.2 Evidência × extrapolação (produtividade)

| Grandeza | Valor | Natureza | Limitações |
|---|---|---|---|
| Espera por cota na corrida "colega" | 660 s em ≈ 48 h (1,4%) | [DADO] | a corrida colega **não estava limitada por cota** |
| Duração / coletas completas da corrida colega | ≈ 48 h / 994 | [EXTRAP] | sem timestamps; parte pode vir de cache |
| 20,7 coletas/h | 994 ÷ 48 | [EXTRAP] | inclui triagem, A3 e clones; subestima a taxa só de coleta |
| 12,4 coletas/h | 20,7 × 24/40 | [EXTRAP] | supõe custo ∝ meses da janela. A favor: tempo incluía outras etapas. Contra: sem teto de PRs, cauda de repositórios grandes, PRs/mês não constante, contas e pistas desconhecidas |
| Custo em pontos GraphQL por PR; tempo de clone/extração | desconhecidos | — | nunca gravados |

**Conclusão:** 12,4/h é o valor central de uma faixa, não produtividade comprovada. Uso três valores: **6,2** (pior caso plausível), **12,4**, **20,7**.

### 2.3 Dados que não existem (e que este documento não inventa)

Tempo por etapa em qualquer execução anterior; tempo de extração; custo em pontos por PR; taxa de aprovação de Python; taxa de aprovação de S1/S2 com os critérios novos; nº de contas e núcleos disponíveis; taxa de falsos positivos de U3/U4. O relatório de monitoramento (seção 8) substitui cada premissa por medida real já na primeira hora.

---

## 3. Critérios de aceitação e funil definitivo

### 3.1 Auditoria critério a critério (classe e decisão)

| Critério | Classe | Decisão nesta versão |
|---|---|---|
| T1a dedup por nome e ID | Obrigatório | mantém |
| T1b fork, espelho | Obrigatório | mantém (repetem histórico e PRs) |
| T1c `isArchived` | **Informativo** | **deixa de reprovar** (F-02): é estado atual, não propriedade do período; excluí-lo piora o viés de sobrevivência. Vira covariável `arquivado_em_coleta` + sensibilidade que o exclui |
| T1d `isTemplate` | **Informativo** | **deixa de reprovar** (F-02) |
| T1e inexistente/removido/bloqueado | Obrigatório | mantém, como `indisponivel` |
| T2 linguagem TS/Python | Obrigatório | mantém; grava `share_lang` (informativo, sem corte) |
| T5 `pushed_at ≥ 2023-07-01` | Redundante | vira **atalho gratuito derivado de T6** (F-03), não critério independente |
| T7 idade mínima | **Acrescentado (H-13)** | `createdAt` ≤ 2026-10-24 − 2 anos (= 2024-10-24, inclusive), avaliado no corte *as-of* do estudo e nunca na data de execução; **sem corte de criação mais antigo** (T4 segue aposentado) |
| T6 PRs mesclados | Obrigatório flexibilizado | **≥ 20** para o nível geral/RQ1; gate de clone `n_merged ≥ 30` (F-04) |
| A1 autores humanos | Específico por RQ | RQ1 ≥ **20**; RQ2–RQ4 ≥ **30** (F-04) |
| A2 suficiência por unidade | Específico por RQ4 | `n_min` = 10, `k_min` = 4 |
| A3 qualidade dos dados de PR | Obrigatório flexibilizado | **reparo antes de reprovar** (F-11) |
| S1 estrutura | Específico por RQ | RQ2 ≥ 8 módulos com `I` definido; RQ3/RQ4 ≥ 3 módulos e ≥ 10 arestas entre módulos (F-06) |
| S2 cobertura do extrator | Obrigatório + acrescentado | parse ≥ 90% **e** arestas não resolvidas ≤ 50% (F-07) |

**Critérios do protocolo antigo que continuam fora** (viram informativos ou sensibilidades): A4 (restringe a variável independente; função legítima só em A2/RQ4), R1–R4 e M1 (já são métricas ou covariáveis), U1 parcela da linguagem (`share_lang`), U3 palavras em nome/descrição (falsos positivos demonstrados; `suspeita_nao_software` + sensibilidade), U4 licença (irrelevante: só se publicam métricas derivadas), A2 de recência (referenciava a data de execução), C5 releases, C3 estrelas, tempo de extração como critério (vira **timeout técnico** → `FALHA`, nunca `REPROVA`), concordância `git diff` (verificação por amostra, não gate).

### 3.2 Por que três níveis

| Nível | Pergunta | Quem falha |
|---|---|---|
| **N0 — geral** | TS/Python, não duplicado, existente, com PRs suficientes (T1, T2, T5, T7, T6 ≥ 20, A3)? | `NAO_ELEGIVEL` geral |
| **N1 — por RQ** | pode entrar na RQ k? (matriz 3.5) | entra nas RQs em que passa; **nunca é descartado globalmente** por falhar em outra |
| **N2 — unidade/métrica** | módulo, janela ou par tem a métrica? | `NA` + motivo |

### 3.3 Triagem barata (T) — metadado da descoberta, 0 requisição extra

| ID | Regra | Efeito |
|---|---|---|
| T1 | Dedup por `owner/repo` (case-insensitive) **e** por ID. Descartar `isFork`, `isMirror`. 404/410/451 após consulta por ID → `indisponivel`. `isArchived` e `isTemplate` apenas gravados. | REPROVA |
| T2 | Linguagem primária `TypeScript` ou `Python` | REPROVA |
| T5 | `pushed_at ≥ 2023-07-01` (atalho derivado de T6) | REPROVA |
| T7 | `createdAt` (UTC) ≤ 2024-10-24, isto é, pelo menos 2 anos de existência em 2026-10-24 (exatamente 2 anos passa; 29/02 recua para 28/02). Usa o payload da descoberta, 0 requisição. Sem `createdAt` → `INDETERMINADO`, nunca `REPROVA` | REPROVA |
| T6 | Contagem de PRs mesclados `merged:2023-07-01..2026-10-23` ≥ **20** [P] (1 consulta por candidato; em lote se o Preflight confirmar a capacidade) | REPROVA; falha da busca → `FALHA`, nunca descarte |

T6 conta PRs **mesclados** (denominador), nunca revisados (numerador da DR), para não selecionar sobre a variável de resposta. Conta PRs de qualquer autor, logo é ≥ A1 e é pré-filtro monotônico válido. O limiar 20 tem justificativa estatística: SE de uma proporção com n = 20 é ≤ 0,112 (n = 30: 0,091); abaixo de 20 a DR não é interpretável. A lista de exclusão começa **vazia** (ver H-5 sobre os 46 do piloto).

### 3.4 Critérios após PRs (A) e após clone (S)

| ID | Regra | Efeito |
|---|---|---|
| A1 | PRs mesclados de autor humano (exclui bots e agentes de IA): RQ1 ≥ 20; RQ2–RQ4 ≥ 30 [P] | REPROVA (por RQ) |
| A2 | ≥ `k_min` pares válidos (seção 6.3), `k_min` = 4, `n_min` = 10 [P] | REPROVA só RQ4 |
| A3 | ≥ 95% dos PRs com `createdAt`, `mergedAt`, estado e conexão de reviews legíveis e não truncados; `mergedAt ≥ createdAt`. **Antes de reprovar**, PR truncado é rebuscado (página menor; depois intervalo de `merged` mais estreito). Abaixo de 95% após reparo → `REPROVA`; não mensurável → `INDETERMINADO` | REPROVA (RQ1–RQ4) |
| S1 | No **snapshot final** (2026-10-24T00:00Z): RQ2 ≥ **8** módulos com `I` definido; RQ3/RQ4 ≥ **3** módulos e ≥ **10** arestas entre módulos [P] | REPROVA a RQ correspondente |
| S2 | No snapshot final: arquivos de produção parseados ≥ **90%** **e** arestas não resolvidas ≤ **50%** [P]. 0 arquivos de produção → `INDETERMINADO`; extrator quebrou ou excedeu o tempo → `FALHA` (retentável com timeout maior, uma vez) | REPROVA RQ2–RQ4 |

Clone **anônimo** (repositórios públicos; nenhum token no clone), parcial (`--filter=blob:none`), com checkout apenas dos snapshots necessários. Nos snapshots intermediários, S2 define a **disponibilidade** da métrica: cobertura < 90% → `NA` naquele snapshot, sem reprovar o repositório.

**Gate de clone:** só roda a extração quem tem `n_merged ≥ 30` (derivado: a RQ4 exige ≥ 40 PRs revisados e a RQ2 ≥ 8 módulos × 3 PRs; abaixo de 30 nenhuma RQ estrutural é atingível).

**Aproximação conhecida do S1-RQ2:** o código conta o total de módulos do layout, não os "com `I` definido" (que só existem após o acoplamento); a análise da RQ2 então exige ≥ 8 módulos com SAR encolhido (≥ 3 PRs) **e** `I`, de modo que `A_RQ2` do funil é um limite superior do N analisável, que sai no quadro de fluxo (N2). Registro P-1 em 13.6.

**Dependência:** S1 depende da regra de módulo do extrator documentada em `docs/modulos.md` [H-2]. Sem ela o ramo local não congela. A coleta de PRs (ramo Q) não depende dela.

### 3.5 Matriz critério × RQ e regra de elegibilidade

| Critério | RQ1 | RQ2 | RQ3 | RQ4 |
|---|---|---|---|---|
| T1, T2, T5, T7 | ✔ | ✔ | ✔ | ✔ |
| T6 ≥ 20 | ✔ | ✔ | ✔ | ✔ |
| A1 ≥ 20 humanos | ✔ | — | — | — |
| A1 ≥ 30 humanos | — | ✔ | ✔ | ✔ |
| A3 | ✔ | ✔ | ✔ | ✔ |
| S2 | — | ✔ | ✔ | ✔ |
| S1-RQ2 (≥ 8 módulos com `I`) | — | ✔ | — | — |
| S1-RQ3/4 (≥ 3 módulos e ≥ 10 arestas) | — | — | ✔ | ✔ |
| A2 (≥ `k_min` pares válidos) | — | — | — | ✔ |

- `elegivel_RQk` = todos os critérios da coluna estão `PASSA`. **Aprovado** = elegível a ≥ 1 RQ (equivale a elegível à RQ1).
- **Precedência por RQ:** qualquer `REPROVA` ⇒ `NAO_ELEGIVEL` (motivo = primeiro critério reprovado na ordem do funil) › qualquer `INDETERMINADO` ⇒ `INDETERMINADO` › qualquer `FALHA`/`FALHA_PERSISTENTE` ⇒ `NAO_DETERMINADO` › todos `PASSA` ⇒ `ELEGIVEL`.
- `INDETERMINADO` e `NAO_DETERMINADO` não são aceitos nem rejeitados; ficam em balde próprio, com reavaliação no passe final e **fração reportada**. Sensibilidade: limites inferior e superior (todos entram × nenhum entra) para os dois testes confirmatórios.
- **Quadro de fluxo por RQ** (obrigatório): `candidatos na lista → após T1/T2/T5/T7 → após T6 → com PRs coletados → elegíveis N1 → unidades N2 válidas`, com `NA` por motivo em cada passo. Cada tabela de resultado leva o `n_repos` do seu próprio quadro.

### 3.6 Princípio de ordenação: dois recursos independentes

| Recurso | Escasso? | Compartilhado? | Etapas |
|---|---|---|---|
| **Cota de API** (GraphQL 5.000 pts/h por conta; REST core; search) | sim | por conta | T6, coleta de PRs, SHAs de snapshot |
| **Local** (CPU, disco, rede git) | não | por máquina | fetch, extração, S1/S2, snapshots |

Ordena-se por custo dentro de cada recurso e os ramos rodam **em paralelo**.

### 3.7 Fluxo definitivo

| # | Etapa | Recurso | Decide | Observações |
|---|---|---|---|---|
| 0 | Preflight (seção 9.1) | local + 1 consulta | ambiente, contas, cotas, capacidade | aborta com código 2 |
| 1 | Descoberta R1 e congelamento da lista | search | dedup | arquivo + hash + data + consulta; **antes** de qualquer processamento |
| 2 | T1, T2, T5, T7 | nenhum | `REPROVA` | usa o payload da descoberta; grava `stars`, `licença`, `share_lang`, `arquivado`, `template`, `criado_em`, `disk_usage` |
| 3 | T6 (≥ 20) | cota | `REPROVA`/`FALHA` | 1 consulta por candidato (lote opcional) |
| 4Q | **Ramo Q:** coleta completa de PRs, A1, A3 | cota | A1, A3 | QC por repo×janela; reparo antes de reprovar; fail-fast |
| 4L | **Ramo L:** gate `n_merged ≥ 30` → snapshot final → S1/S2 | local | S1, S2 | começa quando a lista congela; **não espera 4Q**; não consome cota |
| 5 | 14 snapshots intermediários | local (+1 consulta de SHAs) | `NA` por snapshot | só para quem passou 4L e tem A1 ≥ 30 (junção de 4Q e 4L) |
| 6 | Elegibilidade por RQ (derivada) | local | N1 por RQ | matriz 3.5 |
| 7 | Passe final de `FALHA`/`INDETERMINADO` | todos | reavalia com estado limpo | atrito reportado |
| 8 | Consolidação e métricas | local | confere hash e partição | recusa em divergência |

**Por que essa ordem:**
- T6 antes de qualquer coisa que gaste cota pesada: 1 número elimina quem nunca terá dado.
- O ramo L roda em paralelo ao Q: como L não consome cota e Q é limitado por ela, esperar A para clonar desperdiçaria tempo. Em troca, clonar quem tem `n_merged ≥ 30` mas depois falha em A1 custa só CPU (bots são exceção: R2 do funil antigo reprovou 9 de 4.577).
- **A coleta de PRs não é adiada para depois de S:** o dado de PR serve à RQ1 de qualquer forma; adiar criaria amostra da RQ1 condicionada ao resultado estrutural (viés).
- Nenhuma eliminação por regra barata e frágil. Qualquer eliminação por árvore (L1, abaixo) é só por **impossibilidade lógica**.

### 3.8 Reduções de custo opcionais (só com capacidade confirmada no Preflight)

| Medida | Condição |
|---|---|
| **T6 em lote** por *aliases* GraphQL | usada só se o Preflight confirmar o custo por uma chamada; senão, 1 consulta por candidato |
| **L1 — pré-checagem por árvore** (`trees?recursive=1`): árvore com < 5 arquivos de produção ⇒ impossível ter 3 módulos ⇒ `REPROVA S1` sem clonar; árvore truncada → `INDETERMINADO` → clone | opcional |
| **Snapshots por API** (F-08): 15 SHAs de uma consulta com `history(first:1, until:Tₖ)`, depois `git fetch --depth=1 origin <sha>`; SHA gravado em `snapshot.sha`. Se recusado, clone blobless | opcional |
| **Cache por documento** | mantém |

Escolher entre dois caminhos que produzem **o mesmo dado** é decisão operacional registrada em `config_efetiva`; nenhum parâmetro científico muda. Se F-08 for usada, a definição de snapshot passa a ser "último commit alcançável da branch padrão com `committedDate` < Tₖ" (coincide com first-parent na maioria dos casos; o SHA gravado garante a reprodução).

### 3.9 Tratamento de falhas (HTTP → estado) e recuperação

| Resposta | Estado | Observação |
|---|---|---|
| Rede, timeout, 5xx, 200 com corpo inválido, erro GraphQL transitório | `FALHA` | retentativa |
| 429 e 403 com cabeçalho de rate-limit | `FALHA` | espera até `reset`/`Retry-After`; não consome tentativa |
| 401 | `FALHA` na unidade e `pista_morta` | unidade reatribuída |
| 404/410/451 em repositório (após consulta por ID) | `REPROVA` T1 `indisponivel` | |
| 403 sem cabeçalho de rate-limit | `FALHA` | investigar se persistir |
| 422 ou outro 4xx inesperado | erro de programação | **aborta a etapa** |

Retentativa: 1 inicial + 3, com esperas de 2, 4 e 8 s × jitter em [0,5; 1,5]. Esgotadas → `FALHA_PERSISTENTE`.

| Situação | Segunda estratégia |
|---|---|
| T6 falha ou volta inconsistente | REST `GET /search/issues?per_page=1` (`total_count`) |
| PR truncado ou conexão nula | rebuscar o PR com página menor; depois intervalo de `merged` mais estreito; conta no A3 só se persistir |
| `fetch --depth=1` por SHA recusado | `clone --filter=blob:none --no-checkout` + `checkout <sha>`; ambos falham → `FALHA_PERSISTENTE` |
| Extração excede o tempo | repete com timeout maior (uma vez) → `FALHA`, não `REPROVA` |
| Árvore truncada em L1 | segue para o clone |

**Passe final:** ao fim da coleta, toda `FALHA_PERSISTENTE` e `INDETERMINADO` é tentada mais uma vez com estado limpo. As que persistem entram no **relatório de atrito**, com contagem por faixa de tamanho (checa viés contra repositórios grandes). Nenhum candidato sai do funil por falha técnica; nada é imputado.

### 3.10 Verificações duplicadas eliminadas

T5 e T6 (T5 vira atalho); A3 e QC por repo×janela (A3 é calculado a partir do QC, fonte única); S2 final e disponibilidade por snapshot (uma função, dois usos).

---

## 4. Meta de 1.000 repositórios aprovados

### 4.1 Definições

| Termo | Definição |
|---|---|
| **Aprovado** | decisão **final** `ELEGIVEL` para ≥ 1 RQ. Equivale a elegível à RQ1 (A1 ≥ 20 humanos, A3, T1/T2/T5/T6) |
| Conta como aprovado | só com decisão final: PRs coletados, QC ok, A1/A3 `PASSA`. `FALHA`, `INDETERMINADO` e `NAO_DETERMINADO` **não contam** até serem resolvidos |
| **Meta** | A = 1.000 aprovados (total, as duas linguagens) |
| Subtotais | `A_RQ1 = A`, `A_RQ2`, `A_RQ3`, `A_RQ4`: sempre reportados, **nunca metas** |

1.000 não é número de candidatos nem de coletados: é contagem de decisões finais `ELEGIVEL`. Não se reduz a meta para valores de poder (84, 150): esses viram **resultado reportado** (MDE com o n obtido).

### 4.2 Cadeia de elegibilidade e premissas

Por repositório que passa T6:

```
P(RQ1) = qh20 · pA3                      (≥ 20 humanos; A3)
P(RQ3) = g · f30 · pS · pA3              (gate n_merged ≥ 30; ≥ 30 humanos; S1/S2; A3)
P(RQ2) = P(RQ3) · r8                     (≥ 8 módulos com I definido)
P(RQ4) = P(RQ3) · pA2                    (≥ 4 pares válidos)
```

RQ2 e RQ3 **não** são aninhadas (S1 diferem).

| Parâmetro | Pessimista | Central | Otimista | Natureza |
|---|---|---|---|---|
| `pF1` passa T1/T2/T5 | 0,93 | 0,93 | 0,93 | [EXTRAP] |
| `pT6` passa T6 | 0,32 | 0,50 | 0,70 | 0,32 [EXTRAP] (A3 antigo 994/3.089, limiar mais estrito); demais [PREM] |
| `qh20` | 0,95 | 0,95 | 0,95 | [PREM] |
| `pA3` | 0,95 | 0,95 | 0,95 | [PREM] |
| retentativas / falhas | +15% | +10% | +5% | [PREM] |
| `g` = P(n_merged ≥ 30 \| T6) | 0,65 | 0,75 | 0,85 | [PREM] |
| `f30` | 0,95 | 0,95 | 0,95 | [PREM] |
| `pS` | 0,10 | 0,30 | 0,56 | [PREM]; 0,22 e 0,56 antigos são de outra população e não são limites |
| `r8` | 0,30 | 0,50 | 0,70 | [PREM] |
| `pA2` | 0,15 | 0,35 | 0,60 | [PREM] |

### 4.3 Volume de trabalho para 1.000 aprovados

| | Pessimista | Central | Otimista |
|---|---|---|---|
| P(RQ1) | 0,9025 | 0,9025 | 0,9025 |
| Repositórios que passam T6 | 1.108 | 1.108 | 1.108 |
| **Coletas completas** (com retentativas) | **1.274** | **1.219** | **1.163** |
| Triados em T6 | 3.982 | 2.438 | 1.662 |
| **Candidatos** (% do pool) | **4.282 (7,9%)** | **2.621 (4,8%)** | **1.787 (3,3%)** |

### 4.4 Viabilidade: horas de API e limiar

Janela útil = 336 − 6 (subida) − 24 (reserva) = **306 h**. Taxa média necessária = 1.000 ÷ 306 = **3,27 aprovados/h**.

Horas para as 1.219 coletas do cenário central, por produtividade (coletas/h por conta) e contas efetivas (`A_ef = A·e`, `e` = eficiência de paralelização, desconhecida; 2,55 = 3 contas com e = 0,85; 4,5 = 5 contas com e = 0,9):

| Produtividade | 1 conta | 2,55 | 4,5 |
|---|---|---|---|
| 2 | **609** | 239 | 135 |
| 4 | **305** | 119 | 68 |
| 6,2 | 197 | 77 | 44 |
| 12,4 | 98 | 39 | 22 |
| 20,7 | 59 | 23 | 13 |

**Produtividade mínima para caber em 306 h:** 4,16 (pessimista, 1 conta), 3,98 (central), 3,80 (otimista). Com 1 conta e produtividade ≤ 4/h **não cabe**; com 2,55 contas efetivas cabe até ≈ 1,6/h.

Limitações do modelo: ganho por conta assumido aditivo (a corrida colega não estava limitada por cota; o limite real pode ser latência, concorrência ou CPU); ignora a cauda de repositórios com milhares de PRs e esperas por limites secundários.

| Pergunta | Resposta |
|---|---|
| O pool basta? | Sim. Só deixa de bastar se `pT6` < ≈ 2,5% (1.274 ÷ (54.524 × 0,93)) |
| O trabalho de API cabe? | **Depende** de produtividade e contas: cabe se ≥ ≈ 4,2/h por conta efetiva |
| O trabalho local cabe? | Cabe com ≥ 4 núcleos e gate S1 ativo; sem gate, ≥ 8 núcleos. Tempo por snapshot desconhecido |
| 1.000 elegíveis às RQs estruturais? | Não é meta. RQ3 ≈ 65 a ≈ 476 |
| A meta garante poder? | **Não.** A RQ4 pode ficar inconclusiva ou exploratória |
| O que invalida o plano? | produtividade < 4,2/h por conta efetiva; < 1 conta efetiva; fail-fast repetido por defeito de código; cauda de repositórios grandes consumindo a cota |

### 4.5 Ordem global e regra de parada

- **Ordem global única:** `SHA-256(semente 42 ‖ repo_id)` sobre as listas TS e Python unidas (a proporção de linguagens segue a das listas: ≈ 37% TS, 63% Python). Cotas por linguagem são decisão humana [H-4].
- **Parada por prefixo:** seja `K` o menor prefixo da ordem em que o nº de decisões finais `ELEGIVEL` chega a 1.000. A coleta fecha quando **todos os repositórios do prefixo estão em estado final** (incluindo os lentos e os do passe final). Repositórios fora do prefixo ficam de fora mesmo que tenham terminado antes. Incluir por **ordem de término** sub-representaria repositórios grandes (demoram mais) e é proibido.
- Se o prazo (06/11) chegar antes, o conjunto é o prefixo totalmente resolvido até então; o número de aprovados é reportado como alcançado. Também para se a lista se esgotar.

### 4.6 Projeção por RQ em 1.000 aprovados (estimativa, nunca resultado)

| | Pessimista | Central | Otimista |
|---|---|---|---|
| **RQ1** | 1.000 | 1.000 | 1.000 |
| RQ2 (≥ 8 módulos) | 20 | 112 | 333 |
| **RQ3** | **65** | **225** | **476** |
| RQ4 (A2) | 10 | 79 | 286 |
| MDE da RQ4, ICC 0,1 / 0,3 / 0,5 (m = 5 / 7 / 9 pares válidos médios) | 0,50 / 0,61 / 0,69 | 0,165 / 0,218 / 0,259 | 0,081 / 0,112 / 0,136 |

No pessimista, RQ4 (10) e RQ2 (20) não sustentam inferência: é **limitação a reportar**, não motivo para relaxar critério. Sob critérios mais estritos (aprovado exige ≥ 30 humanos; S1 ≥ 5 módulos) a RQ3 projetada é ≈ 80 / 255 / 504 por 1.000, mas exigiria 1.960 / 1.625 / 1.369 coletas completas (+54% / +33% / +18%) e 6.587 / 3.495 / 2.103 candidatos.

Poder de referência para RQ4 (MDE em |r|, 80% de poder, Holm de 2 testes, `m` = 12 pares, otimista): 20 repos 0,284/0,400/0,485; 50 repos 0,181/0,258/0,315; 100 repos 0,129/0,183/0,225; 200 repos 0,091/0,130/0,160 (ICC 0,1/0,3/0,5). Fórmula: `MDE ≈ tanh((z_α + z_β)/√(N_eff − 3))`, `z_α = 2,2414`, `z_β = 0,8416`, `N_eff = n·m/(1 + (m−1)·ICC)`. **A regra de rótulo de 7.1 usa o mesmo `N_eff`** (com α = 0,05 e o ICC medido): contar só o nº de repositórios exigiria ≥ 194 repositórios para qualquer rótulo além de "inconclusiva" e tornaria a RQ4 central (79) inconclusiva por construção.

### 4.7 Trabalho local (extração)

`finais` = snapshot final em quem passa T6 e o gate (`coletas × g`); `intermediários` = 14 por repositório que passa S1/S2 e ≥ 30 humanos.

| | Pessimista | Central | Otimista |
|---|---|---|---|
| Finais medidos | 828 | 914 | 989 |
| Repos com intermediários | 75 | 248 | 500 |
| Snapshots intermediários | 1.046 | 3.465 | 6.997 |
| Núcleo-h a 60 s / 180 s / 300 s | 31 / 94 / 156 | 73 / 219 / 365 | 133 / 399 / 666 |
| 4 / 8 / 16 núcleos a 300 s | 39 / 20 / 10 h | 91 / 46 / 23 h | 166 / 83 / 42 h |

Sem o gate S1 (se `docs/modulos.md` atrasar e só S2 filtrar), os intermediários sobem para 11.596 / 12.798 / 13.845; a 180 s são 621 / 686 / 742 núcleo-h; a 300 s e 4 núcleos o otimista chega a ≈ 309 h, **acima** das 306 h. Disco e banda: desconhecidos.

---

## 5. Descoberta

### 5.1 Problemas da descoberta antiga

`stars ≥ 50` define uma **população** (viés de popularidade), não só um filtro; a consulta antiga trazia `archived:false`, o que elimina de saída o que esta versão considera válido; 45,8% das reprovações antigas foram só por poucos PRs (a lista tem muito candidato inviável, não falta candidato); as listas mudaram de tamanho sem causa registrada.

### 5.2 Decisão [P]

| Rodada | Consulta | Quando entra |
|---|---|---|
| **R1** (obrigatória) | TS/Python, `stars ≥ 50`, **sem** `archived:false`, fatias por criação × estrelas com < 1.000 resultados cada (fatia maior é subdividida) | sempre |
| **R2** (reserva, pré-declarada) | idem, `stars 20–49` | se a lista R1 estiver > 80% processada sem fechar 1.000 |
| **R3** (reserva) | idem, `stars 10–19` | após esgotar R2, mesmo gatilho |

Cada rodada é congelada em arquivo (hash, data, consulta) antes de ser processada; ordem por hash dentro da rodada; ordem entre rodadas fixa. Abrir R2/R3 é **operacional** e está declarado antecipadamente; não pode alterar critério. **R-PR (descoberta por atividade) está removida.**

**Declaração de população:** repositórios TypeScript/Python com estrelas ≥ 50 (R1) — e ≥ 10 se R2/R3 forem abertas —, com estrelas como estrato (`rodada` e `log(stars)` como covariáveis). Resultados reportados no conjunto e **por rodada**.

---

## 6. Matriz de RQs, hipóteses, métricas e janelas

### 6.1 Perguntas, hipóteses e estimandos

Esta é a fonte oficial das RQs e hipóteses. **Hipótese de pesquisa** (o que se espera), **H0/H1** (o que o teste decide), **resultado**, **decisão** e **interpretação** são coisas distintas: o resultado é a estimativa com IC; a decisão só existe para as confirmatórias e usa os rótulos de 7.1; a interpretação nunca é causal (decisão 13). Ausência de significância não é evidência de ausência: só "Nulo informativo" (IC inteiro dentro de ±SESOI) autoriza dizer que não há efeito relevante.

| RQ | Pergunta | Hipótese de pesquisa (direção e origem) | H0 / H1 estatísticas | Unidade | Classe |
|---|---|---|---|---|---|
| **RQ1-D** | Que fração dos PRs humanos mescla sem revisão, e como DR, TI, AR e NR se distribuem entre os repositórios? | **H1-D** (herda a H1 do GQM): a maioria dos PRs mescla com pouca ou nenhuma revisão. Descritiva: relata `1 − DR` por repositório (média, mediana, quartis) e agregada, sem rótulo de decisão. | não se aplica (estimação) | Repositório (período inteiro) | Descritiva |
| **RQ1-A** | A atividade de revisão do repositório varia com seu tamanho, nº de autores de PR, idade, linguagem e presença de CI? | **H1-A**: há associação, sem direção pré-fixada (não há teoria que justifique um sinal para cada par). | H0: ρ = 0 para cada par métrica × característica; H1: ρ ≠ 0. Sem decisão: reporta ρ, IC e `q_BH` | Repositório (período inteiro) | Exploratória |
| **RQ2-D** | Como o acoplamento entre módulos (`E_k`) evolui ao longo das janelas? | **H2-D** (herda a H2 do GQM, sem a cláusula "não linear"): `E_k` tende a crescer. Descritiva: tendência de Mann-Kendall por repositório com ≥ 8 snapshots, `q_BH`, e a fração de repositórios crescentes. | H0: sem tendência monotônica (por repositório) | Repositório × snapshot | Descritiva |
| **RQ2-A** | Módulos com maior atividade de revisão acumulada diferem em instabilidade `I`? | **H2-A**: há associação, sem direção (a relação entre revisão e a posição do módulo na dependência não tem sinal justificado). | H0: ρ meta-analítico = 0; H1: ≠ 0 | Módulo (revisão em 1.211 d; `I` no snapshot final) | Exploratória |
| **RQ3** | Dentro do repositório, módulos com maior atividade de revisão na janela têm menor probabilidade de alterar suas dependências para outros módulos nessa janela? | **H3 (C1)**: SAR residual maior → menor probabilidade de `churn_entre > 0` (**−**). Origem da direção: a premissa que o GQM declara (revisão mais robusta mantém o sistema mais organizado) e o resultado de Uchôa et al. (2020) para classes; é a premissa **testada**, não um fato. `churn_entre` mede volume de mudança nas arestas, não degradação: "Apoiada" quer dizer menos alteração. | H0: razão de chances por +1 DP de SAR residual = 1; H1: ≠ 1 (bicaudal); esperado < 1 | Módulo × par de snapshots de 90 d | **Confirmatória C1** |
| **RQ4** | Dentro do repositório, janelas com maior atividade de revisão precedem menor crescimento relativo das arestas entre módulos na janela seguinte? | **H4 (C2)**: `x_k` maior → `g_{k+1}` menor (**−**). O defasamento garante a precedência temporal (o crescimento de k não causa o `x_k`); o mecanismo supõe que a prática de revisão persiste de uma janela para a seguinte. A sensibilidade contemporânea (`x_{k+1}` × `g_{k+1}`) e o controle de `g_k` ficam ao lado. | H0: β padronizado = 0; H1: ≠ 0 (bicaudal); esperado < 0 | Repositório × janela de 90 d | **Confirmatória C2** (ou exploratória, pela regra 7.2) |

**Estimando de C1 e C2: intra-repositório.** O SAR residual é centrado em cada repositório (efeito fixo na regressão do PR), então as hipóteses H3 e H4 falam de **mais revisão do que o habitual naquele projeto**, não de repositórios que revisam mais do que outros. A comparação entre repositórios é a RQ1-A.

**Correspondência com o GQM** (`Artefatos/TI_GQM_atualizado(1).docx`; o GQM foi atualizado em 04/11/2026, H-10):

| GQM | v1.3 | O que mudou |
|---|---|---|
| RQ1 (distribuição por PR; H1: concentração) | RQ1-D e RQ1-A | a unidade passou de PR a repositório; o SAR por postos é quase uniforme por construção, então a concentração é lida em `1 − DR` e nas métricas brutas, não no SAR; a RQ1-A é nova |
| RQ2 (evolução do acoplamento por release; H2: cresce, não linear) | RQ2-D (e RQ2-A, nova) | releases saíram (decisão 14); a tendência é por janela de 90 d e só descritiva |
| RQ3 (SAR × ΔI por PR; H3: maior revisão → menor variação) | RQ3 (C1) | a unidade passou de PR a módulo × par; o desfecho passou de ΔI (quase sempre 0 no piloto) a `churn_entre` (C-01) |
| RQ4 (SAR do período × ΔI da release; H4: maior revisão → menor crescimento) | RQ4 (C2) | a janela é fixa de 90 d, a exposição é defasada e o desfecho é o crescimento relativo de `E_k` (C-02) |

**Siglas que mudaram de sentido.** No GQM, DR, TI e AR eram fatores **do PR** (comentários ÷ arquivos, iterações ÷ dias, arquivos discutidos ÷ alterados). No v1.3 esses fatores são `c_pr`, `i_pr`, `a_pr` (e `n_pr`) e **DR, TI, AR e NR são métricas do repositório** (6.3). "H1–H4" são as hipóteses (6.1); "H-1 a H-12" são decisões humanas (seção 12); "C1/C2" são os testes confirmatórios e "C-01…C-19" os registros de alteração; "R1/R2/R3" são rodadas de descoberta (5.2), e "R1…R13" na seção 11.1 são riscos.

### 6.2 Definições base

- **Autor humano:** autor do PR que não é bot, nem agente de IA, nem `ghost`. Bot = `__typename = Bot` **ou** login terminado em `[bot]` **ou** presente na lista versionada (versão + hash carregados no Preflight). A população principal exclui PRs de autor bot/IA. `DR_todos` (com bots) é sensibilidade.
- **Review humano válido:** de autor humano diferente do autor do PR, com `submittedAt ≤ mergedAt` e `< 2026-10-24T00:00Z`. `APPROVED` e `CHANGES_REQUESTED` sempre contam; `COMMENTED` conta com corpo não vazio ou ≥ 1 comentário inline; `DISMISSED` não conta. Reviews pós-merge são gravados à parte e não entram em métrica.
- **PR → janela:** por `mergedAt`.
- **Semântica *as-of*:** só eventos com timestamp `< 2026-10-24T00:00:00Z`, filtrados localmente. PR mesclado depois do corte é tratado como não mesclado.
- **Arquivo de produção:** TypeScript = `.ts .tsx .mts .cts` (exclui `.d.ts`); Python = `.py`. Exclui caminhos com `node_modules vendor dist build .venv venv __pycache__ third_party generated`, testes (`*.test.* *.spec.* test/ tests/ __tests__ conftest.py`), submódulos e arquivos `@generated`/`DO NOT EDIT` nas 5 primeiras linhas. Uma única classificação (`classify_file`) alimenta o SAR, o módulo de cada arquivo e o churn. Ela também deixa fora documentação, exemplos, scripts e CI, conforme `docs/modulos.md` (H-2). Limitação: o PR traz só caminhos, então o cabeçalho `@generated`/`DO NOT EDIT` não é visto na classificação do PR; esses arquivos só caem por nome ou pasta (`generated`, `__generated__`, `dist`, `build`, `.d.ts`, `_pb2.py`). O A2 do funil usa a mesma população do `x_k`: PR humano mesclado com ao menos um arquivo de produção.
- **Módulo:** conjunto de arquivos de produção sob um prefixo de caminho, conforme o layout do extrator, **congelado no snapshot final**, versionado em `docs/modulos.md` [H-2]. Módulo sem arquivo de produção num snapshot ⇒ `NA`, não 0. PR toca o módulo se altera ≥ 1 arquivo de produção sob o prefixo (renomeação usa o caminho novo).
- **Snapshot Sₖ:** último commit da cadeia *first-parent* da branch padrão com data de commit `< Tₖ` (UTC) (ou a variante por `history(until:)` da seção 3.8). Snapshot final = 2026-10-24T00:00Z.
- **Aresta:** import resolvido arquivo→arquivo entre arquivos de produção. `entre` = origem e destino em módulos diferentes; `dentro` = mesmo módulo. Renomeações entre snapshots por `git diff -M` (similaridade ≥ 50%) antes de qualquer diferença de arestas.

### 6.3 Métricas

**Repositório (RQ1; população principal):**
- **DR** = (PRs mesclados de autor humano com ≥ 1 review válido) ÷ (PRs mesclados de autor humano no período). Denominador 0 ⇒ `NA`.
- **TI** = mediana, em horas, de `createdAt` até o primeiro review válido, sobre PRs revisados. 0 revisados ⇒ `NA`.
- **AR** = (nº de reviews válidos) ÷ (nº de PRs revisados); cada submissão conta.
- **NR** = nº de revisores humanos distintos nos reviews válidos do período.
- **NR por 100 PRs** = 100 × NR ÷ (PRs mesclados de autor humano): NR cresce com o nº de PRs por construção, então a associação de NR com tamanho e autores é lida também nesta forma.
- **Características pré-listadas:** `log(LOC de produção no snapshot final)`, `log(nº de autores humanos de PR no período)` (**não** é o nº de contribuidores: o GitHub não o entrega à parte; uma coleta nova seria necessária), idade em anos em 2026-10-24, linguagem (indicadora TypeScript), presença de CI (arquivo de CI na raiz **na data da coleta**, não ao longo do período). Covariáveis informativas adicionais: `arquivado_em_coleta`, `template`, `share_lang`, `stars`, `rodada`.

**PR, módulo e repositório×janela:**
- **SAR do PR** (nível de atividade de revisão, de 0 a 1) = **média ponderada** de 4 ranks percentis `(r−1)/(n−1)` (empate = média dos ranks), com os pesos e as justificativas da tabela abaixo: `c_pr` = comentários humanos (inline + corpo de review + conversa), excluindo autor e bots, pré-merge, ÷ nº de arquivos de produção alterados (≥ 1); `i_pr` = commits após o primeiro review válido ÷ max(dias abertos, 1); `a_pr` = arquivos de produção discutidos ÷ alterados; `n_pr` = nº de revisores humanos distintos. A **população de ajuste dos ranks** é fixada na etapa 8: PRs da população principal com ≥ 1 arquivo de produção, de todos os repositórios elegíveis a RQ2, RQ3 ou RQ4; gravada antes de qualquer teste. Sensibilidades: ranks dentro de cada repositório; **média simples** (0,25 para cada fator); retirada de um fator por vez (os ranks são gravados, então sai sem nova coleta).

  **Pesos do SAR [P], com justificativa** (soma 1; congelam com o `revarq.toml`, seção `[study.sar]`; cada peso exige o seu motivo):

  | Fator | Peso | Justificativa |
  |---|---|---|
  | `c_pr` comentários | 0,30 | o vestígio mais direto de exame da mudança; é também o que mais acontece e o mais fácil de inflar (revisor prolixo, conversa de ida e volta), por isso não passa de 0,30 |
  | `a_pr` abrangência | 0,30 | amplitude do exame; limitada a [0, 1] por definição e não cresce com a quantidade de comentários nem com rebase |
  | `n_pr` revisores | 0,25 | olhares independentes sobre a mesma mudança; em repositório pequeno reflete mais o tamanho da equipe do que o cuidado, e quase todo PR tem 0 ou 1 revisor |
  | `i_pr` iterações | 0,15 | mostra que a revisão mexeu no código, mas é o mais ruidoso (o autor também empurra commits; o rebase reescreve `committedAt`) e é zero na maioria dos PRs, então discrimina pouco |

  O rank já tira a escala dos fatores; o peso é o que diz, de forma explícita e auditável, que o fato frequente (comentários) não deve sobressair ao raro (iterações) só por acontecer mais.
- **SAR residual do PR:** resíduo do OLS de `SAR` sobre `log1p(linhas alteradas)`, `log1p(arquivos de produção)`, nº de módulos tocados e efeito fixo de repositório. Tipo de PR só como sensibilidade. Por causa do efeito fixo, o resíduo tem média zero em cada repositório: as hipóteses H3 e H4 são **intra-repositório** (6.1). O SAR mistura incidência (PR sem revisão ocupa os menores postos) e intensidade da revisão; `x_k` herda essa mistura.
- **SAR do módulo na janela k:** média do SAR dos PRs mesclados na janela k que tocam o módulo. **SAR encolhido** = encolhimento empírico-Bayes com `μ` e `τ²` centrados por repositório. `NA` com < 3 PRs.
- **`x_k`** = média do SAR residual dos PRs mesclados na janela k; válido com ≥ `n_min` PRs revisados na janela. Essa regra seleciona janelas pela quantidade de revisão (a exposição): restringe a faixa de `x_k` e a generalização, mas não enviesa a inclinação se o modelo estiver correto.
- **I de Martin** = Ce/(Ca+Ce) por módulo, em snapshot; Ca e Ce contam **módulos distintos**. `Ca+Ce = 0` ⇒ `NA`. **ΔI(módulo)** = `I_b − I_a`, **secundário** da RQ3. **ASI** (média de `I` dos módulos com `I` definido) e ΔI do repositório (`ASI_b − ASI_a`) são **descritivos**: nenhuma hipótese ou análise do v1.3 os usa, e saíram do plano estatístico.
- **Fronteira `b`** = nº de arestas `entre` que entram no módulo ou saem dele. **`E_k`** = nº de arestas `entre` no snapshot `S_k` = (Σ b)/2.
- **`churn_entre(m, a→b)`** = |diferença simétrica| das arestas `entre` com origem em arquivos do módulo *m* entre os snapshots *a* e *b*, após o mapeamento de renomeações. `churn_total` soma as `dentro`. Desfecho principal da RQ3 = `churn_entre`. **`churn_adicionado`** = |arestas `entre` com origem no módulo presentes em *b* e ausentes em *a*|, a metade do `churn_entre` que **cria** acoplamento (secundário da RQ3: separa criar de remover). `churn_entre` só vê arestas de saída do módulo; entradas novas vindas de outros módulos ficam fora (limitação declarada).
- **Crescimento relativo (RQ4):** `g_{k+1} = (E_{k+1} − E_k)/E_k`, com `E_k > 0`. `E_k = 0`, snapshot ausente ou cobertura < 90% ⇒ `NA`. Truncado em p1/p99 dos pares analisáveis da RQ4. Sensibilidades: sem truncar, p5/p95, `log(E_{k+1}/E_k)`.

**Indisponibilidade (lista completa):** denominador 0; `b_ant`/`E_k` = 0; `Ca+Ce` = 0; 0 PRs revisados (TI/AR); < 10 PRs revisados em repo×janela (RQ4); < 3 PRs em módulo×janela (RQ2/RQ3); módulo ausente no snapshot; snapshot com cobertura de parse < 90%; extrator falhou; PR truncado ou inconsistente. Unidade indisponível sai do teste e é **contada por motivo**, sem imputação.

### 6.4 Janelas temporais

**H-13 e as janelas.** A idade mínima não altera o calendário: ele continua global (comparabilidade entre repositórios). O que varia por repositório é só quais das 13 janelas são **válidas** (N2): um repositório criado em 2024-10-24, o mais jovem aceito, só tem exposição nas janelas 6 a 13 e fica com 7 pares (k = 6…12), acima de `k_min` = 4; um criado depois de 2026-03-17 não chega a `k_min` e reprova A2 (RQ4), mantendo as outras RQs.

Período comum **2023-07-01 a 2026-10-23, inclusive**. Intervalos `[início, fim)` em UTC; corte `2026-10-24T00:00:00Z`. 1.211 dias = 3×365 + 1 + 115; 13 janelas de 90 d = 1.170 d; sobram **41 d**.

| k | Início (incl.) | Fim (excl.) |
|---|---|---|
| 1 | 2023-07-01 | 2023-09-29 |
| 2 | 2023-09-29 | 2023-12-28 |
| 3 | 2023-12-28 | 2024-03-27 |
| 4 | 2024-03-27 | 2024-06-25 |
| 5 | 2024-06-25 | 2024-09-23 |
| 6 | 2024-09-23 | 2024-12-22 |
| 7 | 2024-12-22 | 2025-03-22 |
| 8 | 2025-03-22 | 2025-06-20 |
| 9 | 2025-06-20 | 2025-09-18 |
| 10 | 2025-09-18 | 2025-12-17 |
| 11 | 2025-12-17 | 2026-03-17 |
| 12 | 2026-03-17 | 2026-06-15 |
| 13 | 2026-06-15 | 2026-09-13 |
| resto | 2026-09-13 | 2026-10-24 (41 d) |

**Snapshots:** S₀…S₁₃ (T₀ = 2023-07-01 … T₁₃ = 2026-09-13; **14 snapshots**) e o final S₁₄ (2026-10-24T00:00Z).

| RQ | Período | Unidade |
|---|---|---|
| RQ1 | 1.211 d | repositório |
| RQ2 | revisão acumulada em 1.211 d; estrutura no snapshot final | módulo |
| RQ3 | 13 pares (Sₖ₋₁, Sₖ) de 90 d; o par final de 41 d é só sensibilidade (churn por dia) | módulo × par |
| RQ4 | 13 janelas de revisão; snapshots S₀…S₁₃ | repositório × janela |

O fim é 2026-10-23, sem fim alternativo; o filtro *as-of* local garante que dados posteriores nunca entram, portanto **o início da coleta pode atrasar sem alterar resultados**. A janela de 90 dias é mantida (30/60 dias piorariam a confiabilidade da exposição); se a confiabilidade for insuficiente, o resultado é o rebaixamento da RQ4, **não** a troca de janela.

**Estrutura da RQ4:** 12 pares (x_k, g_{k+1}), k = 1…12; a janela 13 só fornece `x₁₃` (entra na sensibilidade contemporânea `g₁₃`). Par válido: `x_k` válido e `g_{k+1}` definido (`E_k > 0`, cobertura ≥ 90% nos dois snapshots). Repositório elegível à RQ4 (A2) com ≥ `k_min` pares válidos; os pares **não precisam ser consecutivos**.


### 6.5 Matriz de rastreabilidade

| RQ / hipótese | Variáveis (resposta ← explicativa; controles) | Métrica | Unidade e elegibilidade | Dados necessários | Método (7.1) | Conclusão sustentável | Principais ameaças |
|---|---|---|---|---|---|---|---|
| RQ1-D / H1-D | `1 − DR`, TI, AR, NR | DR, TI, AR, NR (6.3) | repositório; N1 RQ1 (A1 ≥ 20) | PRs mesclados, reviews válidos, autor | descritivas e fração agregada | quanto da atividade é nula ou baixa, por repositório | revisão fora do GitHub não é vista; DR conta só reviews formais |
| RQ1-A / H1-A | {DR, TI, AR, NR, NR/100 PRs} ← {log LOC, log autores de PR, idade, TS, CI} | idem | idem | LOC do snapshot final, metadados | Spearman, IC por bootstrap de repositórios, `q_BH` | associação marginal, sem controle mútuo | 24 testes marginais; características colineares; CI medido na coleta |
| RQ2-D / H2-D | `E_k` ← tempo | `E_k` (arestas `entre`) | repositório elegível à RQ4, ≥ 8 snapshots | 14 snapshots | Mann-Kendall + `q_BH` | forma da evolução de cada repositório | cobertura de parse varia por snapshot; layout congelado no final |
| RQ2-A / H2-A | `I` ← SAR encolhido (período) | SAR encolhido, `I` de Martin | módulo com ≥ 3 PRs; repositório com ≥ 8 módulos com SAR e `I` | SAR por módulo, arestas do snapshot final | Spearman por repositório + efeitos aleatórios; parcial por `log(arquivos)` e `log(PRs)` | associação, sem direção | tamanho e atividade do módulo confundem; módulos do mesmo PR compartilham exposição |
| RQ3 / H3 (C1) | `churn_entre > 0` ← SAR residual do módulo; `log(arquivos em S_{k−1})`, `log(PRs do módulo)`, linguagem | SAR residual, `churn_entre` | módulo × par com ≥ 3 PRs, módulo nos dois snapshots; N1 RQ3 | PRs por módulo, arestas de S_{k−1} e S_k, renomeações | logística, erro padrão agrupado (CR1), *wild bootstrap* < 50 repositórios | associação intra-repositório com **menos alteração**, não com melhor design | volume de mudança, commits fora de PR, prevalência do desfecho, saturação |
| RQ4 / H4 (C2) | `g_{k+1}` ← `x_k`; `log E_k`, `log(PRs)_k`, linguagem | `x_k`, `g_{k+1}` | repositório × janela com `x_k` válido e `g_{k+1}` definido; ≥ `k_min` pares (A2) | PRs por janela, `E_k` em 14 snapshots | modelo misto; OLS agrupado ao lado | associação intra-repositório defasada | persistência do crescimento, regressão à média, poucos repositórios, confiabilidade de `x_k` |

---

## 7. Plano estatístico pré-registrado

### 7.1 Regras

| Item | Regra |
|---|---|
| α e família | α = 0,05 bicaudal. Família confirmatória = {C1 (RQ3-A), C2 (RQ4)}, correção de **Holm**. RQ1, RQ2 e o resto = exploratório, com IC de 95% e coluna `classe`. |
| SESOI [P] | `|β padronizado| ≥ 0,10`; logística: razão de chances por +1 DP de SAR residual ≥ 1,20 ou ≤ 0,83. Convenção (efeito pequeno), não empírica. |
| **RQ1** | **D:** descritivas de DR, TI, AR, NR e `1 − DR` (por repositório e agregada). **A:** Spearman entre {DR, TI, AR, NR, NR/100 PRs} e as características da 6.3 (com a indicadora de linguagem e de CI, o Spearman equivale ao Mann-Whitney). IC por *bootstrap* de repositórios (B = 2.000, semente 42) e **`q_BH`** dentro de cada conjunto de testes. Sensibilidade no código: elegíveis só com A1 ≥ 30. Sem arquivados, sem templates, por rodada e `DR_todos` são sensibilidades pós-coleta (7.3). |
| **RQ2** | **A:** Spearman SAR encolhido × `I`, por repositório com ≥ 8 módulos válidos (SAR encolhido e `I` definidos). Meta-análise de efeitos aleatórios (z de Fisher, pesos `n−3`, DerSimonian–Laird), I² e estrato por linguagem. Sensibilidades: `b` no lugar de `I`; Spearman parcial controlando `log(arquivos do módulo)` e `log(PRs do módulo)`. **D:** Mann-Kendall de `E_k` (≥ 8 snapshots) por repositório, descritivo, com `q_BH`. |
| **RQ3 (C1)** | Erro padrão agrupado por repositório (**CR1**, t com G−1 gl; *wild cluster bootstrap* de escore se < 50 clusters, e é o p dele que entra em Holm). **Parte A (principal):** logística de `churn_entre > 0` sobre SAR residual do módulo + `log(arquivos do módulo em S_{k−1})` + **`log(PRs do módulo na janela)`** + linguagem. **Guarda de viabilidade** (tabela `prevalencia`): prevalência de `churn_entre > 0` entre 10% e 90% e ≥ 10 eventos e 10 não eventos por parâmetro; fora disso o resultado é reportado como "inconclusiva" (nunca se troca o modelo). Parte B: OLS de `log churn_entre | > 0`. Secundários: ΔI, `churn_total` e as **arestas adicionadas** (logística e magnitude). Sensibilidades: exposição defasada, SAR encolhido, par final de 41 d, sem cada linguagem. `so_revisados` e `sem_bots` não se aplicam (a população principal já exclui bots; `DR_todos` é a sensibilidade de 6.2). |
| **RQ4 (C2)** | Modelo misto: `g_{k+1} ~ x_k + log E_k + log(nº PRs)_k + linguagem + (1\|repo)`, `g` truncado em p1/p99. Sensibilidades: sem truncar, p5/p95, `log(E_{k+1}/E_k)`, **exposição contemporânea** (`x_{k+1}` × `g_{k+1}`), **controle de `g_k`**, sem cada linguagem, e o **OLS com erro padrão agrupado** por repositório (a referência quando há < 50 repositórios, já que o p de Wald do misto é otimista com poucos grupos). AR(1), SAR encolhido e ranks por repositório são sensibilidades pós-coleta (7.3). A tendência de `E_k` é a RQ2-D. |
| Poder | Antes da inferência: MDE (80%, α = 0,05) com o **n efetivo do delineamento** `N_eff = n / (1 + (m − 1)·ICC)`, `m = Σn²/Σn` (tamanho médio ponderado do repositório), ICC(1) **do desfecho entre repositórios medido nos dados finais**, e nunca abaixo do nº de repositórios. C2: |ρ| mínimo detectável; C1: log da razão de chances por DP mínimo detectável, `(z_α + z_β) / √(N_eff·p·(1−p))`, com `p` a prevalência. MDE > 2×SESOI ⇒ o resultado só pode ser "inconclusiva". |
| Rótulos | Apoiada · Contrária · Nulo informativo (IC dentro de ±SESOI) · Inconclusiva. Nunca "refutada". |
| Dependência | Repetições do mesmo repositório não são independentes: erro padrão agrupado (C1), intercepto aleatório (C2) e bootstrap de repositórios (RQ1). O n efetivo do poder é `N_eff` acima; a dependência temporal entre janelas do mesmo repositório (C2) é checada pelo OLS agrupado e por `g_k`. Toda tabela traz `n_repos`, método e IC; cada conclusão cita a unidade. |

### 7.2 Confiabilidade da RQ4 (regra de análise, aplicada com os dados reais)

Substitui a calibração por ensaio. Aplicada **depois da coleta e antes de qualquer teste das RQs**. ICC(1) unidade-média, sobre `SAR` dos PRs dentro de repo×janela, centrado por repositório, semente 42. `R = n·ICC/(1 + (n−1)·ICC)`, com `n` = mediana de PRs das unidades válidas.

| Resultado | Ação |
|---|---|
| **R ≥ 0,5** | RQ4 confirmatória |
| **0,3 ≤ R < 0,5** | confirmatória, com declaração explícita de atenuação |
| **R < 0,3** | **RQ4 exploratória**; C2 sai da família (Holm passa a 1 teste) |
| Poder | RQ4-elegíveis insuficientes para MDE ≤ 2×SESOI ⇒ rótulo "inconclusiva" ou exploratória; **nunca** se relaxa critério |

### 7.3 Sensibilidades pré-declaradas (substituem a calibração prévia)

Os limiares alternativos abaixo são reavaliados **depois da coleta**, sobre a evidência bruta já gravada, e reportados ao lado do resultado principal: T6/A1 ≥ 30 para todas as RQs; S1 ≥ 5 módulos; `n_min` = 8 e `k_min` = 3 na RQ4; S2 com não resolvidas ≤ 30%; exclusão dos arquivados e templates; exclusão dos marcados por U3; SAR de média simples e SAR sem um dos fatores. Nenhum deles muda o conjunto principal. Elevar limiar não exige nova coleta; **baixar** T6/A1 abaixo do congelado exigiria coletar repositórios rejeitados cedo e só é possível por nova versão antes do primeiro pedido.

---

## 8. Execução, monitoramento e contingências

### 8.1 Regras de execução

- **Barato antes de caro**, por recurso (seção 3.6).
- **Ordem:** `SHA-256(semente 42 ‖ repo_id)`; lista congelada; ampliar a lista nunca reordena o já avaliado.
- **Partição por membro:** `hash(sal_membro ‖ repo_id) mod 5`. Atribuição de pista usa **outro** sal.
- **Fail-fast:** (a) 5 unidades consecutivas com a mesma classe de erro técnico → aborta; (b) janela das últimas 50 unidades com ≥ 10 falhas técnicas → aborta; (c) por repositório, > 5% de PRs descartados → unidade `FALHA`. Etapa com entrada > 0 e saída 0 sem descartes registrados é **falha**.
- **Retomada:** progresso por unidade, reconstruído do banco, nunca da memória. `--pistas=1` é suportado e é a referência de determinismo.
- **Concorrência [P]:** uma pista por token; 1 requisição em voo por conta; search com *token bucket* cujo limite é **lido** de `GET /rate_limit`; pool de clone/parse ≤ min(núcleos − 2, 4) (ajustável ao hardware real); escrita SQLite por thread única.
- **Reatribuição:** se todas as pistas de um membro morrem, a partição fica `bloqueada`; só humano reatribui, com registro em `reatribuicoes`.
- **Implementação (auditada em 2026-10-16):** a pista é por **conta**: tokens da mesma conta dividem um orçamento e uma pista, e o segundo token só assume se o primeiro for recusado (401); `threads_per_token` threads por pista, com 1 requisição em voo por conta. A pausa é por piso, não por reserva do custo máximo: `rate_limit_floor = 500` (10% de 5.000 pontos). Uma unidade cujos pedidos provocam limite 10 vezes falha e sai da fila; uma pista parada por mais de 5 min deixa uma pista de reserva assumir.
- **Multithreading por token:** cada token = 1 thread, fila, sessão HTTP, contador de cota e backoff próprios; estado compartilhado proibido, exceto a fila para o escritor único e o `OrcamentoConta`, que **reserva o custo máximo e reconcilia** com `rateLimit { cost remaining resetAt }`, pausando em reserva de 10% [P]. Mais pistas na mesma conta não aumentam a vazão. 401 → `pista_morta`, pendentes redistribuídos dentro do mesmo membro. Token só em variável de ambiente/cofre; logs usam `token_id` e `account_id`.

### 8.2 Contrato de persistência e idempotência

- **Gravação por chave, sem apagar linha de outra chave:** `evidencia_bruta`, `avaliacao` e `candidatos_decisao` são gravadas com `INSERT OR REPLACE` na chave natural, então repetir a mesma observação ou reavaliar a mesma versão **substitui** a linha (idempotência); nunca se apaga uma chave diferente, e reavaliar com `versao_criterio` nova acrescenta linhas. O histórico de tentativas (cada `FALHA` antes do passe final) fica em `funil_evento`, que tem `tentativa` na chave. Os itens abaixo devem ser lidos assim.
- **`evidencia_bruta`**: append-only; chave `(repo_id, recurso, escopo, hash_requisicao, formato)`, sem `versao_criterio`; guarda `observado_em`.
- **`avaliacao`**: append-only; chave `(repo_id, criterio, versao_criterio, escopo)`. A decisão por RQ é visão derivada.
- **Cache em disco:** chave `(repo_id, recurso, intervalo, página, hash_do_documento, formato)`, nunca cursor opaco; gravação atômica; formato anterior recusado; diretório novo a cada coleta.
- **Escritor único:** a unidade termina em **uma transação**; SQLite em WAL; leitores somente leitura.
- **Garantia:** nenhum resultado persistido é duplicado e nenhum resultado muda ao retomar; repetições após queda limitam-se às unidades em voo.
- **Reavaliação** por nova `versao_criterio` reusa a evidência bruta sem rede.
- Cada linha carrega `execucao_id`, `run_id`, `commit_revarq`, `arvore_limpa`, `hash_config`, `token_id`, `account_id`.

### 8.3 Instrumentação (`funil_evento`, `etapa_resumo`)

`funil_evento`, uma linha por (repositório, etapa, tentativa): `repo_id`, `etapa`, `rodada`, `resultado` (`PASSA/REPROVA/INDET/FALHA/FP`), `motivo`, `valor_observado`, `limiar`, `versao_criterio`; `t_inicio`, `t_fim`, `espera_ratelimit_s`; `req_graphql`, `pontos_graphql`, `req_rest`, `req_search`, `bytes_git`, `cpu_s`, `disco_mb`; `trabalho_apos_descarte`; `run_id`, `execucao_id`, `token_id`, `account_id`. `etapa_resumo` (derivada): entrada, PASSA, REPROVA, INDET, FALHA, tempo, pontos, req, CPU, `custo_por_elegivel`.

### 8.4 Monitoramento (relatório automático por lote de 50 e a cada hora)

| Indicador | Uso |
|---|---|
| Descobertos, processados, aprovados, pendentes, em processamento, concluídos | progresso |
| Aprovação por etapa e por linguagem | confronta `pT6`, `g`, `pS`, `pA2` com as premissas |
| Tempo por etapa, separando espera de cota de trabalho | gargalo |
| **Coletas completas/h por conta** e snapshots/h por núcleo | **produtividade real**, a incógnita central |
| Requisições, pontos, `remaining`, esperas, falhas por classe, retentativas | folga e saúde |
| `trabalho_apos_descarte` | desperdício |
| Subtotais `A_RQ2`, `A_RQ3`, `A_RQ4` e MDE implícito | poder |
| **Projeção:** `horas_restantes = (1.000 − aprovados) ÷ taxa_6h` vs. horas úteis restantes | diferença necessária × real |

Relatório final com 7 quadros: funil por etapa; rejeições por critério; indeterminados e falhas por classe; aproveitáveis por RQ (quadro de fluxo); custo gasto em repositórios não elegíveis a RQ nenhuma; tempo por etapa; projeção de término.

### 8.5 Contingências (em ordem; nenhuma altera critério)

| Condição | Ação |
|---|---|
| Fail-fast acionado, `persistidos = 0` ou classe de erro repetida | interrompe, corrige o **defeito de código**, retoma (idempotente) |
| Produtividade < limiar mínimo da 4.4 para as contas efetivas | operacional: aumentar pistas, contas e núcleos; reduzir ociosidade |
| Ramo local atrasado em relação ao Q | aumentar pool de extração; não pular repositórios |
| Lista R1 > 80% processada sem fechar 1.000 | abrir R2 (pré-declarada) |
| Projeção > horas úteis restantes **e** ações operacionais esgotadas | **H-6** (decisão humana pré-declarada): estender prazo, aceitar menos que 1.000, ou autorizar L-primeiro (H-7). Nenhum limiar é relaxado |
| 06/11 | passe final; relatório de atrito; fecha o prefixo resolvido |

### 8.6 Operacional × metodológico (firewall)

| Pode mudar durante a coleta, com registro em `config_efetiva` (hash e `run_id`) | Proibido durante a coleta (exige nova versão, e só antes do primeiro pedido) |
|---|---|
| nº de pistas, pool, lote de aliases, timeouts, backoff; abrir R2/R3; reprocessar `FALHA`/`INDETERMINADO`; escolher entre caminhos que produzem o mesmo dado | qualquer limiar (T6, A1, A2, S1, S2), definição de módulo/snapshot/janela, inclusão ou remoção de critério, população declarada, ordem global |

---

## 9. Sem fase piloto: Preflight, pré-requisitos e testes

### 9.1 Preflight (única verificação antes da coleta; técnica, obrigatória)

Aborta com código 2 e não grava nada no conjunto de dados em caso de qualquer falha:

1. Configuração válida, hash registrado, árvore git limpa, `commit_revarq`, versões de `git`, `node` (22), `uv`, Python 3.12 e extratores.
2. Para cada token: `viewer { login databaseId }` → `account_id` derivado da API; conta repetida entre membros aborta. `GET /rate_limit` grava os limites.
3. Lista de bots e agentes carregada com versão e hash.
4. Disco livre e `cpu_count` registrados; abaixo do mínimo configurado aborta.
5. **Teste de fumaça:** 1 repositório pequeno e 1 PR reais; exige `persistidos > 0` e zero descartes. Resultado em banco temporário separado, que **não entra** no conjunto de dados.
6. **Validação da persistência:** escrita, leitura de volta, integridade do SQLite em WAL e retomada após interrupção simulada, sobre uma tabela de teste descartável.
7. Trava exclusiva da pasta de dados (`.lock` com PID); segunda instância → código 2.
8. Capacidades opcionais (lote de T6, snapshot por API, L1) só são usadas se já implementadas **e** confirmadas por uma chamada; senão roda a implementação básica.

O Preflight **não é piloto**: não calibra limiar, não mede taxa de aprovação, não altera parâmetro científico; só impede defeitos de código como o `Expected NAME` e escolhe entre caminhos equivalentes.

### 9.2 Pré-requisitos reais para iniciar

| # | Pré-requisito | Por quê | Verificação |
|---|---|---|---|
| P1 | **Decisões H-1 e H-2** (seção 12) | congelamento; nenhum limiar muda depois do primeiro pedido | hash do `revarq.toml` congelado |
| P2 | **`docs/modulos.md`** versionado | define S1, `b`, `I`, churn e o gate do ramo local | arquivo referenciado na config |
| P3 | **Lista de bots e agentes** com versão e hash | A1 conta autores humanos | Preflight |
| P4 | **≥ 1 token válido** e mapa token→conta→membro | define a folga | Preflight |
| P5 | **≥ 4 núcleos** por máquina de extração, disco e banda; Node 22 e mesmo commit em todas as máquinas | trabalho local (4.7) | Preflight; `arvore_limpa` e `commit_revarq` iguais |
| P6 | Código mínimo com testes automatizados verdes | evitar defeito de consulta | CI |
| P7 | Decisão sobre os 46 repositórios do piloto antigo (H-5) | independência | contagem removida no log |

**Código mínimo obrigatório:** Preflight; descoberta e lista congelada; T1/T2/T5/T6; coleta de PRs com QC, reparo e fail-fast; persistência (evidência bruta append-only, escritor único, retomada); ordem por hash e parada por prefixo; orçamento por conta; ramo local (fetch/clone, extrator, S1/S2, 14 snapshots); elegibilidade derivada; `funil_evento` e relatório de monitoramento.

**Opcionais (não bloqueiam):** T6 em lote; snapshots por API; L1; R2/R3; antecipação do início com complemento incremental; código de métricas e análise (necessário até 13/11, não para iniciar).

### 9.3 API simulada e testes obrigatórios (sem dados reais)

Servidor falso com respostas gravadas e injeção de falhas (401/403/404/429/5xx/timeout/corpo inválido, repositório com > 1.000 PRs, cabeçalhos de rate-limit). Os testes de determinismo, independência e tri-estado **só rodam contra ele**.

**Técnicos (bloqueiam o go/no-go):** reconciliação do funil (`entrada = PASSA + REPROVA + INDETERMINADO + FALHA + FALHA_PERSISTENTE`); morte e retomada sem duplicar nem alterar; tabela HTTP→estado; dedup por nome e ID; T-hash (1.000 IDs, sem pistas vazias, sais independentes); fatia > 1.000 subdividida; partição (união = lista, interseção = ∅); fail-fast (a, b, c); uma thread por token; independência entre pistas; orçamento por conta; escritor único (zero `database is locked`); determinismo 1 pista × N pistas; segredos (padrões `ghp_ gho_ ghu_ ghs_ ghr_ github_pat_` e o valor literal de cada token em logs, banco, cache, tracebacks, `.git/config`); clone sem token; consolidação recusa divergência de `hash_config`/`versao_criterio`; orquestrador (códigos de saída 1 e 2, segunda instância, `SIGTERM`); documentos GraphQL validados por parser; **parada por prefixo com término fora de ordem**; interrupção e retomada com exportação idêntica por hash.

**Metodológicos:** T-janela-borda (PR em 12/09 23:59Z e 13/09 00:00Z; 13 janelas = 1.170 d dentro de 1.211 d; resto = 41 d); T-asof (23/10 23:59Z incluído, 24/10 00:00Z excluído); T-pares (par = `x_k` válido e `g_{k+1}` definido, `k` de 1 a 12, sem exigir janelas consecutivas: `x_k` válidos em {1,3,5,7} com `g` definido em todos → 4 pares; `x_k` válidos em {1,2,3,4} com `g_5` indefinido → 3 pares; k = 13 sem desfecho no primário); fórmulas (DR, TI, AR, NR, SAR, I, ΔI, churn, crescimento) com fixtures; T-zero (→ `NA` com motivo); review (`COMMENTED` vazio, auto-review, pós-merge, `DISMISSED`) e bots; grafos com renomeações; T-viés (gate sobre revisados × sobre mesclados); T-confiabilidade (ICC sintético conhecido); potência (efeito simulado recuperado).

### 9.4 Qualidade e rastreabilidade

Cada registro guarda `repo_id`, etapa, `versao_criterio`, `hash_config`, `commit_revarq`, `arvore_limpa`, `execucao_id`, `run_id`, timestamp UTC, `observado_em`, `token_id`, `account_id`, motivo. Nenhum filtro descarta sem motivo. Datas em UTC, `[início, fim)`, vindas só da configuração. **QC por repositório e janela:** `persistidos = informados − sobreposições nas bordas − descartes registrados`; buscas no teto de 1.000 = 0; PRs truncados excluídos e contados; `ok` recomputado de forma independente na validação final. Descartes de entidades vão para tabela com motivo e classe (`fonte_inconsistente` | `falha_tecnica`). Todo `except` que devolve valor neutro registra o motivo. Logs com nível único, repetições agrupadas, `run_id` e linha de término; `pipeline completed` só com código de saída 0 medido.

---

## 10. Calendário

| Data | Marco |
|---|---|
| Sex 16/10 | Documento único entregue; revisão pelo grupo |
| 16–21/10 | Implementação do código mínimo e dos testes técnicos (9.2, 9.3); respostas às decisões da seção 12 (prazo 21/10) |
| Ter 21/10 | **Congelamento** de valores, janelas, regras e plano estatístico (hash do `revarq.toml`); aprovação do grupo [H-1] |
| 21–23/10 | Testes técnicos (go/no-go) sobre o **código**; defeito de código corrige-se sem nova versão; mudança de **valor** exige v1.3.1 registrada antes do primeiro pedido |
| Sex 23/10 | Fim da janela de observação; go/no-go final |
| Sáb 24/10 → Sex 06/11 | Coleta (14 dias; janela útil 306 h); Preflight na hora 0; medida de produtividade na primeira hora |
| Sex 06/11 | Passe final; relatório de atrito; fecha o prefixo resolvido |
| Sex 13/11 | Fechamento; métricas e análise |

Sem resposta às decisões até 21/10, vale a v1.2 atual (T6 = A1 = 30; S1 ≥ 5 módulos) e esta versão não é aplicada. Antecipar o início (coleta incremental com complemento em 24/10) é opcional e fora da viabilidade [H-8].

---

## 11. Riscos e ameaças à validade

### 11.1 Riscos operacionais

| # | Risco | Medida |
|---|---|---|
| R1 | Código novo sem execução em escala (sem piloto) | Preflight com fumaça real; fail-fast por classe e janela; QC por repo×janela; escopo mínimo de código; testes com API simulada |
| R2 | Poucas contas → cota 5.000 pts/h por conta | `account_id` derivado; folga depende de contas efetivas (4.4); H-3 |
| R3 | Taxa estrutural baixa | `A_RQ3` baixo e MDE alto reportados como limitação; contingência L-primeiro só com H-7 |
| R4 | Tempo de extração por snapshot desconhecido | `cpu_s`/`t_snap` desde a 1ª hora; pool dimensionado por núcleos reais |
| R5 | Repositórios muito grandes (sem teto de 12.000 PRs) | processa na ordem de hash, sem pular grandes; orçamento por conta evita travar o resto; atrito por faixa de tamanho |
| R6 | Git anônimo limitado por IP | backoff; se persistir, `GIT_ASKPASS` com token por helper (sem `.git/config`) |
| R7 | Disco e banda | apagar clone após extração; medir `disco_mb`; mínimo no Preflight |
| R8 | Máquinas com código divergente | `arvore_limpa` e `commit_revarq` iguais, ou a consolidação recusa |
| R9 | Configuração mudando no meio | `hash_config` congelado; operacional × metodológico (8.6) |
| R10 | Viés por falha técnica contra repositórios grandes | passe final; atrito por faixa de tamanho; `FALHA` nunca vira `REPROVA` |
| R11 | Python nunca avaliado | ordem global mistura as duas; relatório por linguagem desde o 1º lote |
| R12 | Prazo de análise | passe final em 06/11; análise só depois |
| R13 | Produtividade de 12,4/h é extrapolação | limiar mínimo explícito (4.4); medida real na 1ª hora |

### 11.2 Ameaças à validade declaradas

- **Construto:** atividade de revisão não é qualidade; `I` de Martin mede direção da dependência; churn mede volume; revisão fora do GitHub e dependências dinâmicas ficam fora do observável.
- **Interna:** confundimento por repositório (efeito fixo/aleatório); causalidade reversa (sensibilidade defasada); eventos externos.
- **Externa:** repositórios com revisão ativa e que sobreviveram até 2026 (T5); incluir arquivados e templates muda ligeiramente a população (covariável + sensibilidade); estrelas ≥ 50 (e rodada R2/R3 como estrato); só TypeScript e Python; layout congelado no snapshot final atribui `NA` a módulos que só existem depois.
- **Heterogeneidade:** flexibilizar T6/A1/S1 aumenta a heterogeneidade das unidades; compensada por efeito aleatório por repositório, sensibilidades e quadros de fluxo.
- **Conclusão estatística:** n efetivo do delineamento (`N_eff`, 7.1), nunca abaixo do nº de repositórios; poder e MDE antes da inferência; rótulo "inconclusiva" obrigatório; **1.000 aprovados não garantem poder** para RQ3/RQ4.
- **Pós-piloto:** parâmetros informados por lições de coleta anterior; por isso esta coleta é nova e o congelamento precede o primeiro pedido. Sem piloto, a validação é intra-coleta, com as regras das seções 7.2 e 7.3.

---

## 12. Decisões e entradas humanas

Nenhuma é presumida. Sem resposta até 21/10, vale a v1.2 atual.

| # | Decisão ou informação | Se aprovado | Se não aprovado |
|---|---|---|---|
| **H-1** | Aprovar os critérios desta versão: F-02 (arquivado/template informativos), F-04 (T6/A1 = 20 para RQ1; 30 para RQ2–RQ4), F-06 (S1 por RQ), F-07 (S2 com não resolvidas) | seções 3 a 5 valem como estão | vale a v1.2 (aprovado exige ≥ 30 humanos; S1 ≥ 5): +33% de coletas no central (1.625) e +54% no pessimista (1.960) |
| **H-2** | **`docs/modulos.md`** (regra de módulo do extrator) | ramo local congela | o ramo local não inicia com garantia; a coleta de PRs sozinha só inicia se você aceitar **congelar em duas partes**, o que fere o congelamento único e exige aprovação expressa |
| **H-3** | **Informar** nº de contas (tokens) distintas, núcleos por máquina, disco e banda | define a folga real | o Preflight mede só as contas; o resto fica sem verificação prévia |
| **H-4** | Pool: ordem global única (padrão técnico) × cotas por linguagem (ex.: 500/500) | — | cotas fixas alongam o prazo se uma linguagem rende menos |
| **H-5** | Os 46 repositórios do piloto antigo: excluir ou não | lista separada da de indisponíveis | conjunto não independente do piloto |
| **H-6** | O que fazer se a projeção falhar: estender prazo, aceitar menos de 1.000 ou continuar além de 1.000 | regra pré-declarada | decisão tomada no momento da falha |
| **H-7** | Autorizar **L-primeiro** (coletar PRs só de quem passou na estrutura) como contingência | reduz coletas completas, mas **faz a amostra da RQ1 depender do resultado estrutural** | não usar; vale H-6 |
| **H-8** | Antecipar congelamento e início (coleta incremental com complemento em 24/10) | até +7 dias; exige código novo (marca-d'água por repositório) | início em 24/10 |
| **H-9** | Aceitar C-01 e C-02 (operacionalização de RQ3 e RQ4, abaixo) | métricas RQ3/RQ4 congelam | permanece a operacionalização da v1.1 (ΔI degenerado) |
| **H-10** | Nova versão do GQM alinhada a este documento (RQs e hipóteses de 6.1; a tabela de correspondência já está em 6.1). **Atendida em 04/11/2026**: o GQM foi atualizado com as RQs, hipóteses, métricas e testes da coleta oficial | evita GQM desatualizado | relatório final bloqueado |
| **H-11** | Aprovar os pesos do SAR e as justificativas (6.3): comentários 0,30 · abrangência 0,30 · revisores 0,25 · iterações 0,15 | o SAR congela com esses pesos; a média simples vira sensibilidade | vale a média simples (0,25 cada) |
| **H-12** | Aprovar a revisão das RQs e hipóteses (C-11 a C-19): RQ1 em D e A, RQ2 em A e D, H3 com direção justificada e `log(PRs do módulo)`, `N_eff` do delineamento, contemporânea e `g_k` na RQ4 | 6.1, 6.3 e 7.1 valem como estão; congelam com o `revarq.toml` | vale a 6.1/7.1 anteriores (sem as sensibilidades e com a regra de poder por nº de repositórios) |

**H-11: aprovada pelo grupo (2026-10-16).** Os pesos e as justificativas de 6.3 valem como estão; falta só congelá-los com o `revarq.toml` (hash em `[preflight] expected_config_hash`).

**H-13: aprovada (2026-10-17), decisão de Marcos Alberto, como emenda do v1.3 antes da coleta.** Acrescenta T7 (idade mínima de 2 anos no corte as-of de 2026-10-24, ou seja, criação até 2024-10-24, inclusive) e **não** impõe corte de criação inferior (criação em 2022 ou antes continua elegível). O universo não cresce: a regra só acrescenta uma exigência, e o ganho metodológico é excluir quem não tem o intervalo mínimo de existência. O calendário global (13 janelas de 90 d + 41 d), T5, T6, A1 a A3, S1, S2, as RQs e as hipóteses **não mudam**. Como a regra acrescenta um limiar `[P]`, o `expected_config_hash` mudou de `d65957…` para `6e3ec0…` e a `CRITERION_VERSION` passou a `v1.3.1`; decisões gravadas em v1.3.0 permanecem no arquivo, mas não valem (são reavaliadas). Depende do grupo aprovar o novo hash antes de qualquer coleta.

**H-1, H-9 e H-12: aprovadas (2026-10-16), decisão de Marcos Alberto.** Vale esta versão v1.3 como está, e não a v1.2: T6 conta PRs **mesclados** (≥ 20); A1 conta PRs de **autor humano** (≥ 20 na RQ1, ≥ 30 nas RQ2–RQ4), sem exigir revisão; S1 por RQ (6.1 e 3.4). **Não valem** T3 como critério (estrelas servem só à descoberta), T4 (criação até 30/08/2023; aposentado em C-06) nem T6/A1 sobre PRs *revisados* (numerador da DR: selecionaria sobre a variável de resposta, ver 3.3). A pendência P-6 fica encerrada; P-7 (limiar 0,20 do MDE de C2 e guarda de prevalência de C1) continua aberta. Nenhum limiar do `revarq.v13.toml` mudava nessa decisão; a H-13, abaixo, muda o hash.

Já decidido por você: a meta é 1.000 decisões finais `ELEGIVEL` para ≥ 1 RQ, **sem fase piloto**.

---

## 13. Registro de alterações

### 13.1 Mudanças do funil (v1.2 → esta versão)

| ID | Seção anterior | De → Para | Efeito |
|---|---|---|---|
| F-01 | funil linear | dois ramos (cota × local) em paralelo | tempo ↓; aceitos = |
| F-02 | T1 | `isArchived` e `isTemplate` deixam de reprovar; consulta sem `archived:false` | aceitos ↑; risco baixo-médio (período de observação menor → `NA` por unidade) |
| F-03 | T5 | critério independente → atalho derivado de T6 | 1 consulta a menos |
| F-04 | T6, A1, matriz | 30 → 20 (geral/RQ1); 30 no ramo estrutural | aceitos ↑ (RQ1); DR menos precisa em n pequeno, compensado por sensibilidade ≥ 30 |
| F-05 | T6 | lote por aliases e L1: **opcionais** | requisições ↓ |
| F-06 | S1 | 5 módulos único → RQ2 ≥ 8; RQ3/4 ≥ 3 módulos e ≥ 10 arestas | RQ3/RQ4 ↑; precisa de H-2 |
| F-07 | S2 | + não resolvidas ≤ 50%; tempo e tamanho viram timeout técnico | menos falso reprovado |
| F-08 | snapshots | `history(until:)` + `fetch --depth=1`: **opcional** com recuo ao clone blobless | tempo e disco ↓ |
| F-09 | alvo por poder (`N_piso`/`N_meta`) | **removida**; substituída pela meta de 1.000; MDE vira relatório | — |
| F-10 | descoberta | R1 obrigatória; R2/R3 reserva; **R-PR removida** | candidatos ↑ por gatilho |
| F-11 | A3 | reparo antes de reprovar; segunda estratégia por falha | menos falso reprovado |
| F-12 | instrumentação | `funil_evento` e `etapa_resumo` obrigatórios | diagnóstico ↑ |
| F-13 | calibração | firewall: nenhuma estimativa de efeito antes da coleta | reduz risco |
| F-14 | quadro de fluxo | por RQ, com `n_repos` e limites inferior/superior | reduz risco |
| F-15 | A2 | sempre `INDETERMINADO` → medido com os 14 snapshots intermediários (`S_0` a `S_13`, último commit **estritamente** anterior a `T_k`), só para quem passou nos demais critérios da RQ4; a evidência guarda os PRs revisados por janela e o `E_k` por snapshot, e `n_min`/`k_min` das sensibilidades saem dela | A2 `PASSA`/`REPROVA`; custo local ↑ só para quem chega lá |

| F-16 | T7 (novo) | sem idade mínima → `createdAt` ≤ corte as-of − 2 anos (H-13); `CRITERION_VERSION` v1.3.0 → v1.3.1 | aceitos ↓ (exclui criados depois de 2024-10-24); janelas, RQs e hipóteses não mudam |

### 13.2 Removido por "sem piloto" e pela meta de 1.000

- Fases **E0–E4** como experimentos pré-congelamento e todas as **regras de decisão por ensaio** (antigas seções 8 e 8.1 da v1.2, 9.2 e 9.3 da proposta v1.3): substituídas por valores fixos (3.3, 3.4), Preflight (9.1), monitoramento (8.4) e sensibilidades pós-coleta (7.3).
- **Alvo de 25 elegíveis à RQ3 por linguagem** e "completo ≥ 20" (v1.2 §3.1 e §6): substituídos pela meta e pela parada por prefixo (4.5). Subtotais por RQ são reportados, não são metas.
- **F-09** (suficiência derivada de poder) e **R-PR**.
- Calibração de `T6`, `A1`, `S1`, `S2`, `n_min`, `k_min` e `N_piso/N_meta` com dados de ensaio.

### 13.3 Correções ao plano anterior de 1.000 repositórios

| # | Erro | Correção |
|---|---|---|
| E1 | fator 0,90 (A1 ≥ 20 + A3) usado também para RQ2–RQ4, que exigem ≥ 30 humanos | cadeia reescrita (4.2) |
| E2 | `pS` 0,22 e 0,56 tratados como pessimista/otimista, de populações diferentes | faixa 0,10 / 0,30 / 0,56, nenhum medido |
| E3 | A2 com "0,5" sem base | `pA2` 0,15 / 0,35 / 0,60 [PREM] |
| E4 | RQ2 (≥ 8 módulos) não projetada | acrescentada (`r8`) |
| E5 | 12,4 coletas/h apresentado como conservador | é extrapolação com sinais contrários (2.2) |
| E6 | "viável" sem separar volume de produtividade | viabilidade condicional com limiar (4.4) |
| E7 | taxa necessária usava 336 h | janela útil 306 h → 3,27/h |
| E8 | parada por ordem de término | parada por prefixo da ordem de hash |
| E9 | cenários misturavam rendimento e recursos | tabelas separadas |
| E10 | MDE da RQ4 com 12 pares | m = 5 / 7 / 9 |
| E11 | antecipar início apresentado como ganho de +168 h | limite superior, opcional (H-8) |
| E13 | lista de bots fora dos pré-requisitos | P3 |
| E14 | estimativa de 176–448 elegíveis à RQ3 | recalculada: 65 / 225 / 476 |
| E15 | recuo automático sem limite | restrito a capacidade técnica entre dois caminhos que dão o mesmo dado (9.1 item 8) |

### 13.4 Alterações de operacionalização herdadas da v1.2 (aprovação em H-9)

- **C-01** · RQ3: desfecho principal passa de ΔI para `churn_entre` em duas partes; ΔI secundário (ΔI foi quase sempre 0).
- **C-02** · RQ4: exposição = SAR residual do repositório na janela k; desfecho = crescimento relativo das arestas `entre` módulos em k+1.
- **C-03** · RQ1: DR usa população de autor humano; `DR_todos` é sensibilidade.
- **C-04** · SAR: ranks globais, componentes `c_pr/i_pr/a_pr/n_pr`, encolhimento centrado por repositório.
- **C-05** · RQ2 e RQ3 deixam de depender de ΔI.
- **C-06** · T3/T4 aposentados; T6/A1 sobre denominador.
- **C-07** · RQ1 e RQ2 exploratórias; só C1 e C2 confirmatórias.
- **C-08** · Fim da janela definitivo (2026-10-23).
- **C-09** · GQM precisa de nova versão (H-10).
- **C-10** · SAR: média simples dos ranks → média ponderada com peso e justificativa por fator (H-11); a média simples passa a sensibilidade.

### 13.5 O que não muda

Janelas (13 × 90 dias + 41), contrato de persistência, orçamento por conta, tri-estado, segredos, α, Holm e SESOI, e as definições de DR, TI, AR, NR, SAR, `I`, `churn_entre` e crescimento relativo. **As RQs e hipóteses não são as do GQM nem as da v1.2**: 6.1 é a fonte e traz a correspondência (a afirmação anterior de que RQs e hipóteses "não mudam" estava errada e foi retirada).

### 13.6 Revisão das RQs, hipóteses e métricas (2026-10-16)

| ID | De → Para | Por quê | Código | Comparabilidade |
|---|---|---|---|---|
| C-11 | RQs/hipóteses implícitas → 6.1 com H0/H1, estimando e correspondência com o GQM | o texto dizia "não muda" e as RQs eram outras; a sigla DR/TI/AR mudou de sentido | não | explicita a ruptura com o piloto |
| C-12 | RQ1 → RQ1-D (descritiva, retoma H1) e RQ1-A (associação) | a H1 do GQM (única sustentada no piloto) tinha sumido; "difere conforme" era vaga | `1 − DR` no RQ1 | recupera o baseline do piloto |
| C-13 | RQ1-A: BH nos testes, `NR/100 PRs`, "autores de PR" no lugar de "contribuidores" | 24 testes sem correção; NR cresce com o nº de PRs; nome enganoso | feito | — |
| C-14 | RQ2 → RQ2-A (parcial por tamanho e atividade) e RQ2-D (Mann-Kendall de `E_k`) | `I` e SAR dependem do tamanho do módulo; a H2 do GQM ficou sem análise | feito | — |
| C-15 | C1: `log(PRs do módulo)`, guarda de prevalência, arestas adicionadas, direção justificada, estimando intra-repositório | o churn cresce com o volume de mudança; a direção não tinha justificativa; o churn simétrico mistura criar e remover | feito (coluna `churn_entre_adicionadas` nova em `metricas_modulo_par`) | exige recoletar/recalcular o par |
| C-16 | C2: sensibilidades contemporânea e `g_k`, OLS agrupado, defasamento justificado | simultaneidade, persistência do crescimento e poucos grupos | feito | — |
| C-17 | Poder: `N_eff` do delineamento com ICC medido, em escala própria de C1 e C2 | a regra do código (nº de repositórios, limiar 0,20) contradizia a 4.6 | feito | — |
| C-18 | ASI e ΔI(repositório) saem do plano; ΔI(módulo) e `churn_total` ficam secundários | nenhuma hipótese ou análise os usa | não | — |
| C-19 | 7.1 alinhada ao código: CR1 (não CR2), Spearman com indicadora (não Mann-Whitney), sensibilidades pós-coleta em 7.3 | texto e código divergiam | não | — |

**Pendências que continuam (código ou decisão humana):**

| # | Pendência | Tipo |
|---|---|---|
| P-1 | S1-RQ2 usa o total de módulos do layout, não os "com `I` definido" | código |
| P-2 | *Wild cluster bootstrap* para a RQ4 com < 50 repositórios (hoje só o OLS agrupado ao lado) | código |
| P-3 | Sensibilidades pós-coleta de 7.3 e das linhas RQ1 (arquivados, templates, rodada, `DR_todos`, AR(1), SAR encolhido e ranks por repositório na RQ4, `sar_igual` nas RQ3/RQ4) | código |
| P-4 | Concentração dos fatores brutos por PR (hoje a RQ1-D lê `1 − DR`) | código |
| P-5 | ~~Nova versão do GQM (H-10) e do README raiz, ainda com as RQs do piloto~~ **Atendida em 04/11/2026**: GQM e README raiz atualizados | documento |
| P-6 | Aprovação de H-12 antes do congelamento de 21/10 | decisão humana |
| P-7 | Confirmar que o limiar 0,20 do MDE de C2 (2 × SESOI) e a guarda de prevalência de C1 (10–90%, 10 eventos/parâmetro) são os desejados | decisão humana |

## Apêndice — Reprodução dos cálculos

```
cd /home/claude && python3 -I revarq_calculos_viabilidade.py
```

Parâmetros de rendimento, produtividade, contas, tempo por snapshot e núcleos estão no dicionário `SC` do script. Valores [PREM] e [EXTRAP] podem ser trocados lá; o relatório de monitoramento da execução definitiva os substitui por medidas.

Fórmulas: janela 14 d × 24 = 336 h, útil 306 h; taxa necessária 1.000/306 = 3,27/h; pool 20.258 + 34.266 = 54.524; coletas completas = 1.000 ÷ P(RQ1) × (1 + retentativas); triados em T6 = (1.000 ÷ P(RQ1)) ÷ pT6; candidatos = triados ÷ 0,93; pool esgota se pT6 < 1.274 ÷ 54.524 ÷ 0,93; produtividade mínima = coletas ÷ (306 × contas efetivas).
