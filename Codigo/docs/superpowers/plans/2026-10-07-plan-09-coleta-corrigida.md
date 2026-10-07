# Plano 9: corrigir a coleta do pipeline conforme o protocolo (fatia 1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** corrigir, **no próprio pipeline**, o que a primeira coleta fazia de forma incorreta e impediu conclusões em RQ3 e RQ4: tirar a amostragem e o filtro de elegibilidade, guardar o texto de todos os comentários, não contar o autor como revisor, tirar o Java, e dar ao armazenamento escala para o censo.

**Por que:** o protocolo da nova coleta (lições L1 a L30) mostrou que a medição do piloto não distinguia "sem efeito" de "efeito não medido". Aqui entram as correções de **dados e de coleta**. As janelas fixas, o acoplamento em camadas, o módulo congelado, a extração local ao diff, a seleção nova e a análise estatística nova entram nos planos seguintes (Plano 10 em diante), porque dependem desta base e de decisões do grupo marcadas **[calibrar]**.

**Architecture:** as mudanças são **no código existente**; não há pipeline paralelo. Cada tarefa deixa o pipeline inteiro funcionando e com os testes verdes. Os arquivos de dados e os planos antigos não são editados. Os dados do piloto passam a ser **exploratórios** e não são lidos pelo formato novo (a primeira execução usa um `data_dir` novo; um arquivo antigo com `java` ou sem as colunas novas é recusado com mensagem clara). O armazenamento ganha um adaptador SQLite atrás das **mesmas portas** `RecordReader`/`RecordWriter` (o ponto de extensão `storage.adapter` já documentado), o checkpoint passa a custar O(1), e a coleta de PRs deixa de reescrever arquivos inteiros.

**Tech Stack:** Python 3.12, `sqlite3` da biblioteca padrão, o que o projeto já usa. Nenhuma dependência nova.

**Base:** `master` (já contém o Plano 8: `--jobs`, `UnitOfWorkRunner(max_workers, group_of)`, wrappers sincronizados, métricas HTTP, retry e limite de rede do git).

## Decisões deste plano (já tomadas; não perguntar)

1. **Código existente, sem v2 paralelo.** Pacotes, comandos (`revarq-*`), seções do `revarq.toml` e esquemas de CSV existentes são alterados no lugar.
2. **Java sai** (L15, D1). Linguagens suportadas: Python e TypeScript. Quem lê um arquivo com `java` recebe `ContractViolation`/`ConfigurationError` citando o protocolo.
3. **Censo, sem filtro** (L1, L6, D2). A coleta de PRs traz **todos** os PRs integrados no branch padrão, de qualquer autor, com ou sem revisão. Bots e agentes de IA são marcados, não descartados. A "população analítica" é definida depois, no cálculo, nunca na coleta. O critério C9 da seleção (que usa a elegibilidade) continua como está **neste plano**; a seleção é refeita num plano próprio.
4. **Texto dos comentários** (L7, D5): corpo de review, comentário inline e comentário de conversa, sem truncar, mais o id de cada um, o tipo de conta e `is_pr_author`.
5. **DR sem o autor do PR** (L5): comentários do próprio autor não entram no DR, em nenhum lugar do cálculo.
6. **Armazenamento escalável** (L16): adaptador SQLite atrás das portas atuais, `storage.adapter = "sqlite"`, e checkpoint de progresso O(1) também no adaptador CSV. O padrão do `revarq.example.toml` passa a `sqlite` para a coleta nova; `csv` continua disponível. Os CSVs que o grupo entrega saem de um comando de exportação determinístico.
7. **Janelas continuam por release neste plano.** A troca para janelas fixas de 30 dias é o Plano 10; as tabelas novas já guardam `merged_at` por PR, então a troca não exige recoletar.
8. **Checkpoint por PR** (L16): cada PR é gravado numa transação com todos os filhos; a retomada não busca de novo os PRs já gravados.
9. **Saída determinística:** `jobs=1` e `jobs>1` geram os mesmos dados (o teste de equivalência do Plano 8 é estendido, não removido).
10. **Segredos:** token só em `GITHUB_TOKENS`. Nada de token em log, banco, CSV ou teste.
11. **Convenções do projeto:** código em inglês; docstrings, documentação e cabeçalhos de CSV em português; funções pequenas, visibilidade explícita; teste de arquitetura (`domain`, `ports`, `application` não importam adapters nem numpy/pandas etc.); um commit por tarefa, título exato, **sem `Co-Authored-By`**.

