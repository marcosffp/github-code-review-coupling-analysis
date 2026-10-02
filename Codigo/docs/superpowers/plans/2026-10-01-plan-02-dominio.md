# Plano 2: Domínio — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** implementar todas as regras de negócio puras do pipeline: modelos de entrada (dados do GitHub), regras (bots, tags estáveis, janelas, arquivos de produção, `tipo_pr`), sorteios com semente, métricas de revisão, elegibilidade de PR, critérios C1–C12, métricas de acoplamento e SAR, e as regras de validação da seção 3.9.

**Architecture:** tudo fica em `revarq.domain` (sem I/O, sem imports de outras camadas). Cada regra é uma classe ou função pequena. Onde há variação (linguagem, critério, regra de validação, regra de elegibilidade), há um Protocol e uma implementação por variante (strategy). Os dados chegam já prontos (os adapters do Plano 3 constroem os modelos de entrada).

**Tech Stack:** Python 3.12, stdlib (`random`, `statistics`, `re`, `dataclasses`), pytest, mypy strict, ruff.

**Base:** `pipeline/066-example-config` (fim do Plano 1).

---

## Convenções

Valem as mesmas convenções do Plano 1, com estes pontos:

- **Cada tarefa vira uma branch `pipeline/NNN-slug` com exatamente um commit**, com o título dado e sem `Co-Authored-By`.
- **Formato desta especificação:** cada tarefa define arquivos, a **API pública exata** (nomes, assinaturas, tipos), o comportamento e os **testes obrigatórios**. O implementador escreve o código com TDD real: teste primeiro, ver falhar, implementar, ver passar. Testes adicionais são bem-vindos; API pública extra não.
- **Modelos:** `@dataclass(frozen=True, slots=True)`. Datas com fuso são validadas com `require_aware`, números com `revarq.domain.models.invariants` e erros de dado com `ContractViolation`.
- **Coleções nos modelos:** `tuple[...]`, nunca `list`. Mapeamentos expostos são `Mapping` imutáveis (`MappingProxyType`).
- **Pacotes novos:** `domain/rules`, `domain/sampling`, `domain/review_activity`, `domain/eligibility`, `domain/criteria`, `domain/metrics` e `domain/validation`, cada um com `__init__.py` contendo `__all__: list[str] = []`. Os testes espelham em `tests/unit/domain/<pacote>/`, com `__init__.py` vazio.
- **Fábricas de teste** (`tests/fakes/builders.py`, Task 073) são reaproveitadas por todos os testes que precisam de PRs, para não repetir construção de objetos.

## Trilhas e paralelismo

| Fase | Trilha | Tarefas | Depende de |
|---|---|---|---|
| A | A1 Modelos de entrada | 067–075 | Plano 1 |
| A | A2 Regras independentes | 076–085 | Plano 1 |
| A | A3 Métricas | 086–096 | Plano 1 |
| B | B1 Regras sobre PRs | 097–112 | A1, A2 |
| B | B2 Critérios | 113–127 | A1 |
| B | B3 Validação | 128–138 | A2 (085) |

As trilhas de uma mesma fase rodam em paralelo, em worktrees separados. Depois a pilha é montada na ordem numérica com cherry-pick.

---

## Fase A — Trilha A1: modelos de entrada (`domain/models/`)

### Task 067: `Account`
Branch `pipeline/067-account` · Título `feat(domain): add Account model`
Resumo: autor de PR, review ou comentário, como vem do GitHub.

- `account.py`: `Account(login: str, is_bot_type: bool = False)`. `login` é não vazio (senão `ContractViolation`). `is_bot_type` corresponde ao `__typename == "Bot"` do GitHub.
- Testes: cria com login; login vazio é rejeitado; `is_bot_type` tem padrão `False`.

### Task 068: `Review`
Branch `pipeline/068-review` · Título `feat(domain): add Review model`
Resumo: review enviado num PR.

- `review.py`: `Review(author: Account | None, submitted_at: datetime, body: str = "")`. `author is None` representa um usuário apagado (ghost). `submitted_at` é aware.
- Propriedade `has_text -> bool`: `body.strip() != ""`.
- Testes: data sem fuso é rejeitada; `has_text` é falso para `""` e `"  "` e verdadeiro para `"ok"`; aceita autor `None`.

### Task 069: `ReviewComment`
Branch `pipeline/069-review-comment` · Título `feat(domain): add ReviewComment model`
Resumo: comentário inline de revisão, preso a um arquivo.

- `review_comment.py`: `ReviewComment(author: Account | None, path: str, created_at: datetime)`. `path` é não vazio; `created_at` é aware.
- Testes: path vazio é rejeitado; data sem fuso é rejeitada.

### Task 070: `ConversationComment`
Branch `pipeline/070-conversation-comment` · Título `feat(domain): add ConversationComment model`
Resumo: comentário na conversa do PR (não inline).

- `conversation_comment.py`: `ConversationComment(author: Account | None, created_at: datetime)`. `created_at` é aware.
- Testes: data sem fuso é rejeitada.

### Task 071: `PullRequestCommit`
Branch `pipeline/071-pull-request-commit` · Título `feat(domain): add PullRequestCommit model`
Resumo: commit pertencente a um PR.

- `pull_request_commit.py`: `PullRequestCommit(sha: Sha, committed_at: datetime)`. `committed_at` é aware.
- Testes: data sem fuso é rejeitada.

### Task 072: `ChangedFile`
Branch `pipeline/072-changed-file` · Título `feat(domain): add ChangedFile model`
Resumo: arquivo alterado no PR, com linhas adicionadas e removidas.

- `changed_file.py`: `ChangedFile(path: str, additions: int, deletions: int)`. `path` é não vazio; os números são não negativos.
- Propriedade `changed_lines -> int` = `additions + deletions`.
- Testes: `changed_lines`; addition negativa é rejeitada; path vazio é rejeitado.

