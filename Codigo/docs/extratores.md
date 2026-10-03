# Extratores de dependências

As etapas 3 e 5 usam um extrator por linguagem para obter as dependências entre arquivos (decisão D8): Depends para Java, dependency-cruiser para TypeScript e grimp para Python. Nenhum compila o projeto. Esta página explica como instalar cada um e como o pipeline define o módulo (D2) em cada linguagem. Voltar para o [README](../README.md). Para ter tudo pronto em um contêiner, veja a página do [Docker](docker.md).

> Nada disso foi executado contra repositórios reais ainda. Os extratores foram testados com saídas salvas e comandos simulados.

Você só precisa instalar o que for usar: Java e Depends só para repositórios Java, Node só para TypeScript. O grimp vem junto com `uv sync`. Todos precisam de `git`.

## Java: Depends

1. Instale um Java (um JRE basta). O `depends.Main` do JAR da versão 0.9.7 tem bytecode de Java 8, e conferimos que o JAR abre com `--help` em um Java 25.
2. Baixe o release v0.9.7 em `https://github.com/multilang-depends/depends/releases/tag/v0.9.7`. O release traz vários arquivos `.zip`; conferimos o `depends-0.9.7-package-20221104a.zip`, que contém `depends-0.9.7/depends.jar`.
3. **Renomeie o JAR para incluir a versão:** `depends-0.9.7.jar`. O pipeline descobre a versão do Depends (gravada na coluna `extrator`) pelo `Implementation-Version` do manifesto, depois pelo nome do arquivo e por fim pelo nome da pasta (`depends-<versão>`). O manifesto do JAR 0.9.7 não tem `Implementation-Version`, então o nome do arquivo precisa conter a versão. Sem versão, o comando falha com `cannot determine the Depends version; rename the jar to depends-<version>.jar`.
4. Aponte `extractors.depends_jar` no `revarq.toml` para o JAR (caminho relativo ao arquivo de configuração ou absoluto):

```toml
[extractors]
depends_jar = "../ferramentas/depends/depends-0.9.7.jar"
depends_heap = "4g"
java_executable = "java"
```

Se o arquivo não existe, o comando termina com `extractors.depends_jar not found` e código 2.

O pipeline roda o equivalente a `java -Xmx<depends_heap> -jar <jar> java <pasta> deps -f json -g file -d <temporária>` (granularidade de arquivo, saída JSON) e descarta as arestas com uma ponta fora do repositório. `depends_heap` aceita dígitos seguidos de `m` ou `g`. O plano piloto prevê que repositórios grandes podem precisar de mais memória; aumente `depends_heap` se o Depends falhar por falta dela.

## TypeScript: dependency-cruiser

Requer Node `^22 || ^24 || >=26`, com `npx`. Essa faixa não inclui as versões 23 e 25. O dependency-cruiser **não embute o TypeScript**: sem ele, arquivos `.ts` são ignorados em silêncio. Por isso o pipeline pede ao `npx` as duas ferramentas juntas, nas versões da configuração:

```toml
[extractors]
dependency_cruiser_version = "18.5.0"
typescript_version = "5.9.3"
npx_executable = "npx"
```

O comando executado é `npx --yes -p typescript@5.9.3 -p dependency-cruiser@18.5.0 -- dependency-cruiser --no-config --output-type json --do-not-follow node_modules --exclude "(^|/)node_modules/" --ts-pre-compilation-deps [--ts-config tsconfig.json] .`, dentro do clone. O `tsconfig.json` só é passado se existir na raiz. Não há instalação separada: o `npx` baixa os pacotes do registro npm quando precisa (comportamento do `npx`, não verificado neste ambiente), então a máquina precisa de acesso a ele. O TypeScript fica na série 5.x porque a reescrita nativa (7) não tem a API em JavaScript que o dependency-cruiser usa. Se o extrator não analisar nenhum arquivo TypeScript do repositório, ele falha com `dependency-cruiser analysed no TypeScript files`. Imports entre pacotes do workspace são resolvidos pelo nome do pacote para o arquivo de entrada; os que não puderem ser resolvidos são contados no log como `unresolved imports`.

## Python: grimp

