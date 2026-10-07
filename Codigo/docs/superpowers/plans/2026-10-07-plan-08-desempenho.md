# Plano 8: Desempenho e escala — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development.

**Goal:** reduzir o tempo de execução do pipeline sem mudar nenhum resultado, e deixar a infraestrutura pronta para volumes maiores. A execução real do piloto (46 repositórios) levou **34,9 h de relógio**, das quais **19,0 h** foram de comandos: etapa 1 com 8,6 h (45%), `extract-edges` com 7,0 h (37%, sendo 5,4 h só num integrante), `check-repo` com 1,6 h (8%), e as demais etapas somam menos de 1,5 h. Os seis integrantes rodaram um depois do outro, em série, e dentro de cada etapa as unidades também rodam em série.

**Regra de ouro:** com a mesma entrada, a saída tem que ser **idêntica** byte a byte, qualquer que seja o número de threads ou de processos. Toda tarefa de paralelismo tem um teste de equivalência `jobs=1` × `jobs=4`.

**Architecture:** a concorrência entra em um único lugar, o `UnitOfWorkRunner`, que passa a aceitar `max_workers` e uma função de grupo. Unidades do **mesmo grupo** (o repositório) rodam em série, na ordem de entrada. Grupos diferentes rodam em paralelo. Isso respeita a regra de uma única escrita por pasta de clone (`GitCliCheckout`). As portas compartilhadas entre threads (progresso, log, escritores de CSV, pool de tokens) ganham decoradores e travas. Os casos de uso quase não mudam, porque `options.jobs` já chega neles.

**Tech Stack:** Python 3.12, `threading` e `concurrent.futures` da biblioteca padrão. Nenhuma dependência nova.

**Base:** `master`.

## Convenções

As dos planos anteriores: uma branch `pipeline/NNN-slug` por tarefa, um commit, título exato, **sem `Co-Authored-By`**, TDD real, API pública exata. Cada commit passa sozinho em `ruff check`, `ruff format --check`, `mypy` e `pytest`, conferido com `git checkout --detach` (nunca com `git rebase --exec`). Os testes de concorrência **provam a concorrência com `threading.Barrier(timeout=...)`** e nunca com `sleep` e relógio. Sem rede.

## Decisões deste plano (opção recomendada)

- **Paralelismo por grupo, não por unidade:** o grupo é o repositório. Unidades de um mesmo repositório nunca rodam ao mesmo tempo.
- **`jobs` padrão = 1** (comportamento atual). Configurável em `[run] jobs` e por `--jobs N` (1 a 32).
- **Ordem determinística:** o `RunSummary` sai na ordem de entrada, não na ordem de término. Os arquivos de saída já são ordenados pela chave.
- **Erro inesperado** (um bug, ou falha ao gravar o checkpoint) aborta a etapa: nenhuma unidade nova começa, as que estão rodando terminam, e o primeiro erro (na ordem de entrada) é relançado. Falha de unidade (`TransientError`/`PermanentError`) continua isolada.
- **Os travas ficam nos decoradores**, não nos casos de uso, exceto onde um caso de uso faz leitura-modificação-escrita própria (a lista de repositórios na etapa 3).
- **Medir antes de otimizar:** contadores de requisições, acertos de cache, tentativas e esperas por rate limit aparecem no resumo de cada etapa.

---

## Trilha A — Infraestrutura (revisão completa)

### Task 284: métricas do cliente HTTP
Branch `pipeline/284-http-metrics` · Título `feat(github): count requests, cache hits and waits`
Resumo: dá para saber onde o tempo e o orçamento da API vão.
- `adapters/github/http/http_metrics.py`:
  - `HttpMetrics()`, thread-safe (uma trava). Contadores: `requests`, `network_requests`, `retry_waits`, `retry_wait_seconds`, `rate_limit_waits`, `rate_limit_wait_seconds`. Métodos `count_request()`, `count_network_request()`, `add_retry_wait(seconds)`, `add_rate_limit_wait(seconds)`, `snapshot() -> HttpMetricsSnapshot`.
  - `HttpMetricsSnapshot` (frozen): os mesmos campos mais a propriedade `cache_hits = requests - network_requests` e `render() -> str`, por exemplo `http: 1234 requests (900 cache hits, 334 network), 3 retries (12.0s), 2 rate-limit waits (3600.0s)`.
  - Valores negativos dão `ContractViolation`.