## Convenções

Uma branch `pipeline/NNN-slug` por tarefa, um commit, título exato. TDD. Cada commit passa `ruff check`, `ruff format --check`, `mypy` e `pytest` sozinho (verificado com `git checkout --detach`). Testes de concorrência provam a concorrência com `Barrier`/`Event`, nunca com tempo. Testes não tocam rede nem o token. Português correto, direto. Toda mudança de comportamento que altere números do piloto é anotada na documentação (seção de "o que mudou em relação ao piloto").

## Tarefas

### Task 300: DR sem os comentários do autor
Branch `pipeline/300-dr-without-author` · Título `fix(review-activity): exclude the author's own comments from DR`
Resumo: L5 do protocolo (34,9% dos comentários contados eram do autor).
- Em `domain/review_activity/` (`comments.py` e quem o usa): o DR conta só comentários de humanos que **não** são o autor do PR (inline e de conversa; o texto de review fica fora do DR como hoje). Conferir que AR, NR e o início do TI já excluem o autor e que isso continua. Os denominadores (`arquivos de produção alterados` para o DR e para o AR) passam a usar **só arquivos de produção** (protocolo 6.4); se hoje usam todos os arquivos, corrija e documente.
- Atualize a documentação das métricas (`docs/etapas.md`, seção de métricas) e a docstring.
- Testes: tabela com PR que só tem comentários do autor (DR = 0), mistura, autor com maiúsculas diferentes no login, bots, conta apagada; os testes antigos que assumiam o comportamento errado são corrigidos e o motivo fica no commit.

### Task 301: tirar o Java
Branch `pipeline/301-drop-java` · Título `refactor: remove Java support`
Resumo: L15/D1, o extrator mais lento e instável sai do pipeline.
- Remover `Language.JAVA` e tudo que só existe para ele: `DependsExtractor` e o JAR/heap do `[extractors]` (`depends_jar`, `depends_heap`, `java_executable`), o layout Maven/Gradle (`maven_gradle_layout.py`), `java_production_files.py`, os `manifest_files` de Java, a cota de Java no sorteio (`selection/draw.py`), a menção em `ExtractorFactory`/`ModuleLayoutFactory`, a documentação (`docs/extratores.md`, `README.md`, `Dockerfile` e `docs/docker.md` deixam de instalar Java), `revarq.example.toml` e as ferramentas dos scripts.
- A cota por linguagem (`starters_per_language`, `reserves_per_language`) continua valendo para as duas linguagens restantes. Não mude os números aqui.
- Um arquivo de dados com `java` é recusado com mensagem clara (`ContractViolation` citando o protocolo, D1). Chave `depends_*` no `revarq.toml` é recusada com `ConfigurationError` explicando que o Java saiu (não ignorar em silêncio).
- Testes: todos os testes de Java removidos ou convertidos; o e2e e as fixtures só com Python e TypeScript; teste de que `java` é recusado; teste do `Dockerfile` atualizado.

