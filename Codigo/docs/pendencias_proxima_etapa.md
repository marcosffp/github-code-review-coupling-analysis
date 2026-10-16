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
2. **Congelamento.** Hash do `revarq.toml` (`[preflight] expected_config_hash`), hash da lista de
   bots (`expected_bots_hash`) e as decisões H-1 a H-10 da seção 12 do documento. Depois do
   primeiro pedido da coleta real, nenhum limiar muda.
3. **TypeScript de ponta a ponta.** O teste real foi só Python. Exige Node 22 em todas as máquinas
   (`npm install --prefix ~/node22 node@22` e pôr `~/node22/node_modules/.bin` no `PATH`).
4. **Preflight em cada máquina do grupo.** Cada integrante roda `revarq-preflight` e confirma
   verde (Node, núcleos, disco, árvore limpa no mesmo commit, contas distintas entre integrantes).
5. **Partição entre máquinas de verdade.** Testada com dois integrantes na mesma máquina; repetir
   com as máquinas reais (mesmos `seed`, `members`, `partition_salt` e lista datada), depois
   `revarq-check-prefix`.
6. **Atribuição de módulos.** `modulos_tocados` fica vazio nos PRs gravados; é preenchido pelo
   `revarq-extract-pr-edges` (layout congelado do snapshot final). Rodar e conferir.
7. **Ligar as métricas v1.3 às etapas.** DR, TI, AR, NR, SAR, calendário de 90 dias, `churn`,
   crescimento e a conferência de confiabilidade existem como funções puras
   (`domain/study`), ainda fora do pipeline.
8. **Os 14 snapshots intermediários e o A2.** `valid_pairs` fica vazio na decisão (A2
   `INDETERMINADO`) até esse passo existir.

## Antes de qualquer coleta real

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