### Task 073: `PullRequest` e builders de teste
Branch `pipeline/073-pull-request` · Título `feat(domain): add PullRequest aggregate`
Resumo: agregado com tudo o que o pipeline usa de um PR.

- `pull_request.py`:
  ```python
  @dataclass(frozen=True, slots=True)
  class PullRequest:
      number: int
      title: str
      author: Account | None
      created_at: datetime
      merged_at: datetime | None
      base_branch: str
      merge_commit_sha: Sha | None
      parent_sha: Sha | None
      labels: tuple[str, ...] = ()
      reviews: tuple[Review, ...] = ()
      review_comments: tuple[ReviewComment, ...] = ()
      conversation_comments: tuple[ConversationComment, ...] = ()
      commits: tuple[PullRequestCommit, ...] = ()
      files: tuple[ChangedFile, ...] = ()
  ```
- Invariantes: `number >= 1`; datas aware; `merged_at >= created_at` quando presente.
- Propriedade `is_merged -> bool` (`merged_at is not None`).
- `tests/fakes/builders.py` (público para os testes): `account(login="alice", bot=False)`, `pull_request(**overrides) -> PullRequest`, com padrões válidos: number 1, título `"fix: x"`, autor alice, criado em 2024-01-01 UTC, mergeado em 2024-01-03 UTC, base `"main"`, SHAs `"a"*40` e `"b"*40`. Também `review(login, at, body="")`, `review_comment(login, path, at)`, `conversation_comment(login, at)`, `commit(at, sha_char="c")` e `changed_file(path, additions=1, deletions=0)`. As datas desses builders são `datetime` aware.
- Testes: `is_merged`; `merged_at < created_at` é rejeitado; `number = 0` é rejeitado; `builders.pull_request()` produz um PR válido e mergeado.

### Task 074: `Tag`
Branch `pipeline/074-tag` · Título `feat(domain): add Tag model`
Resumo: tag do repositório com a data do commit apontado.

- `tag.py`: `Tag(name: str, commit_sha: Sha, committed_at: datetime)`. `name` é não vazio; `committed_at` é aware.
- Testes: nome vazio é rejeitado; data sem fuso é rejeitada.

### Task 075: `RepositoryMetadata`
Branch `pipeline/075-repository-metadata` · Título `feat(domain): add RepositoryMetadata model`
Resumo: metadados do repositório usados pelos critérios C1–C4.

- `repository_metadata.py`:
  ```python
  @dataclass(frozen=True, slots=True)
  class RepositoryMetadata:
      repo_id: RepoId
      primary_language: str | None   # nome do GitHub, ex.: "Java", "TypeScript"
      stars: int
      merged_pr_total: int
      last_commit_at: datetime
      default_branch: str
      is_fork: bool = False
      is_archived: bool = False
      is_mirror: bool = False
      has_build_manifest: bool = False
      description: str = ""
      topics: tuple[str, ...] = ()
  ```
- Invariantes: contagens não negativas; data aware; `default_branch` não vazio.
- Testes: estrela negativa é rejeitada; data sem fuso é rejeitada; padrões.

---

## Fase A — Trilha A2: regras independentes

### Task 076: `SeededSampler`
Branch `pipeline/076-seeded-sampler` · Título `feat(domain): add SeededSampler`
Resumo: sorteio reprodutível (semente 42).

- `domain/sampling/seeded_sampler.py`: `SeededSampler(seed: int)`. Expõe `sample[T](items: Sequence[T], k: int) -> list[T]`: `k > len(items)` devolve todos os itens, em ordem sorteada; `k < 0` dá `ContractViolation`. Cada chamada usa um `random.Random(seed)` novo, então o resultado depende só de `(seed, items, k)`.
- Testes: mesma entrada dá a mesma saída; sementes diferentes dão saídas diferentes (com itens suficientes); `k` maior que o total devolve todos; `k` negativo é rejeitado; não altera a sequência de entrada.

### Task 077: `WindowQuotaSampler`
Branch `pipeline/077-window-quota-sampler` · Título `feat(domain): add WindowQuotaSampler`
Resumo: sorteia N itens distribuídos entre as janelas (1.4 passo 5).

- `domain/sampling/window_quota_sampler.py`: `WindowQuotaSampler(sampler: SeededSampler)`. Expõe `sample[T](by_window: Mapping[WindowIndex, Sequence[T]], total: int) -> list[T]`.
  - A cota por janela é `total // len(by_window)`. De cada janela, em ordem de `WindowIndex`, sorteia `min(cota, disponíveis)`.
  - O que faltar para chegar a `total` sai das sobras de todas as janelas juntas (concatenadas em ordem de janela), num segundo sorteio.
  - Se não houver itens suficientes, devolve todos. `by_window` vazio devolve `[]`.
- Testes: 5 janelas com 10 itens cada e total 20 dão 4 por janela; uma janela com 1 item completa a partir das outras e o total continua 20; total maior que o disponível devolve todos; determinismo; sem duplicatas.

### Task 078: `StableTagPolicy`
Branch `pipeline/078-stable-tag-policy` · Título `feat(domain): add StableTagPolicy`
Resumo: decide se uma tag é de release estável (C5, 5.2).

- `domain/rules/stable_tag_policy.py`: `StableTagPolicy`, com `is_stable(name: str) -> bool`.
  - A tag precisa conter um dígito.
  - É rejeitada se, sem diferenciar maiúsculas, contiver um marcador de pré-release como token: `rc`, `alpha`, `beta`, `snapshot`, `pre`, `preview`, `dev`, `nightly`, `canary`, `m<digitos>` (milestone) ou os sufixos PEP 440 `a<n>`/`b<n>` colados num número.
