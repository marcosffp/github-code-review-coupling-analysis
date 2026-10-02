# Plano 4: Código local — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dar ao pipeline acesso ao código dos repositórios. São quatro portas (`CommandRunner`, `RepositoryCheckout`, `DependencyExtractor`, `ModuleLayoutDetector`), cada uma com seus adapters:
- o executor de processos;
- o checkout via `git`;
- os detectores de módulos (D2) das três linguagens;
- os extratores Depends, dependency-cruiser e grimp (D8).

Completam o plano as regras de domínio que filtram arestas e módulos de produção, a seção `[extractors]` da config e as factories por linguagem.

**Architecture:** as portas ficam em `revarq.ports` e devolvem modelos do domínio (`FileEdge`, `Extraction`, `ModuleLayout`). Os adapters ficam em `adapters/runner/`, `adapters/vcs/git/`, `adapters/modules/` e `adapters/extractors/`. Os extratores só produzem arestas brutas entre arquivos, com caminhos relativos à raiz do repositório. Três funções puras de domínio são aplicadas igualmente às três linguagens (D8):
- filtrar arestas internas entre arquivos de produção;
- remover duplicatas;
- descartar módulos sem código de produção.

Nenhuma ferramenta externa roda nos testes. Os extratores são testados com saídas reais salvas como fixtures e com um `FakeCommandRunner`. O grimp é testado com um pacote Python mínimo criado em `tmp_path`.

**Tech Stack:** Python 3.12, `grimp` (dependência nova), stdlib (`subprocess`, `json`, `zipfile`, `tempfile`, `fnmatch`), pytest, mypy strict, ruff.

**Base:** `pipeline/177-plan-03-sync` (fim do Plano 3).

---

## Decisões do grupo que este plano implementa

Tomadas em 2026-10-02:

- **D2, Java:** um módulo é uma pasta que tem `pom.xml`, `build.gradle` ou `build.gradle.kts` **e** arquivos rastreados em `<pasta>/src/main/java/`, em qualquer profundidade. Agregadores sem código ficam de fora. O nome do módulo é o caminho relativo da pasta, e a raiz do repositório se chama `<root>`.
- **D2, TypeScript:** um módulo é uma pasta de workspace com `package.json`. Os workspaces vêm de `workspaces` no `package.json` da raiz (lista, ou objeto com `packages`), de `pnpm-workspace.yaml` ou de `lerna.json`. Um repositório sem workspace tem um único módulo `<root>` e reprova no C11.
- **D2, Python:** os pacotes raiz são as pastas com `__init__.py` na raiz do repositório ou em `src/`.
  - Com um único pacote raiz, os módulos são o próprio pacote (com os arquivos soltos nele) e cada subpacote direto.
  - Com vários pacotes raiz, cada um é um módulo.
  - O nome é pontuado, por exemplo `django` e `django.db`.
- **Módulos sem produção:** um módulo só conta (no C11 e no ASI) se tiver ao menos 1 arquivo de produção, pelo `ProductionFileClassifier` da linguagem.
- **Depends:**
  - O JAR do release oficial (v0.9.7) é indicado em `extractors.depends_jar`.
  - A versão é lida do manifest do JAR e gravada em `extrator`.
  - Todo tipo de dependência (Import, Call, Extend, Use, ...) vira aresta, deduplicada.
- **dependency-cruiser:**
  - Roda por `npx --yes dependency-cruiser@<versão>`, com a versão fixada em `extractors.dependency_cruiser_version` (padrão `18.5.0`). Só exige Node.
  - Imports entre pacotes do workspace que não resolvem (sem `node_modules`) são mapeados para o arquivo de entrada do pacote.
- **grimp:** roda num processo Python separado, pelo `CommandRunner`, para isolar `sys.path`, memória e timeout. Recebe os pacotes raiz do D2 Python.

## Decisões técnicas deste plano

