# Auditoria de regressão e integridade do revarq (v1.3)

Branch `funil-v13-preflight`, commit `8abd14c`, data 2026-10-16. Auditoria somente de leitura, contra `revarq_documento_unico_v1.3.md`.

**Estado geral: precisa de correções antes de avançar.** Não há P0, nem corrupção ou perda de dados confirmada. O P1 (ACH-01), os P2 (ACH-02 a ACH-08) e os P3 (ACH-09 a ACH-18) foram tratados e saíram deste documento. Desvio aceito: em TypeScript a cobertura de parse do S2 conta como total (o dependency-cruiser não informa leitura por arquivo; ver `etapas.md`). O caminho TypeScript e a coleta com a API real não puderam ser verificados.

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

### P3 e risco restante

Todos os P3 (ACH-09 a ACH-18) foram corrigidos ou registrados como desvio aceito; os desvios estão em `docs/etapas.md`, seção "Desvios registrados do documento v1.3". O risco do E_k duplicado entre o funil e o `medir.sh` ficou coberto por teste: as duas contagens saem do mesmo `build_snapshot_graph` e dão o mesmo valor.

## 4. Matriz de cobertura

| Área | Situação | Evidência |
|---|---|---|
| Filtros T1/T2/T5/T6, A1/A3, ordem barato→caro | VALIDADO | `evaluator.py`, `criteria.py`; testes verdes |
| S1/S2 | PARCIAL | cobertura de parse de TypeScript é total por construção (desvio); S1-RQ2 é limite superior (P-1) |
| Elegibilidade por RQ | VALIDADO | matriz e precedência conferem com 3.5 |
| Estados PASSA/REPROVA/INDETERMINADO/FALHA | VALIDADO | falha técnica nunca vira REPROVA (`_guarded`) |
| Janelas e as-of | VALIDADO | sonda igual à tabela 6.4 |
| Coleta GraphQL | PARCIAL | por leitura e testes; nunca contra a API real |
| Cotas por conta | VALIDADO | gate por conta, ou por token sem mapa; testado |
| Concorrência e substituição de conta | PARCIAL | escalonador revisado, testes verdes; sem kill real |
| Persistência SQLite | PARCIAL | uma conexão, WAL, trava; três gravações por unidade (desvio registrado); retomada não exercitada com kill |
| Retomada | PARCIAL | idempotente por desenho; não exercitada com kill |
| Pipeline entre etapas | VALIDADO | roster de snapshots filtrado; E_k do funil e das métricas conferem |
| Métricas DR/TI/AR/NR/SAR/I/churn/g | VALIDADO | fórmulas conferem com 6.3 |
| Análises RQ3/RQ4 | VALIDADO | guarda da C1 afeta o rótulo; Holm e SESOI conferem |
| TypeScript ponta a ponta | NÃO VERIFICADO | 9 skips; Node 26 local, exigido 22 |
| API real, Preflight | NÃO VERIFICADO | sem tokens |
| Testes | PARCIAL | amplos e verdes, com as lacunas da seção 5 |

## 5. Testes faltantes

- Kill durante um lote com retomada, comparando a exportação por hash (9.3).
- TypeScript real (`REVARQ_TEST_TYPESCRIPT`) em Node 22.
- A2 com 4 pares não consecutivos.

## 6. Plano de correção

1. Confirmar com o grupo as divergências da seção 2 e o sal da partição (`revarq-v13-particao-1`). Se algum limiar mudar, refazer o hash antes do primeiro pedido.

## 7. Critérios para liberar a próxima etapa

- Árvore limpa e commitada no mesmo commit em todas as máquinas; Preflight verde em cada máquina (Node 22, contas distintas, `smoke_repo`).
- Testes de TypeScript rodando sem skip em Node 22.
- Divergências da seção 2 e sal da partição confirmados pelo grupo (um novo hash se algo mudar).
- Divergências da seção 2 confirmadas por decisão humana.
- Lote curto real (~50 aprovados) medindo produtividade e cota por conta, com kill e retomada e hash da exportação idêntico.
- Nenhum P0 ou P1 pendente.