- Testes (tabela):
  - estáveis: `v1.2.3`, `1.0`, `release-2.4.0`, `spring-boot-3.2.0`, `v10.0.0`;
  - não estáveis: `v1.0.0-rc1`, `1.0.0.RC2`, `3.0.0-M1`, `2.0.0-beta.1`, `v1.0-alpha`, `1.0b1`, `1.0a2`, `1.0.0.dev0`, `1.0-SNAPSHOT`, `v2-preview`, `nightly-2024`, `latest`, `main`.

### Task 079: `ProductionFileClassifier` e Java
Branch `pipeline/079-java-production-files` · Título `feat(domain): add production file classifier for Java`
Resumo: identifica arquivos de código de produção Java (1.4 passo 4).

- `domain/rules/production_files.py`: `class ProductionFileClassifier(Protocol): def is_production(self, path: str) -> bool`.
- `domain/rules/java_production_files.py`: `JavaProductionFiles`. Produção é um `.java` fora de diretórios de teste (`src/test/`, `test/`, `tests/`, `testFixtures/`, `it/` como segmento de caminho) e que não termina em `Test.java`, `Tests.java`, `IT.java` ou `TestCase.java`.
- Testes (tabela):
  - produção: `core/src/main/java/a/B.java`, `B.java`;
  - não produção: `src/test/java/BTest.java`, `core/src/main/java/BTest.java`, `README.md`, `pom.xml`, `build.gradle`, `src/it/java/X.java`.

### Task 080: TypeScript
Branch `pipeline/080-typescript-production-files` · Título `feat(domain): add production file classifier for TypeScript`
Resumo: identifica arquivos de produção TypeScript.

- `domain/rules/typescript_production_files.py`: `TypeScriptProductionFiles`. Produção é `.ts`, `.tsx`, `.mts` ou `.cts`, exceto:
  - `.d.ts`;
  - arquivos `*.test.*` e `*.spec.*`;
  - segmentos `__tests__`, `__mocks__`, `test`, `tests`, `e2e`, `fixtures`;
  - `*.config.ts`.
- Testes (tabela): produção `packages/core/src/index.ts`, `src/App.tsx`; não produção `src/a.test.ts`, `src/a.spec.tsx`, `types/x.d.ts`, `src/__tests__/a.ts`, `jest.config.ts`, `src/a.js`, `package.json`.

### Task 081: Python
Branch `pipeline/081-python-production-files` · Título `feat(domain): add production file classifier for Python`
Resumo: identifica arquivos de produção Python.

- `domain/rules/python_production_files.py`: `PythonProductionFiles`. Produção é `.py`, exceto:
  - segmentos `tests`, `test`, `testing`, `docs`, `examples`, `benchmarks`;
  - arquivos `test_*.py`, `*_test.py`, `conftest.py`, `setup.py`, `noxfile.py`.
- Testes (tabela): produção `src/requests/api.py`, `requests/__init__.py`; não produção `tests/test_api.py`, `src/pkg/test_x.py`, `pkg/x_test.py`, `conftest.py`, `setup.py`, `docs/conf.py`, `README.rst`.

### Task 082: fábrica de classificadores
Branch `pipeline/082-production-file-factory` · Título `feat(domain): select production file classifier by language`
Resumo: escolhe o classificador pela linguagem.

- `domain/rules/production_files.py` (acréscimo): `production_files_for(language: Language) -> ProductionFileClassifier`, usando um mapeamento imutável `Language → instância`.
- Testes: cada linguagem devolve o tipo certo; todas as linguagens do enum estão cobertas.

### Task 083: `PullRequestTypeTable`
Branch `pipeline/083-pr-type-table` · Título `feat(domain): add PullRequestTypeTable with defaults`
Resumo: tabela de mapeamento da D5 (prefixos do título e labels).

- `domain/rules/pull_request_type_table.py`: `PullRequestTypeTable(title_prefixes: Mapping[PullRequestType, tuple[str, ...]], labels: Mapping[PullRequestType, tuple[str, ...]])`.
  - Os valores ficam guardados em minúsculas. `PullRequestType.OTHER` não pode aparecer na tabela.
  - Um prefixo ou label não pode pertencer a dois tipos.
  - `DEFAULT_PR_TYPE_TABLE`:
    - feat: `feat`, `feature`;
    - fix: `fix`, `bugfix`, `hotfix`, `bug`;
    - refactor: `refactor`, `refactoring`, `perf`;
    - chore: `chore`, `build`, `ci`, `deps`, `style`, `test`, `docs`.
    - Labels: os mesmos termos, mais `enhancement`→feat e `dependencies`→chore.
- Testes: guarda em minúsculas; OTHER na tabela é rejeitado; prefixo duplicado entre tipos é rejeitado; a tabela padrão é válida.

### Task 084: `PullRequestTypeClassifier`
Branch `pipeline/084-pr-type-classifier` · Título `feat(domain): add PullRequestTypeClassifier`
Resumo: classifica o PR pelo título e, se não houver correspondência, pelas labels; o título tem precedência.

- `domain/rules/pull_request_type_classifier.py`: `PullRequestTypeClassifier(table: PullRequestTypeTable)`, com `classify(title: str, labels: Sequence[str]) -> PullRequestType`.
  - O título casa quando, depois de remover espaços e um prefixo opcional `[`, começa com o termo seguido de `:`, `(`, `!`, `]` ou espaço, sem diferenciar maiúsculas.
  - As labels casam por igualdade sem diferenciar maiúsculas. O primeiro tipo encontrado, na ordem do enum, vence.
  - Sem correspondência, devolve `OTHER`.
- Testes: `feat: x`→FEAT; `Fix(core): y`→FIX; `[refactor] z`→REFACTOR; `feat!: breaking`→FEAT; `fixture update`→OTHER (não casa `fix`); título sem prefixo com label `bug`→FIX; título `chore: x` com label `bug`→CHORE (título vence); nada→OTHER.

