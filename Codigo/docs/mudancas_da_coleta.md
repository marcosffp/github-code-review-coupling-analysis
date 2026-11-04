# Mudanças da coleta

> **Atualização (03/11/2026).** A coleta oficial já foi executada contra o GitHub real e consolidada. As ressalvas abaixo de que algo "ainda não foi executado" descrevem o estado de outubro, antes da coleta, e ficam como registro do que foi planejado e verificado em teste.

> **Coleta do documento v1.3.** Esta página descreve a coleta corrigida do protocolo v2 (releases, grade de 30 dias). O fluxo da coleta v1.3 (funil, 15 snapshots de 90 dias, métricas e análises `_v13`, configuração congelada em `revarq.v13.toml`) está no [README](../README.md#fluxo-da-coleta-do-documento-v13) e em [etapas](etapas.md); `scripts/run_pipeline.sh` não é o caminho dele.

Esta é a página para o grupo: o que a coleta corrigida (Plano 9) muda em relação ao piloto, o que a medição nova (Plano 10: janelas fixas, módulo congelado e respostas de acoplamento por PR) acrescenta e em que ordem rodar, o que o Plano 11 mudou nas métricas e na análise (SAR por ranks, tabelas novas, RQ1 a RQ4 do protocolo), como começar uma coleta nova, o que fazer com o rate limit e com os tokens, o que o grupo ainda precisa decidir e o que ainda **não** está pronto. As siglas L1 a L30 e D1 a D9 são as lições e as decisões do protocolo da nova coleta. Voltar para o [README](../README.md). Os detalhes de cada etapa estão em [etapas](etapas.md).

> Tudo o que está aqui foi conferido no código e nos testes (que usam fakes, repositórios git criados em pastas temporárias e dados sintéticos, sem rede). A coleta corrigida, a medição nova e a análise nova **ainda não foram executadas contra o GitHub real nem sobre clones reais**: a consulta nova de PRs, o custo em requisições, o adaptador SQLite com dados reais, o grimp, o dependency-cruiser e o `npx` com repositórios de verdade não foram observados. A lista do que não foi verificado está em "O que a medição nova não verificou".

## Meta na RQ4 (v1.3.4)

A parada por prefixo e a contagem de "aprovados" passam a olhar a **RQ4** (`APPROVAL_RQ` em `domain/funnel/eligibility.py`), no lugar da RQ1. Como a RQ4 implica a RQ3 e a RQ1, os mesmos 1.000 repositórios servem às três; a RQ2 só vale dentro deles quando o repositório também é elegível a ela. Não muda nenhum critério, limiar, filtro, regra de módulo, a semente, a lista ou o hash da configuração. Entra a chave operacional `selection.walk_batch_floor` (fora do hash, padrão 1; 100 no `revarq.v13.toml`): lote mínimo do percurso, para as pistas não ficarem ociosas quando a meta rende pouco. Passar do que falta é inofensivo, porque o prefixo fecha no aprovado de número `target` e o que vem depois fica fora do roster e do consolidado.

## O que mudou em relação ao piloto

Os dados do piloto passam a ser **exploratórios**. Os números dele não são comparáveis com os da coleta nova.

| Assunto | Piloto | Coleta corrigida |
|---|---|---|
| Amostragem de PRs (L1) | 20 PRs por repositório, sorteados entre os elegíveis (`selection.prs_per_repo`, cota por janela) | **Censo**: todos os PRs integrados na branch padrão com `merged_at` nas janelas, de qualquer autor. A chave `prs_per_repo` é recusada com `ConfigurationError` |
| Elegibilidade (L6) | Só PRs com revisor humano, autor que não é bot e arquivo de produção | Nada é filtrado na coleta. Bots e agentes de IA são **marcados** (`autor_e_bot`, `autor_e_agente_ia`), PRs sem revisão ficam (`teve_revisao_humana = 0`). A regra antiga só escolhe a amostra de ΔI (3 PRs por repositório) e o critério C9 da seleção |
| Texto dos comentários (L7, D5) | Só autor e data | Corpo de reviews, comentários inline e comentários de conversa, **sem truncar**, com id, tipo de conta, `autor_associacao`, `autor_e_bot` e `autor_e_autor_pr` |
| DR (L5) | Contava comentários do próprio autor (34,9% dos contados) | `n_comentarios` não conta o autor, bots nem contas removidas (`ghost`); o texto de um review também não entra. `dr` e `ar` dividem por `n_arquivos_producao` |
| Java (L15, D1) | Incluído (extrator Depends) | **Removido**. Só Python e TypeScript. Dados com `java` e as chaves `extractors.depends_jar`, `depends_heap`, `java_executable` e `github.manifest_files.java` são recusados |
| Armazenamento (L16) | Um CSV por tipo e por integrante, reescrito inteiro a cada gravação; checkpoint reescrito a cada marca | Adaptador **SQLite** (`storage.adapter = "sqlite"`) atrás das mesmas portas; checkpoint de custo constante também no CSV; cada PR gravado de uma vez com os filhos; retomada sem rebuscar os PRs já gravados |
| Tabelas novas | Só `pr_dados` | `pr_arquivos`, `reviews`, `comentarios_inline`, `comentarios_conversa` e `commits_pr` (por integrante, com consolidados); as da medição nova estão em "Medição nova (Plano 10)" |
| Colunas novas de `pr_dados` | | Entre elas `autor_e_agente_ia`, `teve_revisao_humana`, `n_arquivos_producao` e as 18 do protocolo 7.2 (`titulo`, `rotulos`, `autor_associacao`, `pronto_para_revisao_em`, `primeira_revisao_em`, `mesclado_por`, `pais_do_merge`, `metodo_de_merge`, `numero_no_assunto_do_merge`, `base_ref`, `adicoes`, `delecoes`, `arquivos_alterados_total`, `n_commits`, `truncado`, `em_pilha`, `pr_grande`, `cria_ou_remove_modulo`) e, do Plano 10, `janela_fixa`. A lista completa está na etapa 4 de [etapas](etapas.md) |
| Controle de qualidade (protocolo 7.12) | Não havia | `logs/qc_coleta_Pn.csv`, uma linha por repositório; a etapa 8 reprova se alguma não fecha |
| Metadados de execução (7.11) | Não havia | `logs/metadados_Pn.json` (data, hash do código, versões das ferramentas, semente, nome da variável do token, esperas por rate limit, unidades com falha) |
| Entrega dos CSVs | Os próprios arquivos do pipeline | `revarq-export-csv` grava `exportacao/<esquema>_<sufixo>.csv`, determinístico: o SQLite e o CSV geram os mesmos bytes |
| Agentes de IA | Não existiam | Lista padrão (`copilot-swe-agent`, `devin-ai-integration[bot]`, `chatgpt-codex-connector[bot]`) somada a `bots.ai_agent_logins`; um agente de IA também conta como bot |
| Validação | Seis arquivos | Vinte arquivos `_Pn` e 21 regras (onze arquivos e as regras de contagem, de PR truncado, de linhas filhas e o controle de qualidade vieram com o Plano 9; o restante é da medição nova); funciona com `csv` e `sqlite` |
| Mínimo de PRs (`minimum_pull_requests`, 20) | Sobre a amostra | Sobre o total coletado |
| Padrão do `revarq.example.toml` | `storage.adapter = "csv"`, `data_dir = "../dados"` | `storage.adapter = "sqlite"`, `data_dir = "../dados_coleta"` |

Chaves de configuração removidas: `selection.prs_per_repo`, `extractors.depends_jar`, `extractors.depends_heap`, `extractors.java_executable` e `github.manifest_files.java`. Chave nova: `bots.ai_agent_logins`. Efeitos nos números (DR, AR, SAR, amostra de ΔI) estão em "O que mudou em relação ao piloto" no fim de [etapas](etapas.md).

## Como começar uma coleta nova

1. Copie `revarq.example.toml` para `revarq.toml` e ajuste `run.member`. O exemplo usa a pasta nova `../dados_coleta` e o adaptador `sqlite`.
2. **Use uma pasta de dados nova e vazia.** Os arquivos do piloto (`../dados`, versionados no repositório) não são lidos: um `pr_dados_Pn.csv` sem as colunas novas, ou com `java`, é recusado na leitura com uma mensagem que aponta a causa. Também não reaproveite um `brutos/` antigo: a consulta de PRs mudou e a chave do cache mudou com ela, então a primeira execução refaz todas as requisições.
3. Remova do seu `revarq.toml` antigo as chaves removidas (acima), se você partiu de uma cópia antiga.
4. Defina o token só na variável de ambiente (veja abaixo) e teste com `--only owner__name` em um repositório antes de rodar tudo.
5. Para a medição nova e a análise nova, descomente `[study]` e defina `window_end` (veja "Medição nova (Plano 10)"). Sem `window_end` o pipeline roda só as etapas do piloto. A seção `[analysis]` é opcional (veja "SAR por ranks e análise do protocolo (Plano 11)").
6. Rode as etapas na ordem (ou `scripts/run_pipeline.sh` / `.fish`, que já incluem as etapas da medição nova quando `window_end` está configurado e terminam com a exportação).
7. Sem o orquestrador, depois das etapas por integrante rode `revarq-consolidate`, `revarq-compute-metrics` e `revarq-analyze` (nessa ordem) e, ao final, `uv run revarq-export-csv --config revarq.toml` para gerar os CSVs em `exportacao/`.

Não troque `storage.adapter` no meio de uma coleta: os dados não são migrados entre adaptadores. Não rode dois comandos ao mesmo tempo na mesma pasta de dados e no mesmo integrante. Os arquivos `work/`, `brutos/` e os bancos são grandes; o `.gitignore` ignora `brutos/`, `dados_coleta/work/` e `dados_coleta/**/*.sqlite*`. O que entra no git é decisão do grupo.

## Qual adaptador usar

- **`sqlite` (padrão)**: use para o censo. Cada PR é gravado numa transação, sem reescrever arquivos.
- **`csv`**: funciona em todas as etapas e é igual em resultado, mas cada gravação de PR reescreve os arquivos inteiros, então o custo total cresce com o quadrado do número de PRs (O(N²)) e não serve para a escala do censo. Fica para repositórios pequenos e testes.

Verificado: o teste de ponta a ponta `tests/e2e/test_storage_adapters.py` roda as etapas 2 a 10 (releases até métricas, com a validação) com os dois adaptadores e compara os registros; o sorteio da etapa 1 grava pelas mesmas portas de armazenamento, mas com o SQLite só foi exercitado até a avaliação (o sorteio é substituído no teste). A consolidação, as métricas, a análise (etapa 11) e a exportação rodam, em `csv` e `sqlite` e com `--jobs` 1 e 4, no teste de ponta a ponta `tests/e2e/test_analysis_stages.py` (veja "SAR por ranks e análise do protocolo (Plano 11)"). Os CSVs que o grupo entrega saem de `revarq-export-csv`.

## Rate limit e tokens

- O censo traz todos os PRs integrados de cada repositório, com reviews, comentários, commits e arquivos. O custo por página de busca no pior caso é de 1.473 nós por PR (36.825 nós com a página padrão de 25 PRs, contra o limite de 500.000 do GitHub). O número real de requisições com dados reais é desconhecido; observe a linha `http: ... requests ...` que as etapas 1, 2 e 4 imprimem e `logs/metadados_Pn.json`.
- O limite é **por token** (5.000 por hora no GraphQL); mais threads (`--jobs`) não aumentam o orçamento. Com mais tokens em `GITHUB_TOKENS` (separados por vírgula) o orçamento cresce. O pipeline espera o reset sozinho, o que pode levar até uma hora por espera.
- As respostas ficam em `brutos/`: repetir a execução quase não gasta cota. O cache não expira.
- **O token só vai na variável de ambiente** (`GITHUB_TOKENS`). Nunca em conversa, em arquivo versionado, em log, em teste ou em mensagem de commit. Se um token vazou, revogue-o. O pipeline não grava o valor do token em `brutos/`, nos metadados nem nas mensagens de erro (só o **nome** da variável vai para `metadados_Pn.json`).

## O que o grupo ainda precisa decidir ou corrigir

Itens do protocolo marcados **[calibrar]** (cortes propostos que um piloto deve confirmar ou ajustar **antes** da coleta completa, registrando o ajuste):

- Mediana de pelo menos 20 PRs revisados por janela de 30 dias, e no máximo 10% das janelas com menos de 8 (seção 5.2).
- Commits sem PR abaixo de 30% dos commits (5.3).
- Entre os PRs revisados, 20% a 80% com pelo menos um comentário inline (5.3).
- Pelo menos 20% das arestas de arquivo cruzando fronteira de módulo (5.5).
- Os três cortes do `[study]` marcados `[calibrar]` no `revarq.example.toml`: `unresolved_ratio_max` (0,3), `diff_local_gate_prs` (100) e `diff_local_min_agreement` (0,95). Os valores padrão são as propostas do protocolo; o piloto confirma ou ajusta (veja "Medição nova (Plano 10)").

Outros pontos que dependem do grupo ou do código atual:

- **Lista padrão de agentes de IA.** Os três logins acima são um ponto de partida curto e precisam ser **confirmados pelo grupo**; o que faltar entra em `bots.ai_agent_logins`. A comparação ignora maiúsculas e minúsculas.
- **Divisão do sorteio.** Sem Java, as linguagens são TypeScript (P3 e P4) e Python (P5 e P6): **P1 e P2 não recebem repositórios**. A divisão entre os seis integrantes e a nova seleção de repositórios ficam para o Plano 12 (hoje são 20 titulares e 4 reservas por linguagem, 10 e 2 por integrante da dupla).
- **`caminho_anterior` fica vazio** em `pr_arquivos`, porque o GraphQL não informa o caminho anterior de um arquivo renomeado. As etapas `extract-pr-edges` e `validate-diff-local` obtêm o par de caminhos do git quando precisam (veja "Renomeações" em "Limites conhecidos"); a tabela não é regravada.
- **`metodo_de_merge` nunca vale `rebase`**: `merge` (2 ou mais pais), `squash` (1 pai e `(#N)` do próprio PR no fim do assunto) ou `unknown`. Confirmar rebase exige comparar com a lista de arquivos do PR.
- **`primeira_revisao_em`** conta só atividade de humanos que não são o autor (reviews e comentários inline); comentário de conversa não conta.
- **`em_pilha` é sempre 0** no censo (só entram PRs com base no branch padrão). **`cria_ou_remove_modulo`** fica vazio até `revarq-extract-pr-edges` rodar (e continua vazio nos PRs cuja extração falhou). A coluna `janela_fixa` só é preenchida com `[study]` configurado; `janela` passa a poder ficar vazia, para o PR que só pertence à grade fixa.
- **PRs truncados** (`truncado = 1`) ficam no armazenamento e fazem o controle de qualidade da coleta reprovar; é preciso decidir o que fazer com eles (a contagem deve ser reportada).
- **Critério C9 e amostra de ΔI** ainda usam a regra antiga de elegibilidade.


## Medição nova (Plano 10)

O Plano 10 acrescenta ao pipeline os dados de medição que o protocolo pede para RQ3 e RQ4: janelas fixas de 30 dias, módulo com dono único e layout congelado, arestas por snapshot com o módulo de cada ponta, os imports não resolvidos e as respostas de acoplamento em camadas por PR. A migração é aditiva: as etapas 1 a 11 do piloto (releases, ΔI, ASI) **não mudaram**, e a coluna `janela_fixa` de `pr_dados` fica ao lado de `janela`. A troca das métricas e da análise para as tabelas novas foi o Plano 11 (seção abaixo). Os detalhes de cada etapa estão em [etapas](etapas.md); a resolução de imports, em [extratores](extratores.md).

### Ordem de execução

Cada integrante roda as etapas do piloto até `revarq-compute-delta` (as etapas novas exigem, no mínimo, `revarq-collect-prs`) e depois, com `[study] window_end` configurado, as etapas da medição nova **nesta ordem**:

| # | Comando | Depende de | Escreve |
|---|---|---|---|
| 1 | `revarq-collect-snapshots` | `repos_Pn`, API (token) | `snapshots` (o commit no fim de cada janela) |
| 2 | `revarq-define-modules` | `snapshots`, clone | `modulos`, `modulos_resumo`, `modulos/<owner__name>/modules.json` |
| 3 | `revarq-extract-snapshot-edges` | `snapshots`, `modulos`, clone | `arestas_snapshot`, `nao_resolvidos`, `snapshot_modulos` |
| 4 | `revarq-extract-pr-edges` | `pr_dados`, `pr_arquivos`, `snapshots`, clone (precisa de `collect-prs` e `define-modules`) | `pr_arestas` e a coluna `cria_ou_remove_modulo` de `pr_dados` |
| 5 | `revarq-aggregate-module-windows` | `snapshot_modulos`, `arestas_snapshot`, `pr_dados`, `pr_arestas` | `modulo_janela` |
| 6 | `revarq-validate-diff-local` | `pr_arestas`, `modulos`, clone | `diff_local` (em `validacao/`) e `validacao/diff_local_resumo_Pn.csv` |
| 7 | `revarq-validate` | os vinte arquivos `_Pn` | `logs/validacao_Pn.txt` e `logs/extratibilidade_Pn.csv` |
| 8 | `revarq-export-csv` | o armazenamento | `exportacao/<esquema>_<sufixo>.csv` |

`revarq-validate` vem **depois** das etapas novas porque confere as tabelas delas (cobertura, razão de não resolvidos, gate). Se `define-modules` for refeito com outro resultado, refaça `extract-snapshot-edges`, `extract-pr-edges` e `aggregate-module-windows` com `--force`. Com `scripts/run_pipeline.sh` ou `.fish`, as etapas 1 a 6 entram sozinhas em cada cadeia, antes de `revarq-validate`, quando o `revarq.toml` tem `window_end` (linha não comentada); sem ele a cadeia é a do piloto, e `revarq-export-csv` é sempre o último passo. A consolidação (etapa 9) também junta as tabelas novas.

### Tabelas e arquivos novos

| Tabela ou arquivo | O que guarda | Etapa |
|---|---|---|
| `snapshots` (`snapshots_Pn`) | Um commit por repositório e janela fixa (`sha` vazio se o repositório é mais novo que a janela) | `collect-snapshots` |
| `modulos`, `modulos_resumo` | Layout congelado no último snapshot (módulo, raiz, regra, número de arquivos) e o resumo por repositório | `define-modules` |
| `modulos/<owner__name>/modules.json` | O mesmo layout, determinístico e versionável | `define-modules` |
| `arestas_snapshot` | Arestas arquivo a arquivo do snapshot, com módulo de origem e de destino e o tipo (`intra`, `entre`, `ignorada`) | `extract-snapshot-edges` |
| `nao_resolvidos` | Imports que não viraram aresta, por snapshot e tipo (`workspace`, `alias`, `externo`), sempre as três linhas | `extract-snapshot-edges` |
| `snapshot_modulos` | Arquivos por módulo em cada snapshot (zero se o módulo ainda não existia) | `extract-snapshot-edges` |
| `pr_arestas` | Por PR: `churn_total`, `churn_entre`, `churn_intra`, `delta_fronteira` e os valores por arquivo, módulos tocados e marcas | `extract-pr-edges` |
| `modulo_janela` | Por módulo e janela com snapshot: `b` (arestas de fronteira), `b_anterior` e os crescimentos relativo, absoluto e por 30 dias | `aggregate-module-windows` |
| `diff_local` e `validacao/diff_local_resumo_Pn.csv` | Concordância entre a extração local ao diff e a completa, em PRs sorteados | `validate-diff-local` |
| `logs/extratibilidade_Pn.csv` | Razão de não resolvidos por repositório | `revarq-validate` |

As colunas de cada uma estão em [etapas](etapas.md). Com `storage.adapter = "csv"` as tabelas ficam em `dados/` (e `diff_local` em `validacao/`); com `sqlite`, em tabelas de mesmo nome. A exportação (`revarq-export-csv`) inclui todas.

### Opções de `[study]`

A seção é opcional (comentada no `revarq.example.toml`). Sem a seção, ou sem `window_end`, o pipeline do piloto roda como antes.

| Chave | Padrão | Observação |
|---|---|---|
| `window_end` | sem padrão | Data ISO do último dia da grade. Obrigatória para `collect-snapshots`; ativa a janela fixa na coleta de PRs e as etapas novas nos scripts |
| `window_days` | 30 | Largura da janela, em dias |
| `window_count` | 24 | Número de janelas |
| `unresolved_ratio_max` | 0,3 | **[calibrar]**: razão máxima de não resolvidos (`workspace` + `alias`) sobre arestas medidas (G4) |
| `diff_local_gate_prs` | 100 | **[calibrar]**: PRs por linguagem comparados no gate |
| `diff_local_min_agreement` | 0,95 | **[calibrar]**: concordância mínima média por linguagem (G6) |
| `large_pr_files` | 100 | PR com pelo menos este número de arquivos é marcado `pr_grande` |

Os três marcados **[calibrar]** são propostas do protocolo que viraram padrão; o piloto da medição nova deve confirmá-los ou ajustá-los antes da coleta completa, registrando o ajuste. A configuração recusa valores inválidos: `window_days`, `window_count`, `diff_local_gate_prs` e `large_pr_files` precisam ser inteiros positivos, `unresolved_ratio_max` não pode ser negativo e `diff_local_min_agreement` fica em (0, 1].

### Limites conhecidos

- **Só arestas de saída dos arquivos alterados.** A extração local ao diff conta as arestas cuja origem é um arquivo de produção alterado pelo PR. Uma aresta que chega a esse arquivo vinda de um arquivo não alterado não entra, e um PR que remove ou renomeia um arquivo importado por outro não alterado deixa a aresta do outro fora da conta. O gate (`aresta_fora_do_diff`) mede isso.
- **Renomeações.** Uma renomeação conta como o caminho antigo removido mais o novo adicionado, e isso depende do caminho anterior, que o GraphQL do GitHub não informa (`caminho_anterior` continua vazio em `pr_arquivos`; esta mudança não regrava a tabela). **Resolvido:** a etapa `extract-pr-edges` pergunta ao git (`git diff -M --name-status -z pai merge`) o par de caminhos dos arquivos `renamed` sem caminho anterior, só nos PRs que têm algum, e usa o caminho antigo em memória para ler o arquivo no commit pai; o gate `validate-diff-local` usa os mesmos pares para comparar a lista de `git diff --name-only --no-renames` com a de `pr_arquivos` (caminho novo e antigo). Cópia (`copied`) não precisa do par: só o arquivo novo conta. **Resta:** a detecção do git usa o limiar padrão de 50% de semelhança, então uma renomeação que o GitHub reconheceu e o git não (ou o contrário) segue contada como arquivo adicionado, e a lista do gate pode não coincidir; quando o git não responde ou não detecta, a etapa grava uma nota no log (`renamed files without a previous path ...`) e mantém o comportamento anterior. Em clone parcial, a comparação de conteúdo de renomeações inexatas faz o git buscar os blobs que faltam (uma renomeação exata não precisa deles). Testado com repositórios git reais; não observado com dados reais do GitHub.
- **A razão de não resolvidos exclui o `externo`.** O tipo `externo` (pacotes npm, relativos inexistentes) fica gravado e no relatório, mas não entra na razão; senão qualquer repositório TypeScript reprovaria.
- **Razão agregada.** A razão é somada nos snapshots do repositório. Uma janela ruim pode ficar escondida pelas boas; `nao_resolvidos` guarda a contagem por snapshot, mas a regra confere só o total.
- **Resolvedor do TypeScript.** Só o `tsconfig.json` mais próximo conta, sem seguir `references`; `extends` para pacote npm é ignorado; todo `package.json` com `name` fora da raiz e de `node_modules` vira pacote do workspace; blobs acima de 2 MiB viram erro do arquivo (a lista completa está em [extratores](extratores.md#extração-local-ao-diff)). O dependency-cruiser aceita um único `--ts-config` por execução, e o que ele deixa sem resolver é resolvido de novo pelo `TsImportResolver`.
- **O módulo `core` do TypeScript é um acréscimo ao protocolo.** O protocolo define `core` só para Python. Em TypeScript de pacote único, os arquivos soltos de `src/` formam o módulo `core` (regra `ts_src_core`) em vez de ficar sem dono.
- **Rebase-merge.** O pai de um PR é o primeiro pai do commit de merge. Em PR integrado por rebase, o diff do pai ao merge cobre só o último commit, e `metodo_de_merge` nunca vale `rebase`, então esses PRs não são identificados.
- **O gate depende de `pr_arestas`.** O sorteio só considera PRs com linha `ok` em `pr_arestas`; mudar `pr_arestas` ou `pr_dados` muda a amostra (use `--force`). Os cortes de tamanho do estrato (50 e 500 linhas) são uma escolha desta implementação.
- **Valores brutos em `modulo_janela`.** Sem winsorização e sem mínimo de PRs por unidade; ambos são da análise.
- **ΔI e ASI do piloto continuam** no pipeline (as etapas 5 a 7 e a regra de validação delas); a remoção não foi feita e está em "O que ainda falta".

### O que a medição nova não verificou

Os testes usam fakes e repositórios git criados em pastas temporárias, sem rede e sem token. **Não foi verificado**:

- nada contra o GitHub real: nem o `history(until: ...)` do snapshot (inclusive no instante exato do fim da janela), nem a coleta de PRs com a janela fixa;
- nada sobre clones reais dos repositórios do estudo: o custo e o tempo de `extract-snapshot-edges` e de `validate-diff-local`, a busca de blobs em clone parcial pela rede e o comportamento do GitHub com os `git fetch` por lote;
- o grimp, o dependency-cruiser e o `npx` com repositórios reais: os testes das etapas usam extratores falsos nos limites, e que o campo `module` de uma dependência `couldNotResolve` do dependency-cruiser é sempre o especificador escrito no código não foi conferido;
- o TypeScript real: os testes que precisam de Node com o `typescript` instalado (`ts.preProcessFile`) são pulados quando ele não existe; nesta máquina de desenvolvimento 8 foram pulados;
- os padrões **[calibrar]** (`unresolved_ratio_max`, `diff_local_gate_prs`, `diff_local_min_agreement`) em dados reais;
- o `scripts/run_pipeline.fish`: o `fish` não estava instalado, então a edição das etapas novas nele espelha a do `.sh` (testado com executáveis falsos) mas não foi executada.

## SAR por ranks e análise do protocolo (Plano 11)

O Plano 11 muda **como se mede e como se analisa**; a coleta e a medição do Plano 10 não mudam. Os detalhes de colunas e fórmulas estão em [etapas](etapas.md) (etapas 10 e 11) e a leitura dos números em [análise](analise.md).

### O que muda

| Assunto | Antes (piloto) | Agora (com `[study] window_end`) |
|---|---|---|
| SAR | Min-max sobre caudas pesadas, média de quatro componentes | **SAR principal = média dos ranks percentis** de `dr`, `ti`, `ar` e `nr`, sobre a população principal (todas as linguagens juntas); min-max e winsorizado (p1/p99) ficam como sensibilidades; os componentes e as contagens de revisão são guardados |
| População | PRs elegíveis (amostra) | **Todos os PRs integrados do censo** dos titulares com `janela_fixa` e arquivo de produção, incluindo os sem revisão, os de bot e os de agente de IA (marcados). Sensibilidades nomeadas: só revisados, sem bots, sem agentes de IA, sem criação ou remoção de módulo, sem PRs grandes |
| Explicativas | `sar` | RQ3: `sar_residual` (SAR menos o efeito de tamanho, módulos, tipo e repositório). RQ4: `sar_encolhido` (média por módulo × janela, encolhida por empirical Bayes) |
| Tabelas | `metricas_pr`, `metricas_release` | Essas continuam; novas: `metricas_pr_sar` e `metricas_modulo_janela` (consolidadas, em `metricas/` ou nas tabelas do `revarq_consolidado.sqlite`) |
| Análise | RQ1 a RQ4 do piloto (Spearman, OLS com erro padrão clássico, ΔI e ASI) | RQ1 a RQ4 do protocolo: descritivas e concentração, arestas por janela com modelo misto e Mann-Kendall, OLS com erro padrão agrupado por repositório, modelo misto por repositório e módulo, bootstrap de repositórios, poder e atenuação; toda tabela leva `classe` |
| Arquivos do piloto | `analise/rq*.csv`, `graficos/rq*.png` | **Renomeados** `analise/piloto_*` e `graficos/piloto_*`, com a coluna `classe = exploratoria_piloto`. Os nomes `rq*` agora são das análises novas |

Sem `[study] window_end` nada disso roda: a etapa 10 grava só `metricas_pr` e `metricas_release`, e a etapa 11 roda só as análises do piloto (e aborta, como antes, se os dados do piloto faltam). Com `window_end` mas sem dados do piloto (uma coleta nova sem `delta_pr`), a etapa 11 pula as análises do piloto com um aviso.

### Ordem de execução

Depois das etapas por integrante (as do piloto e as da medição nova, até `revarq-validate`), com os seis integrantes entregues:

```bash
uv run revarq-consolidate --config revarq.toml
uv run revarq-compute-metrics --config revarq.toml
uv run revarq-analyze --config revarq.toml
uv run revarq-export-csv --config revarq.toml
```

`revarq-compute-metrics` precisa dos consolidados de `pr_dados` e `releases` (mesmo na parte nova) e, para as tabelas novas, de `repos`, `reviews`, `comentarios_inline`, `comentarios_conversa`, `pr_arestas` e `modulo_janela`. `revarq-analyze` precisa antes de `revarq-compute-metrics`. O `scripts/run_pipeline.sh` e `.fish` já encadeiam essas etapas.

### Opções de `[analysis]`

A seção é opcional (comentada no `revarq.example.toml`); ausente, valem os padrões. As análises do protocolo só rodam com `[study] window_end`. A semente do bootstrap e dos splits da confiabilidade é `run.seed`.

| Chave | Padrão | Observação |
|---|---|---|
| `bootstrap_replicates` | 2000 | Reamostragens do bootstrap de repositórios inteiros (inteiro ≥ 1). Os testes usam 30 |
| `reliability_min` | 0,5 | **[calibrar]** G8: corte do `split_half_r` do SAR em `confiabilidade_sar.csv` (em (0, 1]) |
| `mde_target` | 0,15 | **[calibrar]** G10: corte do ρ mínimo detectável conservador em `poder.csv` (entre 0 e 1) |
| `min_prs_per_unit` | 3 | **[calibrar]** RQ4: mínimo de PRs por unidade módulo × janela (inteiro ≥ 1) |
| `growth_clip_percentiles` | `[1, 99]` | **[calibrar]** RQ4: percentis em que o crescimento relativo é limitado (dois números crescentes entre 0 e 100) |

G8 e G10 só informam (`ok`, `abaixo do corte`, `acima do corte`, `indeterminado`): não interrompem a análise. Valores inválidos dão `ConfigurationError`.

### O que foi verificado

- Os cálculos têm testes unitários que comparam com cálculo à mão ou com chamadas diretas ao statsmodels e ao scipy (ranks, residual, encolhimento, OLS agrupado, modelo misto, bootstrap, poder).
- `tests/e2e/test_analysis_stages.py` roda, sobre o mundo sintético do Plano 10 (git real, PRs falsos, extratores de referência), a medição inteira e depois `revarq-consolidate`, `revarq-compute-metrics` e `revarq-analyze` em `csv` e `sqlite`, com `--jobs` 1 e 4 (Python) e uma amostra das variantes em TypeScript; as tabelas de `analise/` e as de métricas exportadas são iguais byte a byte entre as variantes, e rodar de novo não muda nada. Esse mundo tem um repositório por linguagem, então os modelos principais voltam com `status` diferente de `ok` (`single_cluster`, `single_group`); o teste confere que o motivo vem explícito, que toda tabela tem a coluna `classe`, que as saídas `piloto_*` existem e que, sem `[study]`, as `piloto_*` saem iguais às de antes.
- O mesmo arquivo monta, direto nos consolidados, repositórios, PRs e módulos × janelas suficientes para ajustar (16 repositórios, 400 PRs, 384 unidades), com um efeito conhecido injetado (+0,5 e −0,5), e confere que o RQ3 e o RQ4 recuperam o sinal e a ordem de grandeza nas linhas `principal`, com o bootstrap `ok`.
- Tempo, medido uma vez nesse conjunto sintético, nesta máquina: a etapa `revarq-analyze` levou cerca de 1 s com 30 reamostragens e cerca de 4 s com 2.000. É uma medida de ordem de grandeza **do conjunto sintético**; o custo com dados reais não foi observado.

### O que ainda não está bem definido ou não foi verificado

- **Dados reais.** Nada disso rodou sobre uma coleta de verdade. Os cortes **[calibrar]** (G8, G10, mínimo de PRs por unidade, percentis do crescimento) são propostas do protocolo, e o piloto da medição deve confirmá-los ou ajustá-los antes da análise principal.
- **"ρ" contra coeficiente padronizado.** O protocolo fala em ρ (|ρ| ≥ 0,30; ρ mínimo detectável). O código calcula o **coeficiente padronizado** do modelo ajustado (`coeficiente × dp(x) / dp(y)`), que não é o ρ de Spearman, e usa a fórmula de Fisher z para o poder como aproximação. As colunas ainda se chamam `rho_min_*` e `ic_exclui_030_*`. O texto final precisa dizer qual das duas coisas está sendo reportada (veja "A escala do efeito" em [análise](analise.md)).
- **Janela de 60 dias.** É montada de duas janelas de 30 dias (`2k − 1` e `2k`), com o crescimento entre `b[2k]` e `b[2k−2]` e o SAR encolhido de 30 dias ponderado por `n_prs`; não há extração nem encolhimento de 60 dias. É uma aproximação da sensibilidade do protocolo.
- **Custo do bootstrap.** Cada réplica refaz o OLS (RQ3 e RQ4) e, no RQ4, o corte dos percentis; o modelo misto não é refeito. O tempo medido é do conjunto sintético pequeno. Com dezenas de repositórios, dezenas de milhares de PRs e 2.000 réplicas ele pode ser bem maior, e isso não foi medido.
- **População "humana".** O protocolo diz "PRs humanos integrados"; o código inclui bots e agentes de IA, marcados, na população principal e os tira só nas sensibilidades. Decidir antes da análise principal se isso é o desejado.
- **Itens do protocolo (seção 9) sem implementação:** o pareamento entre as secundárias do RQ3, a secundária repositório × janela do RQ4, a robustez "sem repositórios no extremo de extratibilidade" e a replicação exploratória com os repositórios antigos (o formato novo não lê os dados do piloto). Também não há os gráficos de concentração e de efeito principal com IC: os gráficos são histogramas (RQ1), linhas (RQ2) e dispersões (RQ3 e RQ4).
- **Independência.** Um PR que toca vários módulos entra em várias unidades módulo × janela; o encolhimento e o SAR por ranks não são refeitos dentro do bootstrap.

## Seleção do protocolo (Plano 12)

O Plano 12 refaz a etapa 1 (`revarq-select-repos`) e a checagem por candidato (`revarq-check-repo`) para seguir a seção 5 do protocolo. O procedimento, passo a passo, está em "Modo `protocol`" na [etapa 1](etapas.md); as opções, com os padrões, estão na seção `[selection]` do `revarq.example.toml`.

### O que muda

| Assunto | Piloto (`mode = "pilot"`) | Protocolo (`mode = "protocol"`) |
|---|---|---|
| Como escolhe | Mais estrelados por linguagem, sorteio de 24 (20 titulares e 4 reservas) | Lista de candidatos pela API (universo e atividade), salva com data em `candidatos_lista_<data>.csv`, **ordenada pelo hash da semente 42** (as duas linguagens juntas) e percorrida em ordem até **1.000 aprovados**, por prefixo (funil v1.3) |
| Linguagens | TypeScript, Python e Java | TypeScript e Python (sem Java) |
| Rejeições | Só `criterio_reprovado` em `selecao_candidatos_Pn.csv` | `candidatos_decisao_<Pn>.csv` (decisão por RQ) e `candidatos_avaliacao_<Pn>.csv` (cada critério, com estado, valor e limiar); U1–U6, A1–A4, R1–R4 e M1 do protocolo antigo foram removidos |
| Os 46 do piloto | Não se aplica | Excluídos pela lista em `[selection] excluded_repos_file` (`Artefatos/repos_antigos.csv`) |
| Estrutura e extratibilidade | C11 e C12 em `check-repo`, com promoção de reserva | Por candidato, no percurso, depois de T1 a T6, A1 e A3 e só com o gate de clone (S2 e S1 por RQ, a partir da medição em até `pilot_prs` = 20 PRs); a medição fica na evidência bruta (recurso `structure`) e a reprovação estrutural só afeta as RQs estruturais |
| Lista que acaba | Aborta com a contagem | Não é erro: a etapa registra quantos aprovados obteve; abrir as rodadas R2/R3 (nova data em `list_dates`) continua em ordem, **sem substituir à mão** e sem reordenar o que já foi avaliado |

### Divisão entre os integrantes

No piloto, a posição no sorteio decidia (ímpares para o primeiro da dupla, pares para o segundo) entre seis integrantes fixos, P1 a P6, e sem Java o P1 e o P2 ficaram sem repositórios. Agora `[run] members` lista os integrantes (padrão `["P1", "P2", "P3", "P4", "P5", "P6"]`) e `[selection] split = "round_robin"` distribui os aprovados, na ordem do percurso, um a um. Titular e reserva deixam de existir: a meta é 1.000 aprovados. O resto do pipeline lê o roster de cada integrante como antes. Com `mode = "pilot"` valem a paridade e os seis integrantes fixos.

### O que continua [calibrar]

São as propostas do protocolo que viraram padrão de `[selection]` e devem ser confirmadas com dados reais antes da seleção definitiva:

- a mediana de pelo menos 20 PRs revisados por janela de 30 dias, com no máximo 10% das janelas abaixo de 8 (`min_median_reviewed_per_window`, `low_window_reviewed_prs`, `max_low_window_ratio`);
- commits sem PR abaixo de 30% (`max_commits_without_pr_ratio`);
- de 20% a 80% dos PRs revisados com pelo menos um comentário inline (`min_inline_comment_ratio`, `max_inline_comment_ratio`);
- pelo menos 20% das arestas cruzando fronteira de módulo (`min_cross_module_edge_ratio`).

Os demais cortes (70% de código da linguagem, 36 meses de histórico, 1.000 a 8.000 PRs integrados, 60% de PRs com revisão humana, bots e IA abaixo de 20%, 80% de merge ou squash, 8 a 60 módulos, nenhum módulo com mais de 40% dos arquivos, 90% de concordância do `git diff`, 60 s por commit) são decisões do plano e não estão marcados como [calibrar].

### Limites conhecidos

- **Aproximações.** Submódulos e código vendorizado são aproximados por `.gitmodules` mais `vendor/` ou `third_party/` com mais de 30% dos arquivos. O método `rebase` não é inferível dos dados baratos: a regra de merge usa `merge` e `squash` inferidos.
- **Dados reais.** Como o resto da coleta nova, a seleção do protocolo foi exercitada com fontes falsas e git local; **não foi executada contra o GitHub real**, então o tamanho da lista de candidatos, o custo em requisições e a taxa de aceitação por critério são desconhecidos.
- **A lista dos 46.** `Artefatos/repos_antigos.csv` tem os 46 titulares do piloto (14 TypeScript, 13 Python e 19 Java). Os reservas e os rejeitados na checagem do piloto não estão nela e podem ser selecionados.

## Pré-coleta v1.3.3 (2026-10-17): o que mudou e como rodar em grupo

Conferido numa simulação de seis integrantes com 5 repositórios (faixa de 1000 a 1100 estrelas, não o universo da R1): os dados dessa simulação **não são resultado do estudo**.

**O que mudou no código** (versão dos critérios `v1.3.3`; quem rodar código anterior grava a versão antiga e `revarq-consolidate`/`revarq-check-prefix` recusam a mistura):

- **`partition_margin` fora do hash e roster conferido.** A margem só dimensiona o trabalho de cada máquina, então quem ficar aquém do prefixo pode aumentá-la sem mudar o hash (antes a mensagem mandava aumentar `target_approved`, que muda o hash e impede a retomada). `revarq-consolidate` recusa se um aprovado do prefixo não tem linha no roster.
- **Coleta antes do corte, com complemento depois** (H-8 do documento). `coletar.sh` pode começar a qualquer momento e só exige a lista oficial; as respostas HTTP e as evidências do funil que cobrem a janela do estudo e foram obtidas antes do corte (`[study] window_end` + 1 dia, 00:00 UTC) "vencem" quando ele passa (`domain/rules/staleness.py`, `adapters/github/http/staleness.py`, `RecordingEvidence`). `scripts/complementar.sh` (depois do corte) roda `revarq-select-repos --force` e busca de novo só o que venceu; o resto vem do cache. `medir.sh`, `fechar.sh` e `complementar.sh` só rodam depois do corte, e `revarq-consolidate` recusa evidência de antes do corte dentro do prefixo (`application/funnel_v13/freshness.py`). Medido com o GitHub real: uma coleta antes do corte fez 64 requisições à rede; o complemento com o relógio depois do corte fez 68, das quais 51 vieram do cache e 17 foram à rede, e decisões e PRs não mudaram. Critérios na versão `v1.3.3`.
- **Corte no prefixo global.** `revarq-consolidate` mantém só os repositórios até a posição `K` do aprovado de número `target_approved` (4.5 do documento). Antes juntava tudo o que cada máquina aprovou (até `1 + partition_margin` vezes a meta).
- **`fechar.sh` fecha.** No fluxo v1.3 (`snapshot_grid = "calendar"`) o `revarq-analyze` não tenta mais as `rq1` a `rq4` do Plano 11 (pedem `metricas_pr_sar`, `metricas_modulo_janela` e `pr_arestas`); as análises `_v13` rodam e o `export-csv` chega a ser executado.
- **`production_loc` (RQ1) é contada no snapshot final.** Antes era contada depois de trocar a árvore do clone para o primeiro snapshot e para os PRs do piloto, e saía `None` ou de outro commit.
- **Regra de módulo `projects/*`** (`ts_diretorio_projects`): TypeScript sem workspace nem `src/` usa as pastas de primeiro nível de `projects/` (monorepo Angular). Decisão delegada pelo grupo e tomada em 2026-10-17 (registro em `modulos.md`); em 14 repositórios avaliados só o `po-ui/po-angular` foi afetado (9 módulos, o maior com 73% dos arquivos). Veja `modulos.md`.
- **`medir.sh` não falha em repositório sem módulos:** `extract-snapshot-edges` o pula com o motivo no log.
- **Listagem em paralelo** (`jobs` maior que 1): uma thread por conta; mesma lista, em menos tempo (246 s em série e 101 s com 12 threads numa faixa de 700 a 1.100 estrelas).

**Decisão confirmada:** só entram PRs integrados no **branch padrão** do repositório (a consulta de PRs e a contagem de T6 filtram por `base:<branch padrão>`). Na simulação os totais gravados bateram com a busca do GitHub filtrada assim, exceto um PR (`uber/h3-py` #334, caminhos de arquivo duplicados), que o QC marca como perdido.

**Sete integrantes.** `revarq.v13.toml` tem `members = ["P1", ..., "P7"]` (o hash congelado mudou por isso). O roteiro completo, por pessoa, está em [`../COLETA_OFICIAL.md`](../COLETA_OFICIAL.md).

**Como rodar em grupo (cada integrante na sua máquina e na sua pasta de dados):**

1. **Uma única lista, a oficial do repositório.** Cada integrante roda `python3 scripts/lista_r1.py install <run.data_dir>` antes de coletar (o `check` confere o `sha256`); a lista está em `Artefatos/lista_r1/` (veja o `LEIA-ME.md` de lá). O `coletar.sh` recusa rodar sem ela. Cada máquina que listasse por conta própria, em horas diferentes, teria listas diferentes (repositórios novos, estrelas que mudam), e as posições globais não bateriam.
2. `revarq.v13.toml` com o mesmo `seed`, `members`, `partition_salt` e `target_approved`; `own_partition = true` e `partition_margin = 0,25` (meta própria de `ceil(1000 / 6 x 1,25) = 209`). Margem 0 deixa um integrante com a meta menor que a fatia do prefixo.
3. `scripts/coletar.sh` e depois `scripts/medir.sh`. Cada um fica com o seu `revarq_Pn.sqlite`.
4. Na máquina que fecha: os sete `revarq_Pn.sqlite` e a lista na mesma pasta, `uv run revarq-check-prefix` e `scripts/fechar.sh`. Se o `check-prefix` disser que um integrante ficou aquém, **ele** aumenta `[selection] partition_margin` (de 0 a 1; não entra no hash) no próprio `revarq.toml` e roda `scripts/coletar.sh` de novo. **Não** use `--only` para completar: ele grava a decisão mas não o roster, e o `fechar.sh` recusa o aprovado do prefixo que fica sem roster.
5. Recalcular as métricas depois não pede token, rede nem clones: `revarq-compute-study-metrics` e `revarq-analyze` leem só os `revarq_*.sqlite` consolidados e dão o mesmo resultado (testado: 21 tabelas e arquivos idênticos).

## O que ainda falta

- **Plano 12:** o classificador de qualidade da revisão com a rotulagem de comentários. O SAR mede atividade de revisão; não há nada que meça a qualidade dela (protocolo 6.5). A nova seleção de repositórios e a divisão entre os integrantes estão descritas acima.
- **Remoção do legado.** O ΔI por PR, o ASI por release e as etapas e tabelas que os sustentam (`revarq-extract-edges`, `revarq-aggregate-coupling`, `revarq-compute-delta`, `arestas`, `acoplamento`, `delta_pr`, `metricas_pr`, `metricas_release`) continuam no pipeline, nas regras de validação e nas análises `piloto_*`. A remoção fica para um plano de limpeza, depois da validação com dados reais.
- **Validação com dados reais** de toda a cadeia (GitHub, clones, extratores, análise), com a calibração dos cortes marcados **[calibrar]** (`[study]` e `[analysis]`).
- **Decisões de texto e de escopo** listadas acima: ρ contra coeficiente padronizado, a população principal com bots, a aproximação de 60 dias e o custo do bootstrap em escala real.
