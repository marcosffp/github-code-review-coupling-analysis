# Pendências deixadas para a etapa "testar o fluxo inteiro"

Etapa 2 (garantir a coleta dos dados) concluída em 2026-10-16. O que ficou de fora de propósito
vai para a etapa de teste do fluxo completo. Voltar para o [README](../README.md).

## A fazer nessa etapa

1. **Lote maior.** Rodar com `target_approved` perto de 50 (e depois a meta real) para medir o
   tempo por candidato, o consumo de cota por conta e a produtividade (coletas completas por hora
   por conta). Isso decide o prazo da seção 4.4 do documento v1.3 (306 h úteis).
   - incluir repositórios grandes (dezenas de milhares de PRs): no teste curto, `getsentry/sentry`
     (55.760 PRs) e outros foram excluídos só para não gastar horas de cota; na coleta real entram;
   - o percurso espera o lote inteiro, então um repositório gigante no fim deixa as outras pistas
     paradas; conferir se isso pesa.
2. **Congelamento.** Feito em 2026-10-16 para os parâmetros científicos: `revarq.v13.toml` traz
   `snapshot_grid = "calendar"`, os pesos do SAR aprovados (H-11), os limiares do funil e, em
   `[preflight]`, `expected_config_hash` e `expected_bots_hash` (gerados por `revarq-freeze-config`).
   O hash cobre só a semente e o grupo, a seleção, os critérios, os bots, o estudo e a análise; o
   que é operacional (integrante, pasta, paralelismo, GitHub) fica de fora, então o hash é o mesmo
   em todas as máquinas, e um teste (`test_frozen_config.py`) quebra se alguém editar o arquivo sem
   congelar de novo. Falta o grupo conferir o hash, preencher `smoke_repo` e `accounts_registry` em
   cada máquina e decidir as demais H do documento (seção 12).
3. **TypeScript de ponta a ponta.** O teste real foi só Python. Exige Node 22 em todas as máquinas
   (`npm install --prefix ~/node22 node@22` e pôr `~/node22/node_modules/.bin` no `PATH`).
4. **Preflight em cada máquina do grupo.** Cada integrante roda `revarq-preflight` e confirma
   verde (Node, núcleos, disco, árvore limpa no mesmo commit, contas distintas entre integrantes).
5. **Partição entre máquinas de verdade.** Testada com dois integrantes na mesma máquina; repetir
   com as máquinas reais (mesmos `seed`, `members`, `partition_salt` e lista datada), depois
   `revarq-check-prefix`.
6. **Atribuição de módulos.** `modulos_tocados` fica vazio nos PRs gravados; é preenchido pelo
   `revarq-extract-pr-edges` (layout congelado do snapshot final). Rodar e conferir.
7. **Métricas v1.3 nas etapas.** Feito em 2026-10-16: `revarq-compute-study-metrics` liga DR, TI, AR e NR
   do repositório, os quatro fatores do PR, o SAR de 0 a 1 (média ponderada, pesos e justificativas
   em `[study.sar]`), o calendário de 90 dias (`x_k` por janela) e a confiabilidade da seção 7.2 aos
   consolidados do funil (veja [métricas v1.3](etapas.md#métricas-v13-compute-study-metrics)).
   Também feito em 2026-10-16: `churn_entre`, `churn_total`, ΔI e o SAR encolhido por módulo (centrado por
   repositório) em `metricas_modulo_par`, os snapshots do calendário de 90 dias
   (`[study] snapshot_grid = "calendar"`, com a tabela nova `snapshot_cobertura`) e a ligação do
   `revarq-analyze` às tabelas `_v13` (RQ1 e RQ2 exploratórias; RQ3 e RQ4 confirmatórias, com Holm,
   rótulos e *wild cluster bootstrap* na RQ3). Falta:
   - os pesos do SAR (H-11) foram **aprovados pelo grupo**; falta só congelá-los com o `revarq.toml`
     (o hash entra em `[preflight] expected_config_hash`, item 2);
   - `contribuidores` da RQ1 é o nº de autores humanos de PR (o GitHub não o entrega à parte); se o
     grupo quiser o nº real, é uma coleta nova;
   - rodar `snapshot_grid = "calendar"` com Node e git reais: os testes cobrem a lógica com fakes, não o
     tempo e o disco de 15 extrações por repositório (veja o item 8);
8. **Os 14 snapshots intermediários e o A2.** Feito em 2026-10-16: o funil mede `S_0` a `S_13`
   (`IntermediateSnapshots`) para quem passou em A1, A3, S1 e S2 da RQ4, e o A2 passa a ser `PASSA` ou
   `REPROVA`. Falta medir o tempo real por snapshot e o custo dessa etapa no lote maior (item 1): o
   documento v1.3 marca esse tempo como desconhecido e ele decide o número de núcleos.

9. **Revisão das RQs e hipóteses (2026-10-16, documento v1.3, 6.1, 6.5 e 13.6).** Feito no código: `churn_entre_adicionadas` em `metricas_modulo_par`, `log(PRs do módulo)` e a guarda de prevalência na C1, sensibilidades contemporânea, com `g_k` e OLS agrupado na C2, `N_eff` do delineamento na regra de poder, BH e `nr_por_100_prs` na RQ1, Spearman parcial e Mann-Kendall de `E_k` na RQ2. **Atenção:** a coluna nova exige rodar `revarq-compute-study-metrics` de novo. Falta (P-1 a P-7 do documento): S1-RQ2 com módulos com `I`; *wild bootstrap* da RQ4; sensibilidades pós-coleta de 7.3 (arquivados, templates, rodada, `DR_todos`, AR(1)); concentração dos fatores brutos por PR; nova versão do GQM e do README raiz; aprovação de H-12 e dos limiares da guarda de C1 e do MDE de C2 antes de 21/10.

## Antes de qualquer coleta real

- Árvore commitada em `d2c2686` (ACH-01), incluindo `revarq.v13.toml`. Usar o mesmo commit em todas as máquinas e recommitar qualquer mudança nova, pois o Preflight recusa árvore suja. O hash congelado agora também cobre as versões de `dependency-cruiser` e `typescript`; se o `revarq.v13.toml` mudar, rode `uv run revarq-freeze-config --config revarq.v13.toml --write` de novo.
- Em cada máquina: preencher `[preflight] smoke_repo` e criar o `accounts_registry` (CSV `integrante,account_id`, uma linha por conta do integrante, ex.: `P1,12345678`). O Preflight agora falha sem o registro ou se uma conta do integrante não está nele.

- Revogar os tokens usados nos testes (ficaram expostos no chat) e gerar novos. Tokens só em
  `GITHUB_TOKENS`, nunca em arquivo.
- Cada token de uma conta diferente: dois tokens da mesma conta dividem a mesma cota de 5.000
  pontos por hora e contam como uma pista só.
- Deixar o computador ligado na tomada, tampa aberta; `scripts/coletar.sh` já impede o sono
  (`caffeinate`), mas não o fechamento da tampa.

## Já provado no teste curto (2026-10-16)

PR completo gravado em uma passagem (201 PRs, controle de qualidade 100%), pistas por token com
cota esgotada e substituição, retomada, partição entre dois integrantes, conferência do prefixo
global, `coletar.sh` e Preflight verde com Node 22.
