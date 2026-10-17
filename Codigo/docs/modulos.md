# Regra de módulo (H-2)

Este arquivo é a regra de módulo que o documento v1.3 (seção 3, S1; H-2 e P2) pede versionada. Ela **descreve o que o código faz hoje** (`define-modules`, `domain/rules/structure_measurement.py`); não cria regra nova. A decisão H-2 (aprovar ou trocar esta regra) é do responsável pelo estudo e precisa ser registrada antes do primeiro pedido, porque o ramo local congela com ela.

## Definição

Módulo é o conjunto de arquivos de **produção** sob um prefixo de caminho, no layout **congelado no snapshot final** (2026-10-24T00:00Z). Cada arquivo de produção tem um único dono: o módulo de prefixo mais específico. Teste, documentação, exemplo, CI, script, vendorizado e gerado não têm módulo e ficam fora das arestas. Módulo sem arquivo de produção num snapshot é `NA`, nunca 0.

| Linguagem | Módulo | Regra gravada |
|---|---|---|
| Python | cada subpacote direto do pacote raiz (`pacote.sub`) | `python_subpacote` |
| Python | `core`: arquivos do pacote raiz fora dos subpacotes (com vários pacotes raiz, o nome do pacote) | `python_core` |
| TypeScript, com workspace | cada pacote de workspace de primeiro nível (`package.json`, `pnpm-workspace.yaml`, `lerna.json`) | `ts_pacote_workspace` |
| TypeScript, pacote único | cada pasta de primeiro nível sob `src/` | `ts_diretorio_src` |
| TypeScript, pacote único | `core`: arquivos soltos de `src/` | `ts_src_core` |
| TypeScript, sem workspace e sem `src/` | cada pasta de primeiro nível sob `projects/` (monorepo Angular) | `ts_diretorio_projects` |

Não existe módulo `<root>`. TypeScript sem workspace, sem `src/` e sem `projects/` tem **zero módulos**. A regra `projects/` foi acrescentada em 2026-10-17 e **aprovada na mesma data**: o grupo delegou a decisão (H-2 para este caso) a quem manteve o código, que decidiu com base nos dados da simulação. Motivos: (1) é geral, só vale quando não há workspace nem `src/` (caso em que o repositório ficaria sem módulos e `INDETERMINADO`), então não muda o layout dos demais; (2) `projects/<nome>` é a convenção do Angular CLI; (3) em 14 repositórios avaliados só o `po-ui/po-angular` foi afetado, com 9 módulos (o maior com 73% dos arquivos de produção) e 129 arestas entre módulos; (4) a versão dos critérios passou a `v1.3.2`, então código anterior é recusado na junção. Se o grupo quiser revisar, a regra está isolada em `adapters/modules/ts_frozen_layout.py`; revertê-la exige nova versão dos critérios.

Um PR toca o módulo se altera pelo menos um arquivo de produção sob o prefixo (renomeação usa o caminho novo). Os detalhes de gravação (`modules.json`, `modulos_Pn`) estão em [etapas](etapas.md#definir-os-módulos-define-modules).

## Consequência para o funil

- **S1 da RQ2:** pelo menos 8 módulos com `I` definido. **S1 da RQ3 e da RQ4:** pelo menos 3 módulos e 10 arestas entre módulos.
- Com zero arquivos de produção no layout, S1 é `INDETERMINADO` (não reprova), e RQ2 a RQ4 ficam `INDETERMINADO`.
- Casos reais conferidos: `vuejs/pinia` (workspace) tem 4 módulos e 6 arestas entre módulos e reprova S1; `sindresorhus/ky` (pacote único sem `src/` aproveitável) fica `INDETERMINADO`.

## Aproximações conhecidas

- `I` por módulo: o S1 da RQ2 usa o total de módulos do layout, não o de módulos com `I` calculado.
- Cobertura de parse do Python: razão de arquivos com import interno que têm ao menos uma aresta de saída.
- A2 (pares válidos) é medido com os 14 snapshots intermediários para quem passou nos demais critérios da RQ4 (`PASSA` ou `REPROVA`); `INDETERMINADO` só se a medição ainda não rodou.
- A análise da RQ2 usa módulos com SAR encolhido (3 PRs ou mais no período) **e** `I`; o `A_RQ2` do funil é, portanto, um limite superior do N analisável (pendência P-1 do documento v1.3, 13.6).

## Decisão que continua em aberto

Se o responsável quiser que um pacote Python plano ou um pacote TypeScript único tenha mais de um módulo, a regra muda aqui e em `define-modules` **antes** do congelamento. Não foi alterada nesta revisão.