### Task 085: `WindowAssigner`
Branch `pipeline/085-window-assigner` · Título `feat(domain): add WindowAssigner`
Resumo: define as janelas `Ww = (R(w−1), R(w)]` e atribui datas a elas.

- `domain/rules/window_assigner.py`: `WindowAssigner(releases: Sequence[ReleaseRecord])`.
  - Valida: pelo menos 2 releases; todas do mesmo repo; índices `R0..Rn` contíguos; datas estritamente crescentes. Caso contrário, `ContractViolation`.
  - `windows -> tuple[WindowIndex, ...]` (W1..Wn).
  - `bounds(window) -> tuple[datetime, datetime]`.
  - `window_of(moment: datetime) -> WindowIndex | None`: `None` se antes ou igual a R0, ou depois de Rn.
- Testes: R0..R2 dão W1 e W2; um merge exatamente em R1 cai em W1 (inclusivo); um instante depois de R1 cai em W2; um merge em R0 dá `None`; depois de Rn dá `None`; releases fora de ordem são rejeitadas; repos misturados são rejeitados.

---

## Fase A — Trilha A3: métricas (`domain/metrics/`, mais `ModuleLayout`)

### Task 086: `ModuleLayout`
Branch `pipeline/086-module-layout` · Título `feat(domain): add ModuleLayout`
Resumo: mapa raiz → módulo (D2) e a resolução de arquivo para módulo.

- `domain/models/module_layout.py`: `ModuleLayout(roots: Mapping[str, str])`, com caminho raiz relativo (sem `/` final) → nome do módulo. Raízes vazias ou absolutas são rejeitadas.
  - `modules -> tuple[str, ...]`: nomes distintos, ordenados.
  - `module_of(path: str) -> str | None`: casa pelo prefixo de diretório mais longo (`path == root` ou `path.startswith(root + "/")`). Raiz `"."` casa qualquer caminho.
- Testes: prefixo mais longo vence (`core` vs `core/api`); `core-utils/x` não casa `core`; arquivo fora de qualquer raiz dá `None`; `modules` é ordenado e sem repetição; raiz absoluta é rejeitada.

### Task 087: `instability`
Branch `pipeline/087-instability` · Título `feat(domain): add Martin instability metric`
Resumo: `I = Ce / (Ca + Ce)`.

- `domain/metrics/instability.py`: `instability(afferent: int, efferent: int) -> float | None`. Devolve `None` se `Ca + Ce = 0`; contagens negativas dão `ContractViolation`.
- Testes: (1, 3) → 0.75; (0, 0) → None; (2, 0) → 0.0; (0, 2) → 1.0; negativo é rejeitado.

### Task 088: `aggregate_coupling`
Branch `pipeline/088-aggregate-coupling` · Título `feat(domain): aggregate file edges into module coupling`
Resumo: agrega as arestas entre arquivos em Ca, Ce e I por módulo (3.6).

- `domain/metrics/coupling_aggregator.py`: `ModuleCoupling(afferent: int, efferent: int, instability: float | None)` e `aggregate_coupling(edges: Iterable[tuple[str, str]], layout: ModuleLayout) -> dict[str, ModuleCoupling]`.
  - Todos os módulos do layout aparecem no resultado, inclusive os isolados.
  - Arestas com origem ou destino fora de qualquer módulo são ignoradas, e também as arestas internas a um módulo.
  - Ca e Ce contam **módulos distintos**, não arestas.
- Testes:
  - A→B e A→C dão Ce(A)=2, Ca(B)=1, Ca(C)=1;
  - duas arestas entre os mesmos módulos contam 1;
  - aresta interna é ignorada;
  - módulo isolado tem I None;
  - arquivo fora do layout é ignorado.

### Task 089: `mean_or_none`
Branch `pipeline/089-mean-or-none` · Título `feat(domain): add mean_or_none helper`
Resumo: média que ignora valores ausentes, usada para o ASI e para o SAR médio do período.

- `domain/metrics/statistics.py`: `mean_or_none(values: Iterable[float | None]) -> float | None`. É a média dos valores não `None`; devolve `None` se não houver nenhum.
- Testes: `[0.5, None, 1.0]` → 0.75; `[]` → None; `[None]` → None.

### Task 090: `review_density`
Branch `pipeline/090-review-density` · Título `feat(domain): add review density metric`
Resumo: `DR = n_comentarios / arquivos_alterados`.

- `domain/metrics/review_metrics.py`: `review_density(comment_count: int, changed_files: int) -> float`. `changed_files < 1` dá `ContractViolation`.
- Testes: (5, 4) → 1.25; (0, 3) → 0.0; `changed_files = 0` é rejeitado.

### Task 091: `iteration_rate`
Branch `pipeline/091-iteration-rate` · Título `feat(domain): add iteration rate metric`
Resumo: `TI = n_iteracoes / dias_abertos`, com `dias_abertos = max(tempo_merge_h / 24, 1)` (D6).

- `review_metrics.py`: `iteration_rate(iteration_count: int, merge_time_hours: float) -> float`.
- Testes: (2, 96) → 0.5; (3, 5) → 3.0 (menos de 1 dia conta como 1); (0, 48) → 0.0.

### Task 092: `relative_coverage`
Branch `pipeline/092-relative-coverage` · Título `feat(domain): add relative coverage metric`
Resumo: `AR = arquivos_discutidos / arquivos_alterados`.

- `review_metrics.py`: `relative_coverage(discussed_files: int, changed_files: int) -> float`. `changed_files < 1` ou `discussed > changed` dão `ContractViolation`.
- Testes: (2, 4) → 0.5; (0, 4) → 0.0; `discussed > changed` é rejeitado.

