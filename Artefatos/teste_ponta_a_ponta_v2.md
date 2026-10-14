# Teste ponta a ponta da v2 (etapas 2 a 11) nos candidatos recuperados

Teste feito em ambiente isolado, 2026-10-12 (19:33Z a 20:20Z). A coleta em andamento, seus checkpoints e os `brutos/` originais não foram tocados. Sem commit e sem push. Nenhuma mudança do protocolo foi aplicada à coleta ou ao repositório.

Convenção: **[F]** medido neste teste; **[E]** estimativa; **[D]** desconhecido.

## 1. Candidatos e decisões respeitadas

| Repo | Origem | Entrou no teste? | Motivo |
|---|---|---|---|
| `react-native-community__cli` | aceito pela seleção | sim | |
| `azure__cosmos-explorer` | aceito pela seleção | sim | |
| `ohif__viewers` | aceito pela seleção (3º) | sim, **parcial** | arestas por PR interrompidas a pedido (142 de 439 PRs) |
| `compiler-explorer__compiler-explorer` | recuperado pela variante A (`lib/`) | sim | |
| `rocketchat__rocket.chat.reactnative` | recuperado pela variante A (`app/`) | sim | |
| `bitrise-io__bitrise-workflow-editor` | só com a variante B | **não** | decisão 1: variante B não aplicada. Com a A fica com 1 módulo (`source` → só `javascripts`) e reprova no gate |
| `bluesky-social__social-app` | só com retenção 0,40 | **não** | decisão 2: `min_retained_share` mantido em 0,60 (retidos 0,455) |
| `asyncapi__studio`, `awslabs__generative-ai-cdk-constructs` | só com A4 a 35% | **não** | decisão 3: A4 não flexibilizado |

Ambiente de teste: cópia do código no commit `958a2b3`, variante A ligada só na cópia, `data_dir` próprio, token de uma conta que a coleta não usa (`marcosffp`). Clones e `brutos/` copiados dos candidatos, para evitar novo download.

## 2. Contornos aplicados só no ambiente isolado (a registrar)

| # | Contorno | Motivo | Tipo |
|---|---|---|---|
| C1 | Roster escrito à mão com o `module_count` da variante A para `cosmos-explorer` (20), `compiler-explorer` (20) e `rocketchat` (12) | o `check-repo` legado os rejeitou por C11 | defeito de integração, seção 4 |
| C2 | Arquivos repetidos do mesmo caminho somados em um (`_files`) | `collect-prs` abortava o repo do `cli` | defeito de validação, seção 4 |
| C3 | `ohif` marcado como reserva para sair das etapas finais | arestas por PR interrompidas | decisão do usuário |
| C4 | Cópia de `tools/ts_imports` para o ambiente | **erro meu**: o primeiro run falhou 1.789 PRs por falta do arquivo | erro de ambiente, refeito |

## 3. Tempo e custo (medidos)

| Etapa | Tempo | Requisições de rede | Observação |
|---|---|---|---|
| 2 `collect-releases` | 75 s | 125 | 5 repos |
| 3 `check-repo` | 14 s | 0 | rejeitou 3 de 5 (seção 4) |
| 4 `collect-prs` | 164 s | 101 (195 em cache) | cache dos brutos reaproveitado |
| 5 `extract-edges` (releases) | 51 s | 0 | 36 commits |
| 6 `aggregate-coupling`, `compute-delta` | 6 s, 5 s | 0 | |
| `collect-snapshots` | 11 s | 20 (73 em cache) | 120 snapshots |
| `define-modules` | 3 s | 0 | |
| `extract-snapshot-edges` | 147 s | 0 | 120 unidades, 0 falhas |
| `extract-pr-edges` | ~3 PR/s nos 4 repos; **~7 PR/min no `ohif`** | 0 | 4 repos: 2.844 PRs; `ohif`: 142 de 439 |
| `validate-diff-local` | 268 s | 0 | 100 PRs comparados |
| 8 `validate`, 9 `consolidate`, 10 `compute-metrics`, 11 `analyze` | 12, 14, 3, 18 s | 0 | |

[F] Custo total de API do teste: cerca de 250 requisições de rede, quase todas de releases e snapshots. [D] Pontos de GraphQL por etapa não foram medidos.

[F] **O gargalo de tempo é o `extract-pr-edges` do `ohif`**: ~8,5 s por PR contra ~0,3 s nos outros. [E] ~40 min para os 297 PRs restantes. A causa provável é o clone parcial buscando arquivos sob demanda pela rede.

## 4. Falhas encontradas, classificadas