### Task 302: marcar bots em vez de descartar, e coletar sem elegibilidade
Branch `pipeline/302-collect-without-eligibility` · Título `feat(stages): collect every merged pull request and flag the bots`
Resumo: L6/D2, a população deixa de ser definida na coleta.
- Em `application/stages/collect_pull_requests.py` e `pull_request_sampling.py`: remover o uso de `eligibility_chain` como filtro de coleta e a **amostragem com cota por janela** (`prs_per_repo`, `window_quota_sampler`): a etapa passa a registrar **todos** os PRs integrados no branch padrão dentro das janelas, de qualquer autor. Remova `prs_per_repo` de `[selection]` (chave presente no `revarq.toml` é recusada com `ConfigurationError` explicando o motivo). O C9 da seleção **não** muda.
- Novas colunas em `pr_dados_Pn.csv`: `autor_login`, `autor_e_bot` (0/1), `autor_e_agente_ia` (0/1), `teve_revisao_humana` (0/1: houve review ou comentário inline de humano que não é o autor), `n_arquivos_producao`. O agente de IA é detectado por uma lista configurável de logins (`[bots] ai_agent_logins`, somada a uma lista padrão curta e justificável, sem inventar logins). Reaproveite `BotDetector` por composição.
- A amostra de ΔI de 3 PRs por repositório (`delta_sample_size`) **continua sendo escolhida** entre os PRs que satisfazem a regra antiga de elegibilidade (essa regra vira o filtro **da amostra de ΔI**, não da coleta), para o cálculo do piloto continuar funcionando até o Plano 10. Documente isso.
- A regra de validação `minimum_pull_requests = 20` e `delta_sample_consistency` são adaptadas: o mínimo passa a ser sobre o total coletado, não sobre uma amostra.
- Testes: PR de bot e PR sem revisão agora aparecem, contagens por janela, a amostra de ΔI continua com 3 e elegíveis, chave removida é recusada, validação adaptada, o e2e do Plano 8 continua verde com `jobs=1` e `jobs=4` idênticos.

### Task 303: modelos de domínio ricos do PR e regras puras
Branch `pipeline/303-rich-pr-models` · Título `feat(domain): keep comment text, ids and merge details on pull requests`
Resumo: o domínio passa a guardar o que o protocolo manda coletar (7.2 a 7.7), mais as regras puras.
- Ampliar (sem quebrar os campos atuais) `Review` (`id`, `state`, `commit_sha`, `author_association`), `ReviewComment` (`id`, `body`, `line`, `thread_id`, `review_id`, `in_reply_to`, `outdated`, `resolved`, `resolved_by`, `author_association`), `ConversationComment` (`id`, `body`, `author_association`), `PullRequestCommit` (`author_login`), `ChangedFile` (`status`, `previous_path`) e `PullRequest` (`id`, `merged_by`, `parent_shas` completo, `merge_commit_subject`, `additions`, `deletions`, `changed_files`, `commit_count`, `is_draft`, `ready_for_review_at`, `truncated`). Campos novos opcionais com padrão, para os testes e o código atuais continuarem válidos; `Account` ganha `kind` (`user|bot|organization|unknown`) preservando `is_bot_type`.
- Regras puras novas em `domain/rules/`: `infer_merge_method(parent_count, pr_commit_count, merge_subject, pr_number)` → `merge|squash|rebase|unknown` (2 pais = `merge`; 1 pai com `(#N)` no assunto = `squash`; a regra completa e o caso ambíguo, que devolve `unknown` e nunca chuta, na docstring, com tabela de testes); `is_stacked(base_ref, default_branch)`; `is_large(changed_files)` (≥ 100); e `classify_file(path, language)` → `is_production` e `exclusion_reason` (`vendorizado, gerado, ci, teste, documentacao, exemplo, script, nao_codigo`, nesta ordem de precedência, por **segmentos do caminho** e não por substring; Python: `.py`, `.pyi`; TypeScript: `.ts .tsx .mts .cts .js .jsx .mjs .cjs`; lockfiles e `*.d.ts` são `gerado`). Se `domain/rules/production_files.py` e os `*_production_files.py` já cobrem parte disso, reaproveite e alinhe, sem duplicar e sem mudar o comportamento atual dos extratores.
- Testes: ida e volta dos modelos, invariantes, tabela do método de merge, ≥ 60 caminhos reais na classificação (Python, TS, monorepo, `contests/` não é `tests/`), precedência.