O grimp é uma dependência do próprio projeto (instalada por `uv sync`), usada como biblioteca. Para isolar a memória, o `sys.path` e o tempo limite, o pipeline roda o grimp em um **processo separado** (`python -P -m revarq.adapters.extractors.grimp_worker <raiz> <nome>=<caminho> ...`), com a pasta de trabalho fora do checkout. O worker expõe só os pacotes raiz do repositório (por links simbólicos em uma pasta temporária), então arquivos soltos do repositório não ficam importáveis, e as dependências do projeto analisado **não** precisam estar instaladas. O grimp lê os imports diretos entre módulos dos pacotes. Módulos sem arquivo `.py` (namespaces, extensões nativas) são contados como `unresolved`. Se o nome de um pacote raiz coincidir com um módulo já importável, o extrator falha com `its name clashes with an already importable module`.

## Como o módulo é definido (D2)

Os detectores listam os módulos; depois o pipeline remove os que não têm nenhum arquivo de produção. A página de [etapas](etapas.md) mostra a regra de arquivo de produção.

| Linguagem | Módulo |
|---|---|
| Java | Pasta com arquivo de build (`pom.xml`, `build.gradle` ou `build.gradle.kts`; havendo `settings.gradle` ou `settings.gradle.kts` na raiz, qualquer `*.gradle` ou `*.gradle.kts`) **e** código em `src/main/java`, em qualquer nível. Pastas dentro de `buildSrc` ficam de fora. A raiz do repositório recebe o nome `<root>`. Agregadores sem código não contam. |
| TypeScript | Um módulo por pacote de workspace: `workspaces` do `package.json` (npm/yarn), `pnpm-workspace.yaml` e `lerna.json` (sem `packages`, o padrão `packages/*`). O nome do módulo é o caminho da pasta do pacote. Sem workspace, um único módulo `<root>`. |
| Python | Pacotes raiz são as pastas com `__init__.py` na raiz ou em `src/` (pastas como `tests`, `docs`, `examples` não contam como raiz). Com um único pacote raiz, o módulo é o pacote e cada subpacote direto (nome pontuado, como `pacote.sub`). Com vários, um módulo por pacote raiz. |

Um repositório precisa de pelo menos `criteria.min_modules` (5) módulos de produção para passar no C11. Um repositório com um único módulo não passa.

## Limitações conhecidas

- **Código Python 2.** O grimp interpreta o código-fonte; um arquivo com erro de sintaxe (como código Python 2) faz o worker falhar com `syntax error in <arquivo>`. O repositório então reprova no C12.
- **Repositórios TypeScript sem workspace** viram um único módulo `<root>` e reprovam no C11.
- **Memória do Depends.** Repositórios Java grandes podem estourar a memória padrão. Aumente `extractors.depends_heap`.
- **Os extratores diferem entre linguagens**, então a análise de acoplamento deve ser lida também por linguagem.
- **Tempo limite.** Cada execução de extrator tem `extractors.command_timeout_seconds` (1.800 s no exemplo); estourar vira falha da unidade. O git usa `extractors.clone_timeout_seconds`.
- **Rede.** O `npx` precisa baixar as ferramentas, e o git busca arquivos sob demanda nos clones parciais.

## Testando um repositório à mão

Rode as etapas só para um repositório, depois de ter o `repos_Pn.csv` e as releases:

```bash
uv run revarq-check-repo --config revarq.toml --only apache__kafka
```

```bash
uv run revarq-extract-edges --config revarq.toml --only apache__kafka
```

A etapa 3 já exercita o C11 e o C12 (detector de módulos e extrator no último commit). Veja o resultado em `status`, `n_modulos` e `criterio_reprovado` de `repos_Pn.csv` e os motivos em `logs/execucao_Pn.log`. Para ver as arestas, abra `dados/arestas_Pn.csv` depois da etapa 5. Para rodar uma ferramenta direto no clone, por exemplo o Depends, entre em `work/owner__name` (dentro do `run.data_dir`) e use o caminho completo do JAR:

```bash
java -Xmx4g -jar /caminho/para/depends-0.9.7.jar java . deps -f json -g file -d /tmp/saida-depends
```
