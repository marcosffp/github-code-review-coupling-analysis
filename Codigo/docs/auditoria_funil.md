# Auditoria do funil v1.3

Revisão completa do funil de filtragem (critérios, ordem de custo, percurso, persistência, fail-fast, monitoramento) em três frentes: leitura linha a linha contra o documento v1.3, testes exaustivos e execução contra a API real do GitHub. Os casos reais estão em `tools/validate_funnel_real.py`.

## O que foi conferido contra a API real

| Caso | Resultado | Conferência independente |
|---|---|---|
| `kennethreitz/records` (Python) | T6 reprova com 16 PRs | busca do GitHub com a mesma janela: 16 |
| `mentalab-hub/explorepy` (Python) | T6 = 165; coleta = 27 PRs, 25 humanos; RQ1 elegível | busca: 165 em qualquer base, 27 na branch `master`, 25 sem o dependabot |
| `pallets/click` (Python) | T6 = 391; coleta = 169 PRs, 147 humanos; RQ1 elegível; S1 reprova (1 módulo) | — |
| `sindresorhus/ky` (TypeScript, pacote único) | RQ1 elegível; RQ2 a RQ4 `INDETERMINADO` (0 arquivos de produção no layout) | — |
| `vuejs/pinia` (TypeScript, monorepo) | RQ1 elegível; estrutura medida: 4 módulos, 6 arestas entre módulos; S1 reprova | — |
| fork (`airockchip/yolov5`) | T1 reprova (`repository is fork`) | — |
| repositório arquivado | passa T1 (arquivado só é gravado); reprova em A1 por contagem | — |
| repositório inexistente | T1 reprova (`unavailable`) | — |
| percurso completo (`revarq-select-repos`, estrelas = 56, meta 2) | 10 candidatos, 2 aprovados; seis tabelas gravadas; `.lock` criado; carimbo em toda linha | — |

## Defeitos achados e corrigidos

| # | Defeito | Efeito | Correção |
|---|---|---|---|
| 1 | Janela do T6 e da coleta inclusiva nas duas pontas (`[início, corte]`) | contava o instante `2026-10-24T00:00:00Z`, fora do período | T6 conta `[início, corte − 1 s]`; a coleta começa 1 s antes do início |
| 2 | Gravações por `replace_matching` (relê a tabela inteira) | custo quadrático com milhares de candidatos | `upsert` quando o armazenamento tem |
| 3 | Erro de dado ou `PermanentError` de **um** repositório | derrubava a coleta (dado) ou a travava para sempre (descarte > 5%) | vira `FALHA` do critério, reavaliada no passe final, sem parar |
| 4 | Coleta de PRs vazia depois de T6 passar | reprovava em A1 (falha técnica virando `REPROVA`) | A1 e A3 `INDETERMINADO` |
| 5 | T5 usava a data no fuso do instante recebido | borda errada fora do UTC | compara a data em UTC |
| 6 | S2 passava com imports não resolvidos e zero arestas | falso aprovado | razão infinita reprova |
| 7 | Chave `max_unresolved_ratio` lida por dois limiares | mudar um mudava o outro | S2 passou a `max_unresolved_edge_ratio` |
| 8 | Evidência de coleta reusada com outra lista de bots | contagem de humanos desatualizada | o digest da lista entra no escopo da evidência |
| 9 | Passe final em candidatos fora do prefixo; lista esgotada sem última chance | chamadas à API gastas e falhas não recuperadas | passe final só no prefixo; última chance ao esgotar |
| 10 | Linhas de avaliação de critérios que não decidem a RQ | linhas órfãs e velhas | só os critérios exigidos pela RQ |
| 11 | Duração de etapa consultada duas vezes somava o intervalo entre elas | T6 aparecia com 41 s | soma das durações |
| 12 | Resultado do evento `harvest` usava A1 de 30 humanos | candidato aprovado aparecia como `REPROVA` no relatório | as três primeiras etapas valem pela RQ1 |
| 13 | Repositório inexistente virava `FALHA` | deveria reprovar em T1 | `NOT_FOUND` em `repository` vira `RepositoryUnavailable` |
| 14 | S1 reprovava com zero arquivos de produção | reprovação sem medida | `INDETERMINADO` |
| 15 | Motivo da falha da estrutura se perdia | relatório dizia só "não medido" | o motivo entra no detalhe |
| 16 | `npx` lia o `package.json` do clone | monorepo com pacotes de mesmo nome abortava (`pinia`) | `--prefix` numa pasta neutra |
| 17 | Roster só no fim | parada antes da meta não deixava nada | roster do prefixo resolvido a cada lote |
| 18 | Documentação com limiares e arquivos do funil antigo | contradizia o código | atualizada |

## Pendências que dependem de decisão ou de trabalho futuro

1. **Branch dos PRs (resolvida).** T6 passou a contar só PRs da branch padrão, a mesma da coleta (`merged_count_between(..., branch)`). Reconferido na API real: explorepy T6 = 27 = coleta; pinia T6 = 33 = coleta.
2. **Regra de módulo (H-2).** Agora versionada em `docs/modulos.md`; a aprovação continua sendo decisão do responsável. Em TypeScript, módulo é pacote de workspace: repositório de pacote único não tem módulo nenhum (RQ2 a RQ4 `INDETERMINADO`). Em Python, um pacote plano é um módulo só (S1 reprova). Sem `docs/modulos.md` o rendimento estrutural fica bem abaixo do que o documento supõe.
3. **Aproximações:** `I` por módulo (S1 da RQ2 usa o total de módulos); cobertura de parse do Python (razão de arquivos com import interno que têm aresta); A2 só existe depois dos 14 snapshots.
4. **Implementado depois da primeira versão desta auditoria:** deduplicação por `databaseId` (`walk.without_duplicates`, determinística pelo primeiro registro) e T5 por `pushedAt` (cai no último commit só se `pushedAt` faltar); `isTemplate` e `diskUsage` são lidos e gravados. **Reparo do PR truncado (F-11):** quando a completação das conexões de um PR falha, ele é refeito com páginas de 20 e, se ainda falhar, rebuscado por um intervalo de `merged` de um segundo com página de 1; só então é descartado e conta no A3 (`pull_request_source._repair`). Defeito do dado (falha ao mapear) não é reparado. **Partição por hash** (`split = "hash"` + `partition_salt`, `domain/rules/hash_partition.py`): confirmada com dados reais (cada aprovado está na fatia do seu hash). **Ramos Q e L:** candidatos diferentes já rodam em paralelo (`--jobs`), então cota e CPU se sobrepõem; dentro de um candidato L usa os PRs de Q (o piloto de estrutura precisa dos SHAs), e rodar L antes custaria clones de quem reprova em A1. Não foi alterado. **Retomada real:** `revarq-select-repos` morto com `SIGKILL` no meio (9 decisões, `.lock` velho) e reexecutado: 9 puladas, 25 concluídas, 0 falhas, 34 decisões únicas, 0 linhas de avaliação duplicadas. **Rate limit:** os limites são lidos de `GET /rate_limit` (confirmado), mas um 403/429 real não foi provocado (esgotaria a cota das contas); segue só com mocks.
5. **Custo local.** A medição de estrutura ainda confere `git diff` em até `pilot_prs` PRs (20), o que o v1.3 não usa como critério; reduzir `pilot_prs` encurta a etapa.
6. **Máquina.** O Preflight exige Node 22; a máquina tem Node 26. Com um Node 22.23.3 portátil no `PATH`, o Preflight real passa em tudo menos na árvore git limpa (há alterações sem commit), e a validação de `pinia` dá o mesmo resultado.