| Falha | Onde | Natureza | Efeito |
|---|---|---|---|
| `check-repo` rejeita por C11 (`n_modulos = 1`) usando a definição antiga de módulo | 3 de 5 repos, inclusive `cosmos-explorer`, **aceito pela seleção** | **Técnica** (integração da seleção v2 com a checagem legada) | bloqueia as etapas 4 a 7 desses repos |
| `collect-prs` aborta o repo por caminho de arquivo duplicado (PR 2807 do `cli`: `README.md` apagado e recriado) | `cli` | **Técnica** (validação estrita; o dado do GitHub é legítimo) | repo inteiro falha |
| A3 conta PRs de qualquer branch base; a coleta usa só a padrão | `ohif`: 594 contra 439 | **Técnica** (inconsistência de medida) | A3 pode superestimar o volume |
| `extract-pr-edges` sem `tools/ts_imports` | todos os repos | **Erro do ambiente (meu)** | refeito |
| `validate` falha em 246 regras | ver abaixo | misto | |

Detalhe do `validate` (rc = 1):

| Regra | Casos | Natureza |
|---|---|---|
| `pr_edges_cover_the_census` | 240, todos `ohif` | consequência da interrupção pedida |
| `diff_local_gate` | 4 PRs de 100 comparados (`compiler-explorer` 2, `ohif` 1, `rocketchat` 1) | **dado real**: arestas cuja origem fica fora dos arquivos alterados |
| `delta_sample_consistency` | `compiler-explorer`: amostra de ΔI com 0 PRs, esperado 3 | regra do **piloto legado**, fora da v2 |
| `collection_qc_failed` | `rocketchat`: 2 PRs marcados truncados (fora da grade) | dado real, impacto nulo na grade |

[F] Nenhuma reprovação por critério científico apareceu nas etapas 2 a 11 para os 4 repos medidos: as falhas são de integração ou do ambiente.

## 5. Comparação por candidato

| Medida | `cli` | `cosmos-explorer` | `compiler-explorer` (A) | `rocketchat` (A) | `ohif` (parcial) |
|---|---|---|---|---|---|
| Releases (R0 a R5) | 6 | 6 | 6 | 6 | 6 |
| PRs no censo / na grade de 24 janelas | 426 / 401 | 1.174 / 476 | 1.535 / 1.532 | 578 / 435 | 444 / 439 |
| PRs na grade com arquivo de produção (`pr_arestas` ok) | 276 | 439 | 671 | 345 | **91 de 439** |
| PRs sem arquivo de produção | 125 | 37 | 861 | 90 | 51 |
| Snapshots com commit (de 24), datas monotônicas, SHAs distintos | 24, sim, 24 | 24, sim, 24 | 24, sim, 24 | 24, sim, 24 | 24, sim, 24 |
| Módulos (último snapshot) | 14 | 20 | 20 | 12 | 26 |
| Arquivos de produção no escopo / sem dono | 228 / 0 | 540 / 0 | 340 / 0 | 953 / 0 | 1.338 / 0 |
| Maior módulo | 0,16 | 0,55 | 0,37 | 0,36 | 0,22 |
| Arestas entre módulos por janela (mín. a máx.) | 84 a 154 | 1.275 a 1.509 | 310 a 587 | 2.490 a 2.884 | 100 a 406 |
| Não resolvidos internos (workspace/alias) | 24 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| PRs com `churn_total > 0` (entre os ok) | 65 (24%) | 136 (31%) | 159 (24%) | 149 (43%) | 28 (31%) |
| PRs com `churn_entre > 0` | 41 | 122 | 128 | 119 | 13 |
| Unidades módulo × janela com ≥ 3 PRs (RQ4) / módulos | 51 / 10 | 84 / 8 | 81 / 14 | 79 / 8 | não calculado (parcial) |
| `diff_local` (PRs ok / concordância média) | 8 / 1,0 | 23 / 1,0 | 42 / 1,0 | 23 / 1,0 | 4 / 1,0 |
| ΔI legado (piloto) | 3 ok | 3 falha | sem amostra | 3 falha | n/a |
| Tempo medido de `extract-pr-edges` | minutos | minutos | minutos | minutos | ~7 PR/min |

[F] Em todos os repos há 24 janelas com arestas entre módulos, e a resposta **não é degenerada**: 24% a 43% dos PRs com produção têm `churn_total > 0`, contra 2,2% de ΔI não nulo no piloto.

## 6. Quais geraram dados válidos para cada RQ

Critério adotado: **dado válido** quer dizer que as tabelas que a RQ consome existem, estão completas para o repo, têm semântica coerente (não só linhas preenchidas) e variação. **Inferência conclusiva** é outra coisa, e depende do número de repositórios.

