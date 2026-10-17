# Auditoria de regressão e integridade do revarq (v1.3)

Branch `funil-v13-preflight`, commit `8abd14c`, data 2026-10-16. Auditoria somente de leitura, contra `revarq_documento_unico_v1.3.md`.

**Estado geral: precisa de correções antes de avançar.** Não há P0, nem corrupção ou perda de dados confirmada. Restam 3 P2 e 10 P3; o P1 (ACH-01) e os P2 ACH-02 a ACH-05 já foram corrigidos e saíram deste documento. O caminho TypeScript e a coleta com a API real não puderam ser verificados.

## 1. Resumo dos testes

| Comando | Resultado |
|---|---|
| `pytest` (suíte completa, ~8 min) | 5918 passed, 10 skipped |
| `ruff check src tests` | sem avisos |
| `mypy` strict (1253 arquivos) | sem erros |
| `revarq-freeze-config --config revarq.v13.toml` | hashes batem com os congelados (`d165773b…`, `b0b629b2…`) |
| Sonda do calendário (13 janelas, bordas 12/09, 13/09, 23/10, 24/10) | idêntica à tabela 6.4 |
| Sonda de concorrência com threads reais | corrigido (gate por token sem mapa de contas) |

Os 10 skips: 9 testes do extrator TypeScript (exigem Node 22 com TypeScript; a máquina tem Node 26) e 1 teste do script em `fish`.

Não executado: Preflight e coleta com API real (sem tokens), extração TypeScript ponta a ponta, interrupção e retomada reais (kill do processo).

## 2. Divergências entre o briefing da auditoria e o documento aprovado

O briefing descreve regras que o v1.3 aprovou (H-1, H-9, H-12, em 16/10) como não vigentes. O código segue o v1.3. É preciso confirmação humana antes de qualquer mudança.

| Briefing | v1.3 e código |
|---|---|
| T4 (criação até 30/08/2023) | aposentado (C-06); não existe |
| T6 = 30 PRs revisados | ≥ 20 PRs mesclados (`min_merged_prs=20`); gate de clone em 30 |
| A1 = 30 PRs com revisão humana | PRs de autor humano, sem exigir revisão: RQ1 ≥ 20, RQ2–RQ4 ≥ 30 |
| T1 reprova arquivado e template | só grava (F-02) |
| A2: ≥ 10 PRs em ≥ 4 das 13 janelas | ≥ 4 pares `(x_k, g_{k+1})`, k = 1…12; a janela 13 nunca conta |

## 3. Achados

### P2

**ACH-06 — S2 fica vazio em parte dos casos, por linguagem.**
- `evidence.py` (l. 192 e 204): em TypeScript `parsed = production − unparsed`, e o comentário admite que o dependency-cruiser não informa leitura por arquivo, então a cobertura é sempre 100%; em Python `unresolved_edges = 0`.
- O corte de 90% de parse vale só para Python e o de 50% de não resolvidas só para TypeScript; o documento exige os dois para ambos.
- Correção: documentar como desvio ou medir proxy equivalente.

**ACH-07 (parte aberta) — Chave da decisão sem `versao_criterio`.**
- `candidates_decision.py` (l. 44): chave `("repo_id",)`. Reavaliar com versão nova sobrescreve a decisão em vez de acrescentar (8.2). A tabela de avaliações já tem a versão na chave.
- Corrigir muda o esquema e faz os leitores verem várias linhas por repositório; precisa de decisão.

**ACH-08 — Partição entre máquinas não está ativa na configuração congelada.**
- `revarq.v13.toml` tem `own_partition=false`, `split="round_robin"`, `partition_salt=""`. Seis máquinas avaliariam cada uma a lista inteira.
- Está no hash; decidir antes do congelamento (H-3/H-4).

### P3