- **Clones** ficam em `<data_dir>/work/<repo_id>`, criados uma vez com `git clone --filter=blob:none --no-checkout` e reaproveitados entre as etapas. Cada checkout faz `git checkout --force --detach <sha>` seguido de `git clean -ffdx`. Se o SHA não existir localmente, roda `git fetch origin <sha>` antes.
- **Arquivos rastreados:** saem de `git ls-files -z`, e são a única fonte da lista de arquivos de um checkout. Os detectores e o filtro de arestas usam essa lista; ninguém percorre o disco para descobrir arquivos.
- **Falhas de processo:**
  - Timeout, código de saída diferente de 0 ou saída inválida de ferramenta dão `PermanentError` da unidade, com as últimas 20 linhas de stderr.
  - Executável inexistente dá `ConfigurationError`.
- **Arestas:** os extratores devolvem `Extraction(tool, edges)` com caminhos relativos, canônicos e separados por `/`. Quem chama aplica `internal_production_edges`.

---

## Convenções

As convenções dos Planos 1 a 3 continuam valendo: uma branch `pipeline/NNN-slug` com um único commit por tarefa, título exato, sem `Co-Authored-By`, TDD real, API pública exata e testes obrigatórios.

Pacotes novos:
- `adapters/runner/`, `adapters/vcs/`, `adapters/vcs/git/`, `adapters/modules/` e `adapters/extractors/`;
- os testes espelham esses pacotes;
- as fixtures ficam em `tests/fixtures/extractors/` e `tests/fixtures/modules/`.

## Trilhas e paralelismo

| Fase | Trilha | Tarefas | Depende de |
|---|---|---|---|
| A | A1 Domínio e portas | 178–187 | Plano 3 |
| A | A2 Configuração | 188–189 | Plano 3 |
| B | B1 Processos e git | 190–192 | A1 |
| B | B2 Detectores de módulos | 193–196 | A1 |
| B | B3 Extratores | 197–201 | A1, A2 |
| C | C1 Montagem | 202–204 | B |

**Só a Task 197 mexe em `pyproject.toml`/`uv.lock`.**

---

## Fase A — Trilha A1: domínio e portas

### Task 178: `FileEdge`
Branch `pipeline/178-file-edge` · Título `feat(domain): add FileEdge model`
Resumo: dependência de um arquivo para outro, como sai de um extrator.