- `adapters/github/http/metered_client.py`: `MeteredClient(inner: HttpClient, on_request: Callable[[], None])`. Chama `on_request()` e delega.
- `adapters/system/metered_sleeper.py`: `MeteredSleeper(inner: Sleeper, on_sleep: Callable[[float], None])`. Delega e chama `on_sleep(seconds)` com o tempo pedido.
- Testes: contadores com 8 threads × 1.000 incrementos dão o total exato; `cache_hits`; `render`; cliente e sleeper medidos delegam e contam; valor negativo é rejeitado.

### Task 285: pool de tokens seguro para threads
Branch `pipeline/285-thread-safe-token-pool` · Título `feat(github): make the token pool thread-safe`
Resumo: várias threads dividem os mesmos tokens e orçamentos.
- `TokenPool`: uma trava protege `usable`, `record` e `earliest_reset`. API pública e comportamento iguais aos atuais. `RateLimitedClient` continua dormindo **fora** da trava, para uma espera não travar as outras threads.
- Auditar o `RateLimitedClient`, o `RetryingClient`, o `CachingClient` e o `RawResponseArchive`: qualquer estado mutável compartilhado ou tem trava, ou está documentado como seguro. Em especial, a escrita no arquivo bruto de duas threads para a mesma chave tem que ser segura (escrita atômica, e vence qualquer das duas).
- Testes: 8 threads chamando `usable`/`record` em paralelo nunca perdem uma atualização nem devolvem um token abaixo do piso; duas threads gravando a mesma chave no arquivo bruto terminam com um arquivo válido; os testes existentes seguem passando.

### Task 286: decoradores sincronizados
Branch `pipeline/286-synchronized-wrappers` · Título `feat(application): add synchronized wrappers for shared ports`
Resumo: escritores, progresso e log seguros para várias threads.
- `adapters/synchronized.py`:
  - `SynchronizedRecordWriter[R](inner)`: uma trava em `replace_matching`, `replace_matching_many` (se o `inner` tiver) e `overwrite`.
  - `SynchronizedProgressStore(inner)`: uma trava em `status_of` e `mark`.
  - `SynchronizedRunLogger(inner)`: uma trava em `info`, `failure` e `timing` (se o `inner` tiver).
  - `SynchronizedRecordReader[R](inner)`: trava em `read_all`.
  - Cada decorador expõe só os métodos da porta. Métodos opcionais (`replace_matching_many`, `timing`) existem no decorador **só se existirem no `inner`**, para os `getattr(..., None)` dos casos de uso continuarem funcionando.
- Testes: 8 threads gravando unidades diferentes no mesmo escritor terminam com todos os registros e sem erro; marcar 8 × 100 unidades dá 800 marcas; o log fica com todas as linhas inteiras (sem linhas misturadas); métodos opcionais ausentes continuam ausentes.

### Task 287: executor de unidades paralelo
Branch `pipeline/287-parallel-unit-runner` · Título `feat(application): run unit groups in parallel`
Resumo: o `UnitOfWorkRunner` aceita `max_workers`.
- `UnitOfWorkRunner(stage, progress, skip_policy, logger, *, max_workers: int = 1)`. `max_workers < 1` dá `ContractViolation`.
- `run(units, work, *, group_of: Callable[[str], str] | None = None) -> RunSummary`:
  - Mantém o comportamento atual quando `max_workers == 1`.
  - Remove unidades repetidas, mantendo a primeira ocorrência. Decide `should_skip` na thread que chamou, antes de despachar.
  - Sem `group_of`, cada unidade é o seu próprio grupo. As unidades de um grupo rodam em série, na ordem de entrada, dentro de um mesmo worker. No máximo `max_workers` grupos ao mesmo tempo, iniciados na ordem do primeiro aparecimento.
  - Falha de unidade (`TransientError`/`PermanentError`) é isolada, como hoje. Erro inesperado, ou falha em `progress.mark`, faz a etapa abortar: não começa nenhuma unidade nova, as em andamento terminam e o primeiro erro, na ordem de entrada, é relançado.
  - `RunSummary` com `completed`, `skipped` e `failed` na ordem de entrada.
  - `progress` e `logger` recebidos têm que ser seguros para threads (a documentação diz isso). O executor não trava nada por conta própria.