### Task 304: consulta GraphQL e mapeamento com o texto
Branch `pipeline/304-rich-pr-query` · Título `feat(github): fetch comment text, ids and merge details`
Resumo: a consulta e o mapeador passam a trazer tudo o que o domínio da 303 guarda.
- Em `adapters/github/graphql/pull_request_query.py`, `connection_completion.py` e `adapters/github/mapping/pull_request_mapping.py`: pedir, por PR, `additions deletions changedFiles isDraft`, `author { __typename login }` com `authorAssociation`, `mergedBy { login }`, `mergeCommit { oid messageHeadline parents { totalCount nodes { oid } } }`, `commits { totalCount nodes { commit { oid committedDate author { user { login } } } } }`, `files { nodes { path additions deletions changeType } }`, `reviews { nodes { id author authorAssociation state body submittedAt commit { oid } } }`, `reviewThreads { nodes { id isResolved isOutdated resolvedBy { login } comments { nodes { id author authorAssociation body path line createdAt replyTo { id } pullRequestReview { id } } } } }`, `comments { nodes { id author authorAssociation body createdAt } }` e o instante de "pronto para revisão" (evento `READY_FOR_REVIEW_EVENT`; se o PR nunca foi rascunho, `createdAt`). Respeite o limite de custo (nós por consulta) do GraphQL do GitHub: ajuste os tamanhos de página e documente os números.
- Toda conexão aninhada com `hasNextPage` é completada pelo mecanismo existente; se não puder ser completada, o PR sai com `truncated=True` (G7: nenhum PR truncado fica sem marcação). Conta apagada (`author: null`) vira `ghost` do tipo `unknown`, sem quebrar. O mapeamento do PR passa a preencher os campos novos do domínio.
- **A cache bruta (`brutos/`) muda de chave** porque a consulta mudou: documente que o primeiro run refaz as requisições.
- Testes: JSON gravado à mão cobrindo PR completo, `ghost`, bot, rascunho, thread resolvida e desatualizada, conexão truncada que se completa e outra que não, review sem corpo, assunto com `(#N)`, PR de pilha. Sem rede.

### Task 305: checkpoint de progresso O(1)
Branch `pipeline/305-progress-journal` · Título `perf(storage): make the progress checkpoint constant time`
Resumo: L16, `mark` e `status_of` deixam de reescrever e reler o arquivo inteiro.
- `adapters/progress/record_progress_store.py` e o necessário em `adapters/storage/csv/`: o armazenamento do progresso passa a **acrescentar** uma linha por `mark` (com `fsync`), mantém um índice em memória carregado uma vez (a última linha de cada `(etapa, unidade)` vale) e responde `status_of` do índice. Na abertura, se houver linhas repetidas, o arquivo é compactado de forma atômica. O formato do arquivo `progresso_Pn.csv` continua o mesmo (cabeçalho e colunas), então os leitores e a documentação não mudam; um arquivo antigo é lido normalmente.
- Segura entre threads (o wrapper `SynchronizedProgressStore` do Plano 8 continua valendo; não duplique trava). Queda no meio da escrita não corrompe: teste que trunca o arquivo no meio de uma linha e confirma que a retomada ignora só a linha incompleta.
- Testes: 10.000 marks em tempo e leituras limitados por contagem de operações de E/S (use um espião de arquivo, nunca tempo), última linha vence, compactação, arquivo antigo, truncamento, concorrência com `Barrier`.