### Task 093: `MinMaxNormalizer`
Branch `pipeline/093-min-max-normalizer` · Título `feat(domain): add MinMaxNormalizer`
Resumo: normalização min-max calculada sobre todos os PRs (D1).

- `domain/metrics/min_max_normalizer.py`: `MinMaxNormalizer.fit(values: Sequence[float]) -> MinMaxNormalizer` (classmethod), com `normalize(value: float) -> float`.
  - Quando `max == min`, devolve 0.0.
  - O resultado é limitado a [0, 1].
  - Ajustar sobre uma sequência vazia dá `ContractViolation`.
- Testes: fit [0, 10] e normalize 5 → 0.5; valores constantes → 0.0; valor fora do intervalo é limitado; vazio é rejeitado.

### Task 094: `ReviewActivityScorer` (SAR)
Branch `pipeline/094-review-activity-scorer` · Título `feat(domain): add ReviewActivityScorer (SAR)`
Resumo: `SAR = 0,25 × norm(DR) + 0,25 × norm(TI) + 0,25 × norm(AR) + 0,25 × norm(n_revisores)` (D1).

- `domain/metrics/review_activity_scorer.py`:
  - `ReviewActivityInputs(review_density: float, iteration_rate: float, relative_coverage: float, reviewer_count: int)`.
  - `ReviewActivityScorer.fit(rows: Sequence[ReviewActivityInputs]) -> ReviewActivityScorer` (classmethod, um normalizador por componente), com `score(row) -> float`.
  - Pesos em `SAR_WEIGHTS: Final = (0.25, 0.25, 0.25, 0.25)`.
- Testes: o PR com todos os componentes no máximo dá 1.0; no mínimo, 0.0; caso misto com valor calculado à mão; o resultado fica sempre em [0, 1].

### Task 095: `delta_i` e `delta_relative`
Branch `pipeline/095-delta-metrics` · Título `feat(domain): add delta instability metrics`
Resumo: `ΔI = ASI_pós − ASI_pré` e `|ΔI| / n_modulos_tocados`.

- `domain/metrics/delta_metrics.py`:
  - `delta_i(asi_pre: float, asi_pos: float) -> float`.
  - `delta_relative(delta: float, touched_module_count: int) -> float`. `touched_module_count < 1` dá `ContractViolation`.
- Testes: (0.5, 0.625) → 0.125; negativo; relativo `abs`; contagem 0 é rejeitada.

### Task 096: `release_deltas`
Branch `pipeline/096-release-deltas` · Título `feat(domain): add release-to-release ASI deltas`
Resumo: `ΔI_release = ASI_r − ASI_(r−1)`, vazio em R0.

- `delta_metrics.py`: `release_deltas(asi_by_release: Sequence[float | None]) -> list[float | None]`. O primeiro elemento é sempre `None`. Se qualquer lado faltar, o resultado é `None`.
- Testes: `[0.4, 0.5, None, 0.6]` → `[None, 0.1, None, None]` (com `approx`); lista vazia → `[]`.

---

## Fase B — Trilha B1: regras sobre PRs

### Task 097: `BotDetector`
Branch `pipeline/097-bot-detector` · Título `feat(domain): add BotDetector`
Resumo: identifica contas de bot (1.4 passo 2, D3).

- `domain/rules/bot_detector.py`: `BotDetector(extra_logins: Iterable[str] = ())`, com logins comparados em minúsculas.
  - `is_bot(account: Account | None) -> bool`: verdadeiro se `is_bot_type`, se o login termina em `[bot]` ou se o login está na lista extra. `None` dá falso.
  - `is_human(account: Account | None) -> bool`: o account existe e não é bot. Ghost não é humano.
- Testes: `dependabot[bot]`; tipo Bot; login extra sem diferenciar maiúsculas; `alice` é humano; `None` não é bot nem humano.

### Task 098: `ReleaseSelector`
Branch `pipeline/098-release-selector` · Título `feat(domain): select consecutive stable releases`
Resumo: escolhe as N releases estáveis mais recentes como R0..R(N−1) (5.2).

- `domain/rules/release_selector.py`: `ReleaseSelector(policy: StableTagPolicy, count: int)`. Expõe `select(repo_id: RepoId, tags: Sequence[Tag]) -> tuple[ReleaseRecord, ...]`.
  - Filtra as tags estáveis.
  - Se várias tags apontam para o mesmo commit, fica a de maior nome.
  - Ordena por `(committed_at, name)` e pega as últimas `count`.
  - Numera da mais antiga (R0) para a mais nova.
  - Se houver menos estáveis do que `count`, devolve todas as que existem (quem decide é o C5).
- Testes: tags misturadas com rc devolvem só as estáveis; ordem cronológica e índices; duas tags no mesmo commit viram uma; 8 estáveis com `count` 6 dão as 6 mais novas; poucas devolvem as que existem.

### Task 099: `count_human_reviewers`
Branch `pipeline/099-count-human-reviewers` · Título `feat(domain): count distinct human reviewers`
Resumo: `n_revisores`, os humanos distintos com review ou comentário inline, sem o autor e sem bots.

- `domain/review_activity/reviewers.py`: `human_reviewer_logins(pr, bots) -> frozenset[str]` e `count_human_reviewers(pr: PullRequest, bots: BotDetector) -> int`.
- Testes: review e comentário da mesma pessoa contam 1; o autor é excluído; bot excluído; ghost excluído; comentário de conversa **não** conta.

### Task 100: `count_comments`
Branch `pipeline/100-count-comments` · Título `feat(domain): count review comments (D3)`
Resumo: `n_comentarios` = comentários inline + reviews com texto + comentários da conversa, sem bots.

- `domain/review_activity/comments.py`: `count_comments(pr: PullRequest, bots: BotDetector) -> int`. Os comentários do autor contam; os de bot não; os de ghost contam (não são bot).
- Testes: um de cada tipo dá 3; review sem texto não conta; bot não conta; autor conta.