- Testes (todos os existentes continuam passando):
  - `Barrier(2, timeout=5)` dentro do `work` de dois grupos: só passa se rodarem juntos;
  - unidades do mesmo grupo nunca se sobrepõem (contador de concorrência por grupo) e mantêm a ordem;
  - a ordem do resumo é a de entrada, mesmo com términos invertidos;
  - falha de uma unidade não impede as outras;
  - erro inesperado aborta, e nenhuma unidade nova começa depois dele;
  - `max_workers=0` é rejeitado;
  - com `max_workers=1`, o resultado é igual ao do caminho serial.

---

## Trilha B — Ligação nas etapas (revisão leve; a prova é o teste de equivalência)

Depende da trilha A.

### Task 288: opção `jobs`
Branch `pipeline/288-jobs-option` · Título `feat(config): add the jobs option`
Resumo: `--jobs N` e `[run] jobs`.
- `RunConfig.jobs: int = 1` (1 a 32, sem `bool`; erro `run.jobs` em `ConfigurationError`), lido do `revarq.toml`. A chave é **opcional** (padrão 1), para não quebrar arquivos de configuração existentes. `revarq.example.toml` ganha `jobs = 1` com comentário.
- `StageOptions.jobs: int = 1` (validado). `parse_options` ganha `--jobs N` (inteiro de 1 a 32; padrão: o valor de `[run] jobs`). `run_stage` repassa.
- Testes: padrão 1; valor do toml; `--jobs` sobrepõe o toml; 0, 33 e texto são rejeitados; configurações antigas, sem a chave, carregam.

### Task 289: o `Container` usa as portas sincronizadas e mostra as métricas
Branch `pipeline/289-container-concurrency` · Título `feat(factories): share ports safely across threads`
Resumo: liga as trilhas A e B.
- O `Container` envolve em decoradores sincronizados o progresso, o log e todos os escritores e leitores que entrega aos casos de uso. Coloca o `MeteredClient` no topo da cadeia HTTP e outro logo abaixo do cache, e os dois `MeteredSleeper` (um para o retry, outro para o rate limit). Expõe `http_metrics() -> HttpMetricsSnapshot | None` (`None` se o GitHub não foi usado).
- `run_stage` imprime `snapshot.render()` depois do resumo da etapa, quando houver.
- Auditoria: nenhuma inicialização preguiçosa (`cached_property`, `RosterLayoutDetector` etc.) pode acontecer pela primeira vez **dentro** de uma thread de trabalho; se acontecer, construir antes do despacho.
- Testes: as portas entregues são os decoradores; as métricas contam um pedido de verdade com `httpx.MockTransport` (1 pedido, depois 1 acerto de cache); `run_stage` imprime a linha; sem GitHub, nada é impresso.

### Task 290: etapas 1 e 2 em paralelo
Branch `pipeline/290-parallel-stages-1-2` · Título `feat(stages): evaluate candidates and collect releases in parallel`
Resumo: `EvaluateCandidates` e `CollectReleases`.
- Usam `UnitOfWorkRunner(..., max_workers=options.jobs)`. Na etapa 1, cada candidato é o seu próprio grupo. Na etapa 2, o repositório.
- Testes: equivalência `jobs=1` × `jobs=4` (mesmos registros, mesmo resumo) com o `Scenario` e vários repositórios falsos; um candidato que falha não impede os outros.

### Task 291: etapas 3 e 4 em paralelo
Branch `pipeline/291-parallel-stages-3-4` · Título `feat(stages): check repositories and collect pull requests in parallel`
Resumo: `CheckRepository` e `CollectPullRequests`.
- Etapa 4: um grupo por repositório. Etapa 3: as verificações pendentes de cada passada rodam em paralelo, mas a **atualização da lista de repositórios** (ler, aplicar o resultado, promover reserva e regravar) fica dentro de uma trava própria do caso de uso, para não perder atualização. O trabalho caro (checkout e extrator) fica fora da trava. A promoção continua em passadas, como hoje.
- Testes: equivalência `jobs=1` × `jobs=4`; dois repositórios que reprovam ao mesmo tempo promovem **duas** reservas distintas (sem perder atualização); a ordem de promoção segue a do sorteio.