### Task 306: adaptador SQLite atrás das portas de armazenamento
Branch `pipeline/306-sqlite-adapter` · Título `feat(storage): add the SQLite storage adapter`
Resumo: `storage.adapter = "sqlite"`.
- Novo `adapters/storage/sqlite/` com `SqliteRecordReader` e `SqliteRecordWriter` que implementam **as mesmas portas** `RecordReader`/`RecordWriter` (inclusive `replace_matching` e o `replace_matching_many` opcional), registrados na `StorageFactory` (leia `docs/arquitetura.md`, seção "como adicionar um adapter de banco de dados"). Uma tabela por esquema, colunas e tipos derivados do esquema de CSV (`schemas/*`); a chave natural do esquema (se existir) vira índice único. Um arquivo `.sqlite` por integrante dentro do `data_dir`. `PRAGMA journal_mode=WAL`, `foreign_keys=ON`, esquema versionado (versão divergente é recusada com erro claro), timestamps em ISO UTC, booleanos 0/1, listas como JSON, **texto de qualquer tamanho** (1 MB) e unicode intactos.
- `replace_matching(predicate, records)`: correto para qualquer predicado (lê as linhas, aplica o predicado, apaga e insere na mesma transação). Adicione às portas um método opcional **`upsert(records)`** (substitui por chave natural em O(1)) e use-o nos estágios cujo predicado é só igualdade de chave (gravação de PR, de comentário, de arestas), sem remover o caminho antigo. Quando o esquema não declara chave, `upsert` não existe e o estágio usa `replace_matching`.
- Tudo que lê o armazenamento por caminho de arquivo CSV (`CsvContractLoader`, consolidação, carga da análise) precisa funcionar com os dois adaptadores: se algum só funciona com CSV hoje, adapte-o à porta ou registre a limitação exata no relatório. A exportação para CSV (tarefa 309) cobre a entrega ao grupo.
- Uma conexão com trava (ou uma por operação com `timeout`; justifique na docstring); um único wrapper sincronizado por objeto, como no Plano 8.
- Testes: contrato compartilhado com o adaptador CSV (a mesma bateria de testes de portas roda nos dois), atomicidade (erro no meio não deixa linha pela metade), 8 threads, reabrir o arquivo, esquema divergente, texto grande, e o e2e do Plano 8 roda com `adapter = "sqlite"` e com `csv` produzindo as mesmas linhas.

### Task 307: censo de PRs com texto e tabelas de detalhe
Branch `pipeline/307-census-tables` · Título `feat(stages): store reviews, comments, files and commits per pull request`
Resumo: as tabelas do protocolo 7.3 a 7.7 e as colunas novas de 7.2.
- Esquemas, registros, `RecordSchema` e mapeamento novos em `domain/models/`, `schemas/` e `adapters/storage/`: `pr_arquivos_Pn` (7.3), `reviews_Pn` (7.4), `comentarios_inline_Pn` (7.5), `comentarios_conversa_Pn` (7.6), `commits_pr_Pn` (7.7), todos com chave natural e cabeçalhos em português. `pr_dados_Pn` ganha as colunas do 7.2 que faltam: `titulo`, `rotulos`, `autor_associacao`, `pronto_para_revisao_em`, `primeira_revisao_em`, `mesclado_por`, `pais_do_merge`, `metodo_de_merge`, `base_ref`, `adicoes`, `delecoes`, `arquivos_alterados_total`, `n_commits`, `truncado`, `em_pilha`, `pr_grande`, `numero_no_assunto_do_merge`. As colunas do módulo (`cria_ou_remove_modulo`) ficam vazias até o Plano 10.
- `collect_pull_requests` passa a gravar cada PR **numa transação** (PR + arquivos + reviews + comentários + commits) com `upsert`/`replace_matching_many`; a retomada não busca de novo os PRs já gravados (consulta ao armazenamento, não ao progresso). `first_review_at` = o menor instante de review ou comentário inline de quem não é o autor. As métricas atuais (`dr`, `ti`, `ar`, `sar`) continuam sendo calculadas a partir do mesmo agregado e agora têm o texto disponível sem refazer a coleta.
- A consolidação (`consolidate.py`) e a validação (`domain/validation/*`, `CsvContractLoader`) passam a conhecer as tabelas novas (consolidar as 5 novas; validar chaves únicas, `pr_id` presente em `pr_dados` e contagens batendo: `n_comentarios` do PR = linhas de comentário gravadas; sem PR `truncado` sem marcação).
- Testes: ida e volta de cada tabela com texto difícil (vírgula, aspas, quebra de linha, emoji, 1 MB), retomada sem rebuscar, consolidação, validação, `jobs=1` × `jobs=4` idênticos, com `csv` e com `sqlite`.