### Task 101: `count_iterations`
Branch `pipeline/101-count-iterations` · Título `feat(domain): count post-review iterations (D4)`
Resumo: `n_iteracoes`, os commits com data posterior ao primeiro review humano.

- `domain/review_activity/iterations.py`: `count_iterations(pr: PullRequest, bots: BotDetector) -> int`. Sem review humano, o resultado é 0. Commit exatamente no instante do review não conta (estritamente depois).
- Testes: 2 commits antes e 3 depois dão 3; sem review dão 0; review de bot é ignorado como primeiro review; empate de horário não conta.

### Task 102: `count_discussed_files`
Branch `pipeline/102-count-discussed-files` · Título `feat(domain): count discussed files`
Resumo: `arquivos_discutidos`, os caminhos distintos com comentário inline humano que também estão entre os arquivos do PR.

- `domain/review_activity/discussed_files.py`: `count_discussed_files(pr: PullRequest, bots: BotDetector) -> int`.
- Testes: dois comentários no mesmo arquivo contam 1; comentário de bot é ignorado; caminho que não está nos arquivos alterados é ignorado; o resultado nunca passa de `len(files)`.

### Task 103: `merge_time_hours`
Branch `pipeline/103-merge-time-hours` · Título `feat(domain): compute merge time in hours`
Resumo: `tempo_merge_h = merged_at − created_at`.

- `domain/review_activity/timing.py`: `merge_time_hours(pr: PullRequest) -> float`. PR não mergeado dá `ContractViolation`.
- Testes: 36 h; 90 min → 1.5; PR não mergeado é rejeitado.

### Task 104: `count_changed_lines`
Branch `pipeline/104-count-changed-lines` · Título `feat(domain): count changed lines`
Resumo: `linhas_alteradas` = soma de additions + deletions.

- `domain/review_activity/size.py`: `count_changed_lines(pr: PullRequest) -> int`.
- Testes: soma de dois arquivos; PR sem arquivos dá 0.

### Task 105: `measure_review_activity`
Branch `pipeline/105-measure-review-activity` · Título `feat(domain): measure review activity of a pull request`
Resumo: reúne as métricas diretas de um PR num único valor.

- `domain/review_activity/review_activity.py`:
  - `ReviewActivity(reviewer_count: int, comment_count: int, iteration_count: int, merge_time_hours: float, changed_files: int, discussed_files: int, changed_lines: int)`.
  - `measure_review_activity(pr: PullRequest, bots: BotDetector) -> ReviewActivity`, onde `changed_files = len(pr.files)`.
- Testes: um PR montado com builders confere cada campo.

### Task 106: `touched_modules`
Branch `pipeline/106-touched-modules` · Título `feat(domain): resolve modules touched by a pull request`
Resumo: `modulos_tocados`, os módulos com pelo menos um arquivo de produção alterado.

- `domain/review_activity/touched_modules.py`: `touched_modules(pr: PullRequest, layout: ModuleLayout, production: ProductionFileClassifier) -> tuple[str, ...]`, ordenado e sem repetição.
- Testes: dois arquivos de produção no mesmo módulo dão 1; arquivo de teste é ignorado; arquivo fora de qualquer módulo é ignorado.

### Task 107: `EligibilityRule` e `PullRequestEligibility`
Branch `pipeline/107-pull-request-eligibility` · Título `feat(domain): add pull request eligibility chain`
Resumo: aplica as regras da seção 1.4 em ordem e para na primeira que rejeita.

- `domain/eligibility/eligibility_rule.py`: `class EligibilityRule(Protocol): reason: str; def accepts(self, pr: PullRequest) -> bool`.
- `domain/eligibility/pull_request_eligibility.py`: `PullRequestEligibility(rules: Sequence[EligibilityRule])`, com `first_rejection(pr) -> str | None` e `is_eligible(pr) -> bool`.
- Testes com regras stub: todas aceitam → `None`; para na primeira que rejeita (a segunda não é chamada); `is_eligible`.

### Task 108: `MergedIntoBranch`
Branch `pipeline/108-merged-into-branch` · Título `feat(domain): add merged-into-branch eligibility rule`
Resumo: o PR foi mergeado na branch principal.

- `domain/eligibility/merged_into_branch.py`: `MergedIntoBranch(branch: str)`, com `reason = "not_merged_into_default_branch"`. Aceita quando `is_merged`, `base_branch == branch` e `merge_commit_sha` e `parent_sha` estão presentes.
- Testes: aceita; não mergeado rejeita; outra base rejeita; sem SHAs rejeita.

### Task 109: `AuthorIsHuman`
Branch `pipeline/109-author-is-human` · Título `feat(domain): add author-is-human eligibility rule`
Resumo: autor não é bot (1.4 passo 2).

- `domain/eligibility/author_is_human.py`: `AuthorIsHuman(bots: BotDetector)`, com `reason = "bot_author"`. Autor ghost é rejeitado.
- Testes: humano é aceito; bot é rejeitado; ghost é rejeitado.

### Task 110: `HasHumanReviewer`
Branch `pipeline/110-has-human-reviewer` · Título `feat(domain): add has-human-reviewer eligibility rule`
Resumo: pelo menos 1 revisor humano diferente do autor (1.4 passo 3).

- `domain/eligibility/has_human_reviewer.py`: `HasHumanReviewer(bots: BotDetector)`, com `reason = "no_human_reviewer"`. Reutiliza `count_human_reviewers`.
- Testes: um revisor é aceito; só o autor rejeita; só bot rejeita.

### Task 111: `TouchesProductionCode`
Branch `pipeline/111-touches-production-code` · Título `feat(domain): add touches-production-code eligibility rule`
Resumo: pelo menos 1 arquivo de produção alterado (1.4 passo 4).