- `domain/models/file_edge.py`: `FileEdge(source: str, target: str)`, frozen e slots. Os dois caminhos precisam ser relativos e canônicos: separados por `/`, sem segmento vazio, `.` ou `..`, sem `\`, sem `/` no início e sem espaços nas pontas. Caso contrário, `ContractViolation`.
- O validador entra como `require_relative_path(value, field_name)` em `domain/models/invariants.py`, e `ModuleLayout` passa a usá-lo para os caminhos (o comportamento não muda).
- Testes: cria; cada forma inválida é rejeitada; ordenável (`order=True`); o helper é testado diretamente.

### Task 179: `Extraction`
Branch `pipeline/179-extraction` · Título `feat(domain): add Extraction model`
Resumo: resultado de um extrator, com a ferramenta e a versão.

- `domain/models/extraction.py`: `Extraction(tool: str, edges: tuple[FileEdge, ...])`. `tool` não pode estar em branco (ex.: `"depends 0.9.7"`). `edges` é congelado em tupla.
- Testes: `tool` em branco é rejeitado; uma lista vira tupla.

### Task 180: `internal_production_edges`
Branch `pipeline/180-internal-production-edges` · Título `feat(domain): keep internal production edges`
Resumo: filtro da seção 3.5, comum às três linguagens.

- `domain/rules/edge_filter.py`: `internal_production_edges(edges: Iterable[FileEdge], files: Collection[str], classifier: ProductionFileClassifier) -> tuple[FileEdge, ...]`. Mantém uma aresta quando as duas pontas estão em `files` (arquivos rastreados) e as duas são de produção. Descarta auto-arestas e duplicatas, e devolve o resultado ordenado.
- Testes:
  - aresta para arquivo fora de `files` (externo) é descartada;
  - aresta com teste numa das pontas é descartada;
  - auto-aresta é descartada;
  - duplicata vira uma só;
  - a saída é ordenada.

### Task 181: `production_layout`
Branch `pipeline/181-production-layout` · Título `feat(domain): drop modules without production code`
Resumo: só contam módulos com ao menos 1 arquivo de produção.

- `domain/rules/production_layout.py`: `production_layout(layout: ModuleLayout, files: Iterable[str], classifier: ProductionFileClassifier) -> ModuleLayout`. Remove as raízes cujo módulo não recebe nenhum arquivo de produção por `module_of`.
- Testes: módulo só de testes some; módulo com 1 arquivo de produção fica; módulo com várias raízes fica se qualquer uma tiver produção; layout vazio continua vazio.

### Task 182: `python_root_packages`
Branch `pipeline/182-python-root-packages` · Título `feat(domain): find Python root packages`
Resumo: pacotes raiz do D2 Python, a partir da lista de arquivos rastreados.

- `domain/rules/python_root_packages.py`:
  - `PythonPackage(name: str, path: str)`.
  - `python_root_packages(files: Collection[str]) -> tuple[PythonPackage, ...]`: as pastas `X` com `X/__init__.py` em `files`, na raiz (`X`) ou em `src/` (`src/X`), cujo nome não esteja na lista de pastas excluídas do `PythonProductionFiles` (`tests`, `docs` etc.).
  - O resultado sai ordenado por nome. Um nome repetido entre a raiz e `src/` dá `ContractViolation`.
  - `direct_subpackages(package: PythonPackage, files) -> tuple[PythonPackage, ...]` devolve os subpacotes diretos, com nome pontuado.
- Testes: layout plano; layout `src/`; pasta sem `__init__.py` ignorada; `tests/` ignorado; vários pacotes; subpacotes diretos (não os netos); colisão entre raiz e `src/`.

### Task 183: porta `CommandRunner`
Branch `pipeline/183-command-runner-port` · Título `feat(ports): add CommandRunner port`
Resumo: executar um comando externo com timeout.

- `ports/command_runner.py`:
  - `CommandResult(stdout: str, stderr: str)`.
  - `CommandRunner(Protocol)` com `run(args: Sequence[str], cwd: Path, timeout_seconds: float, env: Mapping[str, str] | None = None) -> CommandResult`.
  - A docstring define as falhas: saída diferente de 0 ou timeout → `PermanentError`; executável ausente → `ConfigurationError`.
- Teste: um fake satisfaz o Protocol.

### Task 184: porta `RepositoryCheckout`
Branch `pipeline/184-repository-checkout-port` · Título `feat(ports): add RepositoryCheckout port`
Resumo: deixar o código de um SHA disponível localmente.

- `ports/repository_checkout.py`: `RepositoryCheckout(Protocol)` com:
  - `checkout(repo: RepoId, sha: Sha) -> Path`;
  - `tracked_files(path: Path) -> tuple[str, ...]`, os caminhos relativos ordenados.
- Teste: conformidade.

### Task 185: porta `DependencyExtractor`
Branch `pipeline/185-dependency-extractor-port` · Título `feat(ports): add DependencyExtractor port`
Resumo: arestas arquivo→arquivo de um checkout.

- `ports/dependency_extractor.py`: `DependencyExtractor(Protocol)` com `extract(root: Path, files: tuple[str, ...]) -> Extraction`. A docstring diz que as arestas são brutas (o filtro é `internal_production_edges`).
- Teste: conformidade.

### Task 186: porta `ModuleLayoutDetector`
Branch `pipeline/186-module-layout-detector-port` · Título `feat(ports): add ModuleLayoutDetector port`
Resumo: módulos (D2) de um checkout.

- `ports/module_layout_detector.py`: `ModuleLayoutDetector(Protocol)` com `detect(root: Path, files: tuple[str, ...]) -> ModuleLayout`. A docstring diz que o resultado ainda passa por `production_layout`.
- Teste: conformidade.

### Task 187: `FakeCommandRunner`
Branch `pipeline/187-fake-command-runner` · Título `test(ports): add scripted fake command runner`
Resumo: fake roteirizado para os adapters de processo.

- `tests/fakes/fake_command_runner.py`: `FakeCommandRunner(results: Iterable[CommandResult | Exception | Callable[[Sequence[str], Path], CommandResult]])`.
  - Registra `calls: list[tuple[tuple[str, ...], Path, float]]`.
  - Um item chamável recebe `(args, cwd)`, para simular uma ferramenta que grava arquivos de saída.
  - Se o roteiro acabar, dá `AssertionError`.
- Testes: ordem; exceção roteirizada; item chamável; registro das chamadas.

## Fase A — Trilha A2: configuração

### Task 188: `ExtractorsConfig`
Branch `pipeline/188-extractors-config` · Título `feat(config): add extractors configuration types`
Resumo: tipos da seção `[extractors]`.

- `config/extractors_config.py`: `ExtractorsConfig(depends_jar: Path, depends_heap: str, java_executable: str, dependency_cruiser_version: str, npx_executable: str, git_executable: str, command_timeout_seconds: float, clone_timeout_seconds: float)`. Validações:
  - `depends_heap` casa `^[0-9]+[mMgG]$`;
  - a versão casa `^[0-9]+\.[0-9]+\.[0-9]+$`;
  - executáveis não em branco;
  - timeouts finitos e > 0.
  - O erro é `ConfigurationError` com a chave (`extractors.<campo>`).
- **Não** altera `AppConfig` nem o loader (a lição da Task 163).
- Testes: cada validação.

### Task 189: loader da seção `[extractors]`
Branch `pipeline/189-extractors-config-loader` · Título `feat(config): load the extractors section`
Resumo: `AppConfig` ganha `extractors`, o loader lê a seção e o exemplo ganha o bloco.

- `depends_jar` é resolvido relativo à pasta do arquivo de config (como `data_dir`). O loader não exige que o JAR exista; quem verifica é o extrator, ao rodar.
- `revarq.example.toml` ganha:

```toml
[extractors]
depends_jar = "../ferramentas/depends/depends.jar"  # JAR do release v0.9.7 do Depends
depends_heap = "4g"                                 # memória da JVM (-Xmx)
java_executable = "java"
dependency_cruiser_version = "18.5.0"               # roda via npx, só exige Node
npx_executable = "npx"
git_executable = "git"
command_timeout_seconds = 1800
clone_timeout_seconds = 1800
```

- Testes: carrega o bloco; caminho relativo resolvido; falta de `[extractors]` dá `ConfigurationError`; o exemplo carrega igual aos padrões. Os builders de teste de config ganham o bloco.

## Fase B — Trilha B1: processos e git

### Task 190: `SubprocessRunner`
Branch `pipeline/190-subprocess-runner` · Título `feat(runner): run external commands with a timeout`
Resumo: único ponto que cria processos.

- `adapters/runner/subprocess_runner.py`: `SubprocessRunner()` implementa `CommandRunner` com `subprocess.run(args, cwd=..., env=..., capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=...)`.
  - `env=None` herda o ambiente; um `env` dado é mesclado sobre `os.environ`.
  - Código diferente de 0 dá `PermanentError(f"{args[0]} exited with {code}: <últimas 20 linhas de stderr>")`.
  - `TimeoutExpired` dá `PermanentError(f"{args[0]} timed out after {t}s")`.
  - `FileNotFoundError` dá `ConfigurationError(f"executable not found: {args[0]}")`.
  - `args` vazio dá `ContractViolation`.
- Testes: rodam `sys.executable -c ...` de verdade (processo local, sem rede):
  - stdout capturado;
  - saída 3 dá `PermanentError` com o stderr;
  - só as últimas 20 linhas aparecem;
  - timeout de 0,5 s com `time.sleep(5)`;
  - executável inexistente;
  - `env` mesclado;
  - `cwd` respeitado.

### Task 191: `GitCliCheckout.tracked_files`
Branch `pipeline/191-git-tracked-files` · Título `feat(vcs): list tracked files with git`
Resumo: a lista de arquivos de um checkout.

- `adapters/vcs/git/git_cli_checkout.py`: `GitCliCheckout(runner: CommandRunner, work_dir: Path, git: str, timeout_seconds: float, clone_url: Callable[[RepoId], str] = <https://github.com/{full_name}.git>)`. Nesta tarefa, só `tracked_files(path)`: roda `git -C <path> ls-files -z` e separa por `\0`, sem vazios, ordenado. Um caminho não canônico dá `PermanentError`.
- Testes com `FakeCommandRunner`: comando exato; separação por NUL; caminho com espaço preservado; caminho com `..` dá `PermanentError`.

### Task 192: `GitCliCheckout.checkout`
Branch `pipeline/192-git-checkout` · Título `feat(vcs): check out a commit with git`
Resumo: clone parcial reaproveitado e checkout destacado.

- `checkout(repo, sha) -> Path`, com `dir = work_dir / repo.value`:
  1. Se `dir/.git` não existir, roda `git clone --filter=blob:none --no-checkout <url> <dir>` (cwd `work_dir`, timeout de clone).
  2. Roda `git -C dir cat-file -e <sha>^{commit}`. Se falhar, roda `git -C dir fetch origin <sha>`.
  3. Roda `git -C dir checkout --force --detach <sha>`.
  4. Roda `git -C dir clean -ffdx`.
  5. Devolve `dir`.
- Um clone pela metade (pasta sem `.git`) é apagado antes de clonar de novo.
- Testes com `FakeCommandRunner`: clone na primeira vez e nenhum clone na segunda; fetch só quando `cat-file` falha; ordem e argumentos exatos; pasta pela metade é limpa.
- Teste de integração opcional com um repositório git local criado em `tmp_path`, por `clone_url` apontando para `file://`. Marcado com `@pytest.mark.skipif(shutil.which("git") is None)`.

## Fase B — Trilha B2: detectores de módulos (`adapters/modules/`)

### Task 193: `MavenGradleLayout`
Branch `pipeline/193-maven-gradle-layout` · Título `feat(modules): detect Maven and Gradle modules`
Resumo: D2 Java.

- `maven_gradle_layout.py`: `MavenGradleLayout()` implementa `ModuleLayoutDetector`. Os módulos são as pastas `d` (incluindo a raiz `.`) que têm, em `files`, `d/pom.xml`, `d/build.gradle` ou `d/build.gradle.kts`, **e** algum arquivo sob `d/src/main/java/`. A raiz é `d` e o nome é `d`; a raiz do repositório vira raiz `.` com nome `<root>`.
- Testes: multi-módulo Maven; Gradle `.kts`; agregador sem código fica fora; aninhado (pai e filho com código são dois módulos, e o arquivo do filho cai no filho); projeto de um módulo só.

### Task 194: pacotes de workspace TypeScript
Branch `pipeline/194-ts-workspace-packages` · Título `feat(modules): read TypeScript workspace packages`
Resumo: lista os pacotes do workspace e o arquivo de entrada de cada um.

- `ts_workspace_packages.py`:
  - `WorkspacePackage(name: str | None, path: str, entry: str | None)`.
  - `workspace_packages(root: Path, files: Collection[str]) -> tuple[WorkspacePackage, ...]`.
  - Os padrões vêm de `workspaces` no `package.json` da raiz (lista, ou objeto com `packages`), de `pnpm-workspace.yaml` (lista `packages:` com itens `- 'glob'`, `- "glob"` ou `- glob`; um leitor mínimo, sem dependência YAML) e de `lerna.json` (`packages`). Os padrões são unidos.
  - Cada padrão é casado contra as pastas `d` que têm `d/package.json` em `files` (`fnmatch` por segmento, com `**` valendo zero ou mais segmentos). Padrões `!negados` excluem.
  - `name` vem do `package.json` do pacote.
  - `entry` é o primeiro arquivo existente em `files` entre:
    - `source`, `types`, `typings` e `main` do `package.json`, com `.js` trocado por `.ts`/`.tsx` e `dist/`/`lib/` trocado por `src/`;
    - depois `src/index.ts`, `src/index.tsx` e `index.ts`.
  - Sem workspace, devolve vazio. Um `package.json` inválido dá `PermanentError` com o caminho.
- Fixtures: `tests/fixtures/modules/ts_*` (árvores mínimas criadas pelos testes em `tmp_path`).
- Testes: npm/yarn (lista e objeto); pnpm; lerna; negação; `**`; `entry` por `types` e por fallback; sem workspace.

### Task 195: `TsWorkspaceLayout`
Branch `pipeline/195-ts-workspace-layout` · Título `feat(modules): detect TypeScript workspace modules`
Resumo: D2 TypeScript.

- `ts_workspace_layout.py`: `TsWorkspaceLayout()` implementa `ModuleLayoutDetector`. Cada `workspace_packages(...)` vira raiz `path` com nome `path`. Sem workspace, o resultado é `{".": "<root>"}`.
- Testes: workspace com 3 pacotes; sem workspace, um módulo; pacote aninhado.

### Task 196: `PythonPackageLayout`
Branch `pipeline/196-python-package-layout` · Título `feat(modules): detect Python package modules`
Resumo: D2 Python.

- `python_package_layout.py`: `PythonPackageLayout()` implementa `ModuleLayoutDetector` usando `python_root_packages` e `direct_subpackages`.
  - Com um pacote raiz `P`, o resultado é `{P.path: P.name}` mais `{sub.path: sub.name}` para cada subpacote direto. Os arquivos soltos de `P` caem em `P`, e os dos subpacotes, no subpacote, pela raiz mais específica.
  - Com vários pacotes raiz, cada um vira um módulo.
  - Sem pacote, o resultado é vazio.
- Testes: pacote único com subpacotes (e o neto cai no subpacote); layout `src/`; vários pacotes raiz; nenhum pacote.

## Fase B — Trilha B3: extratores (`adapters/extractors/`)

### Task 197: dependência grimp
Branch `pipeline/197-grimp-dependency` · Título `build(deps): add grimp`
Resumo: biblioteca do extrator Python.

- `uv add "grimp>=3.5"`. Cria `adapters/extractors/` com o espelho de testes.
- Teste: `test_grimp_is_importable`.

### Task 198: `DependsExtractor`
Branch `pipeline/198-depends-extractor` · Título `feat(extractors): extract Java file dependencies with Depends`
Resumo: D8 Java.

- `depends_extractor.py`: `DependsExtractor(runner: CommandRunner, java: str, jar: Path, heap: str, timeout_seconds: float)`.
  - Em `extract`, cria uma pasta temporária fora do checkout (`tempfile.TemporaryDirectory`) e roda `[java, f"-Xmx{heap}", "-jar", str(jar), "java", str(root), "deps", "-f", "json", "-g", "file", "-d", <tmp>]`, com cwd `root`.
  - Lê `<tmp>/deps-file.json` (ou o único `.json` da pasta). `variables` é a lista de caminhos; cada item de `cells` com `src` e `dest` vira uma aresta de qualquer tipo.
  - Os caminhos são tornados relativos a `root` (absoluto dentro de `root` → relativo; já relativo → mantido; fora de `root` → descartado) e normalizados para `/`.
  - `tool = f"depends {versão}"`. A versão vem de `Implementation-Version` em `META-INF/MANIFEST.MF` do JAR (`zipfile`); sem manifest, vem do nome do arquivo (`depends-0.9.7.jar` → `0.9.7`). Senão, `ConfigurationError`.
  - JAR inexistente dá `ConfigurationError("extractors.depends_jar not found: <caminho>")`. Saída ausente ou JSON inválido dá `PermanentError`.
- Fixture: `tests/fixtures/extractors/depends_file.json` com caminhos absolutos simulados, 3 arquivos, um `cell` com vários tipos e um caminho fora da raiz.
- Testes: comando exato; parsing da fixture (o item chamável do `FakeCommandRunner` grava a fixture na pasta de saída); caminhos relativizados; caminho de fora descartado; versão pelo manifest (JAR mínimo criado com `zipfile` em `tmp_path`); versão pelo nome; JAR ausente.

### Task 199: `DependencyCruiserExtractor`
Branch `pipeline/199-dependency-cruiser-extractor` · Título `feat(extractors): extract TypeScript file dependencies with dependency-cruiser`
Resumo: D8 TypeScript, só com as dependências resolvidas.

- `dependency_cruiser_extractor.py`: `DependencyCruiserExtractor(runner: CommandRunner, npx: str, version: str, timeout_seconds: float)`.
  - `extract` roda `[npx, "--yes", f"dependency-cruiser@{version}", "--no-config", "--output-type", "json", "--do-not-follow", "node_modules", "--exclude", "(^|/)node_modules/", "--ts-pre-compilation-deps", *(["--ts-config", "tsconfig.json"] if "tsconfig.json" in files else []), "."]` com cwd `root`, e lê o JSON do stdout.
  - Para cada `modules[].source` e cada `dependencies[]` com `resolved` local, `couldNotResolve` falso, `coreModule` falso e `"npm"` fora de `dependencyTypes`, gera a aresta `(source, resolved)`.
  - `tool = f"dependency-cruiser {version}"`. JSON inválido dá `PermanentError`.
- Fixture: `tests/fixtures/extractors/dependency_cruiser.json` com saída real reduzida: dependência local, npm, core, não resolvida e de tipo.
- Testes: comando exato com e sem `tsconfig.json`; só as locais viram arestas; JSON inválido.

### Task 200: worker do grimp
Branch `pipeline/200-grimp-worker` · Título `feat(extractors): collect Python imports with grimp in a worker`
Resumo: processo separado que roda o grimp.

- `grimp_worker.py`:
  - Expõe `collect_edges(root: Path, packages: Sequence[PythonPackage]) -> list[tuple[str, str]]` e `main(argv) -> int`.
  - `main` recebe `<root> <nome>=<caminho> ...`, põe as pastas pai de cada pacote no início de `sys.path`, roda `grimp.build_graph(*nomes, include_external_packages=False, cache_dir=None)` e imprime `{"edges": [[origem, destino], ...]}`.
  - Cada módulo importado diretamente vira aresta entre arquivos. O módulo vira arquivo pelo caminho: `<pasta do pacote>/<resto>.py`, ou `<...>/__init__.py` se for pacote.
  - Executável por `python -m revarq.adapters.extractors.grimp_worker`.
- Testes: um pacote mínimo em `tmp_path` (`pkg/__init__.py`, `pkg/a.py` importando `pkg.b`, `pkg/b.py`, `pkg/sub/__init__.py` importando `pkg.a`) produz as arestas esperadas; import externo (`json`) não vira aresta; `main` com argumentos inválidos devolve 2.

### Task 201: `GrimpExtractor`
Branch `pipeline/201-grimp-extractor` · Título `feat(extractors): extract Python file dependencies with grimp`
Resumo: D8 Python.

- `grimp_extractor.py`: `GrimpExtractor(runner: CommandRunner, python: str = sys.executable, timeout_seconds: float)`.
  - `extract` calcula `python_root_packages(files)`. Sem pacotes, devolve `Extraction(tool, ())`.
  - Roda `[python, "-m", "revarq.adapters.extractors.grimp_worker", str(root), *(f"{p.name}={p.path}" ...)]` e lê o JSON.
  - `tool = f"grimp {importlib.metadata.version('grimp')}"`. JSON inválido dá `PermanentError`.
- Testes com `FakeCommandRunner`: argumentos exatos; parsing; sem pacotes não chama o runner. Um teste de integração roda o worker de verdade no pacote mínimo, com o `SubprocessRunner` da B1 se já estiver na base, ou com um runner local de teste.

## Fase C — Trilha C1: montagem

### Task 202: imports entre pacotes do workspace
Branch `pipeline/202-workspace-import-resolution` · Título `feat(extractors): resolve imports between workspace packages`
Resumo: o import de um pacote irmão vira aresta para o arquivo de entrada dele.

- `DependencyCruiserExtractor` passa a receber `packages: Callable[[Path, Collection[str]], tuple[WorkspacePackage, ...]] = workspace_packages`.
- Uma dependência com `couldNotResolve: true` cujo `module` é o nome de um pacote do workspace, ou `nome/subcaminho`, vira aresta para:
  - `entry`, no caso de `nome`;
  - o primeiro arquivo existente entre `<path>/src/<sub>.ts`, `.tsx`, `/index.ts`, `<path>/<sub>.ts`, `.tsx` e `/index.ts`, no caso de `nome/sub`.
- O que não resolver é descartado. A contagem de descartes vai na própria `Extraction`, pelo campo novo `unresolved: int = 0` (adicionado aqui ao modelo da Task 179).
- Testes: import de pacote irmão mapeado para `entry`; subcaminho; pacote sem `entry` descartado e contado; nome que não é do workspace (npm) continua fora.

### Task 203: `ExtractorFactory`
Branch `pipeline/203-extractor-factory` · Título `feat(factories): choose the dependency extractor by language`
Resumo: D8 por linguagem.

- `factories/extractor_factory.py`: `ExtractorFactory(config: ExtractorsConfig, runner: CommandRunner)` com `for_language(language: Language) -> DependencyExtractor`, que devolve `DependsExtractor` (java), `DependencyCruiserExtractor` (typescript) ou `GrimpExtractor` (python), configurados pela seção. Usa um registro `Mapping[Language, construtor]`.
- Testes: classe certa por linguagem; o registro cobre todo `Language`; os parâmetros vêm da config.

### Task 204: `ModuleLayoutFactory`
Branch `pipeline/204-module-layout-factory` · Título `feat(factories): choose the module layout detector by language`
Resumo: D2 por linguagem.

- `factories/module_layout_factory.py`: `ModuleLayoutFactory()` com `for_language(language) -> ModuleLayoutDetector`, que devolve `MavenGradleLayout`, `TsWorkspaceLayout` ou `PythonPackageLayout`.
- Testes: classe certa; o registro cobre todo `Language`.

---

## Ajustes feitos nas revisões

O código publicado é a referência. Os pontos abaixo diferem do texto das tarefas e foram aprovados na revisão de cada trilha.

- **178 `require_relative_path`:** caminhos com espaço nas pontas são aceitos, porque o git permite esses nomes. Só são rejeitados caminho em branco, `\`, segmento vazio, `.`, `..` e `/` no início.
- **182 pacotes Python:** `src` não é pacote raiz quando existe `src/<X>/__init__.py`. Nomes de pacote precisam ser identificadores Python que não sejam palavra reservada. Pastas excluídas são comparadas sem diferenciar maiúsculas, via `is_excluded_directory`.
- **187 `FakeCommandRunner`:** registra `(args, cwd, timeout, env)` e tem `assert_exhausted()`.
- **190 `SubprocessRunner`:** usa `Popen` com `start_new_session=True` e `stdin=DEVNULL`. No timeout, encerra o grupo de processos inteiro.
- **191–192 git:**
  - toda chamada roda com `GIT_TERMINAL_PROMPT=0` e `GCM_INTERACTIVE=never`;
  - `cat-file` roda com `--no-lazy-fetch`;
  - o clone vai para `<repo>.partial` e só é renomeado para o lugar final depois de terminar;
  - `work_dir` é resolvido;
  - a classe assume um único processo escrevendo em cada pasta de repositório.
- **193 Maven/Gradle:** com `settings.gradle(.kts)` na raiz, qualquer `*.gradle`/`*.gradle.kts` conta como arquivo de build, o que cobre o `buildFileName` customizado do Spring e do Hibernate. `buildSrc` nunca é módulo.
- **194 workspaces TypeScript:**
  - a resolução da entrada prefere o fonte TS e lê `exports`; `.d.ts` e saída de build nunca vencem um fonte;
  - Lerna sem `packages` assume `packages/*`;
  - `node_modules` e pastas ocultas são ignoradas;
  - `{a,b}` é expandido;
  - o pnpm aceita lista inline.
  
  A lógica foi dividida em `pnpm_workspace.py`, `workspace_globs.py` e `ts_package_entry.py`.
- **193–196 detectores:** dado de repositório inválido vira `PermanentError` via `layout_building.build_layout`.
- **198 Depends:**
  - a saída é `deps.json`;
  - as variáveis são comparadas com `root.resolve()`, e nenhuma variável dentro da raiz dá `PermanentError`;
  - a versão vem do manifest, depois do nome do arquivo e depois da pasta `depends-X.Y.Z`. Recomenda-se renomear o JAR para `depends-0.9.7.jar`.
- **199 dependency-cruiser:**
  - roda com `npx --yes -p typescript@<v> -p dependency-cruiser@<v> -- dependency-cruiser …`, porque o dependency-cruiser não traz o TypeScript; a versão padrão é 5.9.3;
  - um repositório com `.ts` rastreado em que nenhum foi analisado dá erro;
  - todo tipo `npm*` é excluído;
  - exige Node `^22 || ^24 || >=26`.
- **200–201 grimp:**
  - o worker roda com `python -P`, em pasta temporária fora do checkout, e expõe só os pacotes pedidos, via symlinks;
  - nome de pacote que colide com módulo já carregado dá erro;
  - erro de sintaxe vira mensagem clara;
  - um pacote vence um módulo de mesmo nome;
  - o JSON traz `grimp_version` e `skipped`.
- **202 `Extraction.unresolved`:** conta pares distintos `(origem, especificador)` não resolvidos. No grimp, é o `skipped` do worker. Subcaminhos ESM (`.js`/`.mjs`/`.cjs`) e `index.tsx`/`index.mts` são resolvidos.