- **ACH-09:** `_evolution` da RQ2-D não filtra `eligible_rq4` e usa só E₁…E₁₃ (o 6.5 pede RQ4-elegíveis e 14 snapshots).
- **ACH-10:** `STUDY_START`/`STUDY_END` fixos em `evidence.py` e `STUDY_CALENDAR` no container; `[study] window_end` não é lido pelo funil (9.4 pede datas só da configuração).
- **ACH-11:** snapshot via `history(until:)`, não *first-parent* (6.2). O 3.8 admite a variante; registrar como desvio.
- **ACH-12:** retentativas diferem do 3.9 (config: `max_retries=5`, jitter 0,5–1,0; documento: 1+3, 2/4/8 s, jitter 0,5–1,5). Operacional (8.6).
- **ACH-13:** PRs descartados (até 5%) saem do numerador e do denominador do A3, que mede só truncados; perda combinada pode chegar a ~10%.
- **ACH-14:** a unidade grava avaliações, decisão e eventos em 3 transações, não 1 (8.2). A decisão vai por último, então a retomada é segura; os eventos podem faltar após uma queda.
- **ACH-15:** leitura de orçamento antes do gate; com 2 threads por pista a sonda mostrou 1 resposta 403 desperdiçada por conta na exaustão. O piso de 500 pontos absorve.
- **ACH-16:** resíduos do piloto em `docs/etapas.md` (l. 96, 106), `revarq.example.toml` (`window_end = "2024-12-31"`) e `[criteria]` C1–C12 no arquivo congelado (dentro do hash, sem efeito no modo `protocol`).
- **ACH-17:** T1 `indisponível` vem de NOT_FOUND por owner/name, não "após consulta por ID" (3.9).
- **ACH-18:** vazão: o percurso espera o lote inteiro e o lote encolhe até a meta; repositório gigante segura o lote (já em `pendencias` item 1).

**Risco não confirmado:** o funil (`IntermediateSnapshots`) e o `medir.sh` calculam E_k por caminhos independentes, sem teste que os cruze; o A2 pode divergir do N analisável.

## 4. Matriz de cobertura

| Área | Situação | Evidência |
|---|---|---|
| Filtros T1/T2/T5/T6, A1/A3, ordem barato→caro | VALIDADO | `evaluator.py`, `criteria.py`; testes verdes |
| S1/S2 | PARCIAL | ACH-06; S1-RQ2 é limite superior (P-1) |
| Elegibilidade por RQ | VALIDADO | matriz e precedência conferem com 3.5 |
| Estados PASSA/REPROVA/INDETERMINADO/FALHA | VALIDADO | falha técnica nunca vira REPROVA (`_guarded`) |
| Janelas e as-of | VALIDADO | sonda igual à tabela 6.4 |
| Coleta GraphQL | PARCIAL | por leitura e testes; nunca contra a API real |
| Cotas por conta | VALIDADO | gate por conta, ou por token sem mapa; testado |
| Concorrência e substituição de conta | PARCIAL | escalonador revisado, testes verdes; sem kill real |
| Persistência SQLite | PARCIAL | uma conexão, WAL, trava; ACH-07 (chave), ACH-14 |
| Retomada | PARCIAL | idempotente por desenho; não exercitada com kill |
| Pipeline entre etapas | PARCIAL | risco do E_k duplicado |
| Métricas DR/TI/AR/NR/SAR/I/churn/g | VALIDADO | fórmulas conferem com 6.3 |
| Análises RQ3/RQ4 | VALIDADO | guarda da C1 afeta o rótulo; Holm e SESOI conferem |
| TypeScript ponta a ponta | NÃO VERIFICADO | 9 skips; Node 26 local, exigido 22 |
| API real, Preflight | NÃO VERIFICADO | sem tokens |
| Testes | PARCIAL | amplos e verdes, com as lacunas da seção 5 |

## 5. Testes faltantes

- Reavaliação com `CRITERION_VERSION` nova preservando a decisão antiga.
- Cruzamento entre o E_k do funil e o do `extract-snapshot-edges`.
- Kill durante um lote com retomada, comparando a exportação por hash (9.3).
- TypeScript real (`REVARQ_TEST_TYPESCRIPT`) em Node 22.
- A2 com 4 pares não consecutivos.

## 6. Plano de correção

1. Chave da decisão com `versao_criterio` (ACH-07), se aprovada.
2. Teste do E_k duplicado entre funil e `medir.sh`.
3. Decidir com o grupo: partição entre máquinas (ACH-08), divergências da seção 2 e desvio do S2 (ACH-06). Se algum limiar mudar, refazer o hash antes do primeiro pedido.
4. Higiene (ACH-09 a ACH-18).

## 7. Critérios para liberar a próxima etapa

- Árvore limpa e commitada no mesmo commit em todas as máquinas; Preflight verde em cada máquina (Node 22, contas distintas, `smoke_repo`).
- Testes de TypeScript rodando sem skip em Node 22.
- ACH-06 a ACH-08 corrigidos ou aceitos por escrito, com testes.
- Divergências da seção 2 confirmadas por decisão humana.
- Lote curto real (~50 aprovados) medindo produtividade e cota por conta, com kill e retomada e hash da exportação idêntico.
- Nenhum P0 ou P1 pendente.