- `domain/eligibility/touches_production_code.py`: `TouchesProductionCode(production: ProductionFileClassifier)`, com `reason = "no_production_code"`.
- Testes: um arquivo de produção é aceito; só testes ou docs rejeitam.

### Task 112: `select_delta_sample`
Branch `pipeline/112-delta-sample` · Título `feat(domain): select delta sample pull requests`
Resumo: dos PRs sorteados, escolhe 3 com `n_modulos_tocados ≥ 1` (1.4 passo 6).

- `domain/sampling/delta_sample.py`: `select_delta_sample(records: Sequence[PullRequestRecord], size: int, sampler: SeededSampler) -> frozenset[int]`, que devolve os `pr_id`. Os candidatos são ordenados por `pr_id` antes do sorteio, para não depender da ordem de entrada.
- Testes: só PRs com módulo tocado; tamanho 3; determinismo independente da ordem de entrada; menos candidatos devolvem todos.

---

## Fase B — Trilha B2: critérios C1–C12 (`domain/criteria/`)

### Task 113: `AcceptanceThresholds`
Branch `pipeline/113-acceptance-thresholds` · Título `feat(domain): add AcceptanceThresholds`
Resumo: limiares dos critérios (1.3), com os padrões do plano piloto.

- `acceptance_thresholds.py`, com os padrões entre parênteses:
  - `min_stars` (1000), `min_merged_prs_total` (500);
  - `active_months` (6), `min_merged_prs_24m` (100), `min_stable_releases` (6);
  - `min_distinct_reviewers` (5), `min_reviewed_ratio` (0.5), `max_bot_ratio` (0.5);
  - `min_eligible_prs` (20), `min_prs_per_window` (2), `min_merged_at_ratio` (0.8), `min_modules` (5).
- Contagens não negativas; razões em [0, 1].
- Testes: padrões; razão fora de [0, 1] é rejeitada.

### Task 114: `RepositoryEvidence` e `CriterionResult`
Branch `pipeline/114-repository-evidence` · Título `feat(domain): add repository evidence protocol`
Resumo: as evidências são obtidas sob demanda, para não gastar API com repositórios já reprovados.

- `repository_evidence.py`: `class RepositoryEvidence(Protocol)` com os métodos:
  - `metadata() -> RepositoryMetadata`, `now() -> datetime`;
  - `stable_release_count() -> int`, `merged_prs_last_24_months() -> int`, `distinct_human_reviewers() -> int`;
  - `reviewed_ratio() -> float`, `bot_ratio() -> float`, `eligible_prs_per_window() -> Mapping[WindowIndex, int]`, `merged_at_ratio() -> float`;
  - `module_count() -> int`, `extractor_succeeds() -> bool`.
- `criterion.py`: `CriterionResult(code: str, passed: bool, detail: str)` e `class RepositoryCriterion(Protocol): code: str; def evaluate(self, evidence: RepositoryEvidence) -> CriterionResult`.
- Testes: `tests/fakes/fake_evidence.py` com `FakeEvidence` (dataclass com um campo por método e padrões que passam em tudo), mais um teste de conformidade com o Protocol.

### Task 115: `CriteriaEvaluator`
Branch `pipeline/115-criteria-evaluator` · Título `feat(domain): add lazy CriteriaEvaluator`
Resumo: avalia em ordem e para no primeiro critério reprovado.

- `criteria_evaluator.py`: `CriteriaOutcome(results: tuple[CriterionResult, ...])`, com `passed` e `failed_codes -> tuple[str, ...]`. `CriteriaEvaluator(criteria: Sequence[RepositoryCriterion])`, com `evaluate(evidence) -> CriteriaOutcome`.
- Testes com critérios stub: todos passam; para no primeiro que falha (os seguintes não são chamados); `failed_codes == ("C3",)`.

### Tasks 116–127: um critério por tarefa

Cada critério fica em `domain/criteria/c<NN>_<nome>.py`, com `code = "C<N>"`, e recebe os limiares no construtor. Os testes usam `FakeEvidence`, sempre com um caso que passa, um que falha e o caso de borda no limiar (o limiar passa).

| Task | Branch / classe | Regra |
|---|---|---|
| 116 | `pipeline/116-c1-language` · `LanguageCriterion(expected: Language)` | `metadata().primary_language`, sem diferenciar maiúsculas, é igual ao nome GitHub da linguagem (`Java`, `TypeScript`, `Python`). `None` reprova. |
| 117 | `pipeline/117-c2-software-project` · `SoftwareProjectCriterion()` | Reprova se for fork, arquivado ou espelho, se não tiver manifesto de build, ou se nome, descrição ou topics contiverem como palavra `awesome`, `tutorial`, `tutorials`, `course`, `curated`, `list`, `interview`, `cheatsheet` ou `examples`. |
| 118 | `pipeline/118-c3-large` · `LargeRepositoryCriterion(thresholds)` | `stars ≥ min_stars` e `merged_pr_total ≥ min_merged_prs_total`. |
| 119 | `pipeline/119-c4-active` · `ActiveRepositoryCriterion(thresholds)` | `now − last_commit_at ≤ active_months × 30 dias` e `merged_prs_last_24_months ≥ min_merged_prs_24m`. |
| 120 | `pipeline/120-c5-releases` · `StableReleasesCriterion(thresholds)` | `stable_release_count ≥ min_stable_releases`. |
| 121 | `pipeline/121-c6-reviewers` · `DistinctReviewersCriterion(thresholds)` | `distinct_human_reviewers ≥ min_distinct_reviewers`. |
| 122 | `pipeline/122-c7-real-review` · `RealReviewCriterion(thresholds)` | `reviewed_ratio ≥ min_reviewed_ratio`. |
| 123 | `pipeline/123-c8-bots` · `BotShareCriterion(thresholds)` | `bot_ratio < max_bot_ratio` (estrito: no limiar, reprova). |
| 124 | `pipeline/124-c9-enough-prs` · `EnoughPullRequestsCriterion(thresholds)` | Soma ≥ `min_eligible_prs` e cada janela ≥ `min_prs_per_window`. Mapeamento vazio reprova. |
| 125 | `pipeline/125-c10-merged-at` · `MergedAtCoverageCriterion(thresholds)` | `merged_at_ratio ≥ min_merged_at_ratio`. |
| 126 | `pipeline/126-c11-modules` · `ModulesCriterion(thresholds)` | `module_count ≥ min_modules`. |
| 127 | `pipeline/127-c12-extractor` · `ExtractorCriterion()` | `extractor_succeeds()`. |