| RQ | `cli` | `cosmos-explorer` | `compiler-explorer` | `rocketchat` | `ohif` | Limitação |
|---|---|---|---|---|---|---|
| **RQ1** (distribuição da revisão; SAR por ranks) | **válido** (274 PRs) | **válido** (437) | **válido** (673) | **válido** (338), com a ressalva do QC de 2 PRs truncados fora da grade | **não** (excluído; censo coletado, SAR não calculado) | só 4 repos; SAR por ranks calculado sobre 1.722 PRs de 4 repos |
| **RQ2** (arestas entre módulos ao longo das janelas) | **válido** (24 janelas) | **válido** | **válido** | **válido** | dados existem (24 janelas, 100 a 406 arestas) mas **fora da análise** | `cosmos-explorer` varia pouco (18%); 4 séries |
| **RQ3** (SAR × churn por PR) | **válido** (276 PRs) | **válido** (439) | **válido** (671) | **válido** (345) | **não** (91 de 439 PRs) | `n_repos = 4`; erro padrão agrupado com 4 clusters |
| **RQ4** (SAR × crescimento da fronteira, módulo × janela) | **válido** (51 unidades) | **válido** (84) | **válido** (81) | **válido** (79) | **não** | modelo misto **singular** (variância do efeito aleatório na fronteira); 40 módulos em 4 repos |

### 6.1 O que as análises dizem sobre o poder (medido)

| Verificação | Resultado |
|---|---|
| RQ3 principal: coeficiente do `sar_residual` | 0,48 (IC agrupado 0,18 a 0,78; p = 0,015), n = 1.717, 4 repos |
| RQ4 principal: coeficiente do `sar_encolhido` | 0,117 (IC −0,17 a 0,41; p = 0,43), n = 281, 4 repos; modelo `singular` |
| Confiabilidade do SAR (G8) | split-half **0,042**, Spearman-Brown 0,081, corte 0,5: **abaixo do corte** |
| Poder (G10) | efeito mínimo detectável ≈ 0,99 contra alvo 0,15: **acima do corte** |
| N efetivo (Kish) | 3,6 a 3,9 |

[F] Com 4 repositórios, **os dados são válidos mas a inferência não é conclusiva**. O coeficiente da RQ3 é significativo, mas com 4 clusters e confiabilidade do SAR abaixo do corte, não deve ser lido como resultado. [H] É o mesmo risco de potência que o piloto teve (outra causa: ΔI degenerado).

## 7. Resposta à pergunta do teste

| Pergunta | Resposta |
|---|---|
| Quantos dos candidatos acrescentam dados cientificamente utilizáveis? | **4 de 5** (os 3 aceitos pela seleção menos o `ohif`, mais os 2 recuperados pela variante A): `cli`, `cosmos-explorer`, `compiler-explorer`, `rocketchat`. O `ohif` ficou parcial por interrupção pedida, não por reprovação |
| Os 2 recuperados pela variante A (D2 estendida) valem? | **Sim.** Passaram todas as etapas, com 12 e 20 módulos, 24 snapshots, 345 e 671 PRs com produção e unidades RQ4 suficientes. A cobertura do `compiler-explorer` é de 64% do código de produção |
| O pipeline roda sem intervenção? | **Não.** Dois defeitos de integração/validação (C1 e C2) exigiram contorno, e o `ohif` custa ~40 min para as arestas por PR |
| O gate de estrutura garante dados utilizáveis? | **Parcialmente.** Passar o gate não impediu o `check-repo` legado de rejeitar 3 repos, nem a coleta de PRs de falhar em 1 |

## 8. Decisões necessárias do grupo

1. **Corrigir a integração `check-repo`/seleção v2.** No modo protocolo, o `check-repo` não deve aplicar a definição antiga de módulo (C11) ao que o gate da seleção já aprovou. Sem isso, a v2 não roda por si só em repos de pacote único.
2. **Corrigir a validação de arquivos repetidos** (mesmo caminho apagado e recriado), sem derrubar o repositório inteiro.
3. **Alinhar a contagem do A3 com a coleta** (branch base padrão), ou registrar a diferença.
4. **Aprovar ou rejeitar a extensão D2** (`lib/`, `source/`, `app/`, variante A). Os 2 repos recuperados geraram dados válidos.
5. **Decidir o `ohif`:** completar as arestas por PR (~40 min) ou aceitar como parcial.
6. **Aceitar que 4 repositórios não bastam para inferência**, e decidir a meta de repositórios antes de a análise principal valer.

## 9. Limites do teste

- [F] n = 5 candidatos, 4 completos. Só TypeScript; Python não foi medido.
- [F] Os 4 completos passaram o funil com a configuração **relaxada**, não com os padrões do protocolo.
- [D] O comportamento com repositórios que geram milhares de PRs com muitos arquivos (como o `social-app`).
- [D] Pontos de GraphQL por etapa.
- [F] Os contornos C1 e C2 mudam o resultado do `check-repo` e a coleta de PRs; os números acima valem **com** eles.