### Task 292: etapas 5 a 7 em paralelo
Branch `pipeline/292-parallel-stages-5-7` · Título `feat(stages): extract edges, aggregate coupling and compute deltas in parallel`
Resumo: o grosso do tempo do piloto.
- Os caminhos em lote de `ExtractEdges`, `AggregateCoupling` e `ComputeDelta` processam **um grupo por repositório** em paralelo, e cada grupo grava uma vez ao terminar (como hoje). A saída e o resumo ficam idênticos aos do caminho serial. Uma falha de unidade num repositório não afeta os outros.
- Testes: equivalência `jobs=1` × `jobs=4` nas três etapas; três repositórios com extração lenta falsa (uma `Barrier`) rodam juntos com `jobs=3`; no mesmo repositório, nunca há dois checkouts ao mesmo tempo.

### Task 293: equivalência de ponta a ponta
Branch `pipeline/293-parallel-equivalence-e2e` · Título `test(e2e): prove parallel runs match serial runs`
Resumo: a garantia da regra de ouro.
- Estende o teste de ponta a ponta com o `Scenario`: roda as etapas 2 a 11 com `jobs=1` e, num `tmp_path` separado, com `jobs=4`, com relógio e semente iguais, e compara **byte a byte** todos os arquivos de `dados/`, `metricas/` e `analise/` (com `logs/` fora da comparação, por causa dos tempos). Cobre também retomada e `--force` com `jobs=4`.

---

## Trilha C — Execução dos seis integrantes

### Task 294: integrantes em paralelo no script de execução
Branch `pipeline/294-parallel-members-script` · Título `feat(scripts): run the members in parallel`
Resumo: no piloto, os seis integrantes rodaram um após o outro.
- `Codigo/scripts/run_pipeline.sh` e `run_pipeline.fish`: a variável `REVARQ_MEMBER_JOBS` (padrão `1`, que mantém o comportamento atual) define quantas cadeias de integrante rodam ao mesmo tempo. Cada cadeia tem o seu próprio arquivo de log (`orquestrador-Pn.log`), o log geral continua existindo, e o script termina com código diferente de zero se qualquer cadeia falhar, depois de todas terminarem. A variável `REVARQ_JOBS`, se definida, vira `--jobs` para cada comando.
- Teste: `tests/unit/test_scripts.py` roda o `.sh` com executáveis falsos (`revarq-*` em um `PATH` temporário que só gravam o seu nome e dormem) e confere: ordem das etapas dentro de cada integrante, que com `REVARQ_MEMBER_JOBS=3` há sobreposição, e que um comando que falha dá código de saída diferente de zero. Pula o teste se `bash` não existir. O `.fish` é conferido só por sintaxe (`fish -n`), se o `fish` existir.

### Task 295: documentação
Branch `pipeline/295-performance-docs` · Título `docs: document jobs, metrics and parallel members`
Resumo: como usar e como medir.
- `Codigo/README.md` e `docs/etapas.md`/`docs/resiliencia.md`: `--jobs`, `[run] jobs`, `REVARQ_MEMBER_JOBS`, a linha de métricas HTTP e como lê-la, e um aviso: com **um** token, mais threads não aumentam o orçamento da API (5.000 por hora); o ganho está nas etapas de extração e de verificação, que gastam CPU e disco, e não nas de busca. Uma tabela com os tempos medidos no piloto (etapa × horas), citando a fonte (`dados/logs/orquestrador.log`).

---

## Fase 2 (depois de medir, não está neste plano)

Candidatas, em ordem de ganho esperado, para serem decididas com os números das métricas:
1. **Consulta leve de evidências na etapa 1:** o `GitHubEvidence` hoje busca o PR inteiro (arquivos, commits, threads) só para contar revisores e bots. Uma consulta enxuta (autor e revisores) deve cortar o custo por candidato em uma ordem de grandeza.
2. **Extrator TypeScript:** instalar o dependency-cruiser e o TypeScript uma vez, em uma pasta de cache, e chamar o executável direto, em vez de `npx -p … -p …` a cada commit.
3. **grimp:** ligar o `cache_dir` por repositório.
4. **Progresso O(1):** o `mark` regrava o arquivo inteiro a cada unidade (custo quadrático). Trocar por um diário de acréscimos, com compactação ao fim da etapa.
5. **Metadados em lote:** uma consulta GraphQL com aliases para vários repositórios.
6. **Armazenamento particionado ou SQLite** e **extração local ao diff, sem checkout**: necessários para um censo de PRs com texto de comentário. Dependem do protocolo da nova coleta.