Títulos: `feat(domain): add C<N> <nome> criterion` (ex.: `feat(domain): add C1 language criterion`). O `detail` informa o valor medido e o limiar (ex.: `"stars=850 < 1000"`).

---

## Fase B — Trilha B3: validação (seção 3.9, `domain/validation/`)

Várias regras da seção 3.9 já são garantidas em outros pontos e **não** ganham regra aqui:
- coluna faltando, sobrando ou fora de ordem: o leitor CSV;
- SHA com tamanho errado: `Sha`;
- data fora do formato UTC: o codec;
- `merged_at < created_at` e `arquivos_discutidos > arquivos_alterados`: `PullRequestRecord`;
- `i` fora de [0, 1]: `CouplingRecord`;
- `NA` e `-`: os codecs;
- chave duplicada: o escritor CSV.

Isso fica documentado na docstring de `default_validation_rules`.

### Task 128: `Violation` e `ContractDataset`
Branch `pipeline/128-validation-dataset` · Título `feat(domain): add validation dataset and violation`
Resumo: o conjunto de dados de um integrante e o formato das violações.

- `violation.py`: `Violation(rule: str, file: str, key: str, message: str)`.
- `contract_dataset.py`: `ContractDataset(repositories, releases, pull_requests, edges, couplings, deltas: tuple[...], justified_short_repos: frozenset[RepoId] = frozenset())`, com os tipos dos registros do contrato.
- Testes: criação e padrões.

### Task 129: `ValidationRule`, `ValidationReport` e `validate`
Branch `pipeline/129-validation-report` · Título `feat(domain): add validation rule protocol and report`
Resumo: roda todas as regras e consolida o resultado.

- `validation_rule.py`: `class ValidationRule(Protocol): code: str; def check(self, dataset: ContractDataset) -> list[Violation]`.
- `validation_report.py`: `ValidationReport(violations: tuple[Violation, ...])`, com `passed -> bool` e `render() -> str` (uma linha por violação, `"[rule] file key: message"`, e `"OK"` quando não houver nenhuma). `validate(dataset, rules: Sequence[ValidationRule]) -> ValidationReport`.
- Testes: sem violações dá passed e `"OK"`; com duas regras stub, junta as violações na ordem das regras.

### Tasks 130–137: uma regra por tarefa

Cada regra fica em `domain/validation/<nome>.py`, com `code` em snake_case, e tem testes com um dataset mínimo válido (sem violação) e um inválido (violação com `file` e `key` corretos). Um builder de dataset em `tests/fakes/contract_builders.py` é criado na Task 130 e reaproveitado pelas demais.

| Task | Classe | Regra (3.9) |
|---|---|---|
| 130 | `WindowMatchesReleases` | A `janela` de cada PR é igual a `WindowAssigner(releases do repo).window_of(merged_at)`. |
| 131 | `InstabilityMatchesCoupling` | `i` é igual a `ce/(ca+ce)` com tolerância de `5e-5`, e vazio se e somente se `ca + ce = 0`. |
| 132 | `EdgeCommitsAreKnown` | O `commit_sha` de cada aresta está nas releases do repo ou é `sha_pre`/`sha_pos` de um delta do repo. |
| 133 | `EdgePathsAreRelative` | Origem e destino são caminhos relativos sem segmento `..`, nem `/` ou letra de unidade no início. |
| 134 | `ExtractorConsistentPerRepo` | O `extrator` é único por repo, igual em arestas e acoplamento. |
| 135 | `StarterHasAllReleases` | Repo `titular` tem R0..R5 em releases e os mesmos índices em acoplamento (parametrizado por `expected_releases`, padrão 6). |
| 136 | `MinimumPullRequests` | Repo titular tem pelo menos `minimum` PRs (padrão 20), a menos que esteja em `justified_short_repos`. |
| 137 | `DeltaSampleConsistency` | `amostra_delta = 1` se e somente se existe linha em delta_pr, e cada titular tem exatamente `expected` (padrão 3) PRs na amostra. |

Títulos: `feat(domain): add <regra> validation rule`. Branches: `pipeline/130-window-matches-releases`, `pipeline/131-instability-matches-coupling`, `pipeline/132-edge-commits-known`, `pipeline/133-edge-paths-relative`, `pipeline/134-extractor-consistent`, `pipeline/135-starter-has-releases`, `pipeline/136-minimum-pull-requests`, `pipeline/137-delta-sample-consistency`.

### Task 138: `default_validation_rules`
Branch `pipeline/138-default-validation-rules` · Título `feat(domain): assemble default validation rules`
Resumo: a lista padrão usada pelo `revarq-validate`.

- `domain/validation/default_rules.py`: `default_validation_rules() -> tuple[ValidationRule, ...]`, com as 8 regras na ordem 130–137. A docstring lista as regras da 3.9 garantidas em outros pontos (ver acima).
- Testes: 8 regras, com `code`s únicos; um dataset válido completo passa em `validate`.

---

## Ao final do Plano 2

72 PRs (067–138) empilhados sobre `pipeline/066-example-config`, todos com CI verde e cobertura ≥ 90%.