### Task 308: controles de qualidade e metadados da coleta
Branch `pipeline/308-collection-qc` · Título `feat(stages): record collection quality checks and run metadata`
Resumo: protocolo 7.11 e 7.12.
- Novo arquivo `logs/qc_coleta_Pn.csv` (por repositório): `prs_no_armazenamento`, `soma_das_buscas` (a soma dos `issueCount` dos subintervalos de busca, registrada pela coleta), `buscas_no_teto_de_1000` (deve ser 0), `prs_truncados`, `prs_anomalos`, `ok` (verdadeiro só se armazenamento = soma das buscas, sem teto e sem truncado). A etapa de validação falha (exit 1) se `ok` for falso, com a lista de repositórios.
- `logs/metadados_Pn.json`: data da coleta, hash do commit do código (ou `desconhecida` fora de um repositório git), versões das ferramentas (Python, Node, grimp, dependency-cruiser, TypeScript), semente, contagem de requisições e de esperas por rate limit (as métricas HTTP do Plano 8), lista de unidades que falharam. Sem valores de token.
- Validação do corpo da resposta: resposta 200 do GitHub cujo corpo não é JSON ou traz a mensagem de limite secundário vira erro transitório com retry (já existe parcialmente em `raw_response_archive.py`; complete e cubra com teste).
- Testes: QC verdadeiro e falso, teto detectado, truncado detectado, metadados sem token, corpo não-JSON com retry.

### Task 309: exportação dos CSVs do protocolo
Branch `pipeline/309-export-csv` · Título `feat(cli): export the collected data as CSV files`
Resumo: o grupo recebe CSV mesmo com o armazenamento em SQLite.
- Novo comando `revarq-export-csv` (script em `pyproject.toml`, `cli/export_csv.py`, caso de uso em `application/stages/`): lê pelo armazenamento configurado e escreve todos os esquemas coletados em `data_dir/exportacao/`. UTF-8, `\n`, corpos preservados com aspas, ordenação estável por chave, escrita atômica (reaproveite o escritor atômico existente). Com `adapter = "csv"` o comando copia/valida e informa que já são CSV. `--only <esquema>` e códigos de saída 0/1/2 como os outros comandos.
- Testes: ida e volta (lê o CSV exportado e compara com as linhas do armazenamento), campos difíceis, ordenação, duas exportações idênticas, banco vazio gera só cabeçalhos.

### Task 310: teste ponta a ponta da coleta corrigida
Branch `pipeline/310-collection-e2e` · Título `test(e2e): prove the corrected collection is complete, resumable and parallel-safe`
Resumo: o mundo falso completo, com os casos que o piloto errava.
- Estenda `tests/e2e/world.py` (sem quebrar o e2e atual) com: PR de bot, PR de agente de IA, PR sem revisão, PR de pilha, PR grande, autor `ghost`, conexão truncada que se completa, comentário do próprio autor, 3 repositórios, Python e TypeScript. Rodar o pipeline até a validação com `jobs=1` e `jobs=4` e com `csv` e `sqlite` (4 execuções) e comparar byte a byte os CSVs exportados.
- Verificações de conteúdo: nenhum PR filtrado (a contagem coletada = a do falso GitHub), o DR não conta o autor, corpos preservados, `qc_coleta` ok, retomada depois de falha injetada no meio da coleta sem rebuscar os PRs já gravados, `--force`, `--only`.
- Sem rede, sem token.

### Task 311: documentação
Branch `pipeline/311-collection-docs` · Título `docs: document the corrected collection`
Resumo: o que mudou, como rodar e como ler.
- Atualizar `README.md`, `docs/etapas.md` (etapa 4 e métricas), `docs/arquitetura.md` (adaptador SQLite), `docs/resiliencia.md` (checkpoint por PR, QC, retomada), `docs/extratores.md` (sem Java), `docs/docker.md`/`Dockerfile` (sem Java) e criar `docs/mudancas_da_coleta.md`: tabela "o que mudou em relação ao piloto" (amostragem, elegibilidade, texto, DR, Java, armazenamento, esquemas e colunas novas), como começar um `data_dir` novo, o aviso de que os dados do piloto são exploratórios e não são lidos, o consumo de rate limit, e o que fica para o Plano 10 (janelas fixas de 30 dias, módulo congelado, arestas e respostas em camadas, extração local ao diff, seleção nova, SAR por ranks e residual, análise estatística).
- O teste de documentação existente deve continuar verde e conhecer o comando novo.
