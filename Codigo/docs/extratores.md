# Extratores de dependências

As etapas 3 e 5 usam um extrator por linguagem para obter as dependências entre arquivos (decisão D8): dependency-cruiser para TypeScript e grimp para Python. Nenhum compila o projeto. Esta página explica como instalar cada um e como o pipeline define o módulo (D2) em cada linguagem. Voltar para o [README](../README.md). Para ter tudo pronto em um contêiner, veja a página do [Docker](docker.md).

> Os extratores rodaram sobre repositórios reais no piloto. Neste ambiente de desenvolvimento eles foram testados só com saídas salvas e comandos simulados, e o Plano 9 não os alterou (exceto por remover o Java). As mudanças de extração do protocolo novo chegam em partes no Plano 10: a [extração local ao diff](#extração-local-ao-diff) (componente pronto, ainda sem etapa na linha de comando) já existe; módulo congelado, razão de imports não resolvidos e extração por snapshot ainda não.

Você só precisa instalar o que for usar: Node só para TypeScript. O grimp vem junto com `uv sync`. Todos precisam de `git`.

O Java está fora do escopo do estudo (protocolo L15/D1): o pipeline cobre só Python e TypeScript e recusa dados e configuração que o mencionem.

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
| TypeScript | Um módulo por pacote de workspace: `workspaces` do `package.json` (npm/yarn), `pnpm-workspace.yaml` e `lerna.json` (sem `packages`, o padrão `packages/*`). O nome do módulo é o caminho da pasta do pacote. Sem workspace, um único módulo `<root>`. |
| Python | Pacotes raiz são as pastas com `__init__.py` na raiz ou em `src/` (pastas como `tests`, `docs`, `examples` não contam como raiz). Com um único pacote raiz, o módulo é o pacote e cada subpacote direto (nome pontuado, como `pacote.sub`). Com vários, um módulo por pacote raiz. |

Um repositório precisa de pelo menos `criteria.min_modules` (5) módulos de produção para passar no C11. Um repositório com um único módulo não passa.

## Extração local ao diff

Para as respostas de acoplamento por PR (protocolo 7.9) não se extrai o repositório inteiro: o componente `GitDiffImportExtractor` (porta `ports/diff_import_extractor.py`) recebe o clone, um commit e a lista de arquivos alterados e devolve só as **arestas de saída** desses arquivos, resolvidas contra a árvore do commit (`git ls-tree -r`), sem `checkout`. O pedido pode trazer vários commits (pai e merge) e eles são lidos num lote só.

- **Python:** `ast` do próprio Python (imports dentro de funções, `try` e `if TYPE_CHECKING` contam), pacotes raiz pelas mesmas regras do extrator completo, relativos resolvidos pela árvore e `from pkg import sub` como módulo quando `pkg/sub.py` existe (senão, aresta para `pkg`), como no grimp.
- **TypeScript:** a ferramenta `tools/ts_imports/ts_imports.js` usa `ts.preProcessFile` do TypeScript fixado (`[extractors] typescript_version`, via `npx --yes -p typescript@5.9.3 -- node ...`, a mesma forma do dependency-cruiser) e lista, de muitos arquivos numa chamada só, os especificadores de `import`, `import type`, `export ... from`, `require` e `import()` com texto literal. A **resolução é em Python** (`domain/rules/ts_import_resolver.py`, `TsImportResolver`), sem Node e sem `node_modules`: caminhos relativos (extensão omitida, `.js` para `.ts`, `index`), `paths` e `baseUrl` do `tsconfig.json` mais próximo de cada arquivo (com `extends`), pacotes do workspace pelo nome do `package.json` e `exports`, e `#alias` do campo `imports`. A mesma classe serve à extração por snapshot, para as duas extrações concordarem.
- **Não resolvidos:** nunca viram erro. Cada arquivo traz a lista `Unresolved(tipo, exemplo)` com tipo `workspace`, `alias` ou `externo`. Pacotes npm, módulos embutidos do Node e ativos que não são código (`.json`, `.css`) não geram aresta. O tipo `externo` inclui os pacotes npm legítimos, então quem calcula a razão de extratibilidade precisa decidir se o conta.
- **Leitura dos blobs em clone parcial:** um `git cat-file --batch` comum busca cada blob ausente separadamente (medido num repositório local: 12 blobs, 12 conexões `upload-pack`). O leitor pergunta primeiro o que falta (`cat-file --batch-check --no-lazy-fetch`), busca tudo de uma vez com `git fetch origin <id> <id> ...` (uma conexão por lote de 256 ids; medido: 1) e então lê com um único `cat-file --batch`. Se o servidor recusar a busca por id, cai para a busca sob demanda, uma por blob. O portão de concorrência e a repetição (`NetworkGate`, o mesmo do `ResilientCheckout`) e o ambiente do git que ignora o `gitconfig` do usuário valem para todo `fetch`. Latência e comportamento do GitHub real **não** foram medidos, porque só havia remotos locais.
- **Limites:** blobs maiores que 2 MiB viram `error` do arquivo (o blob ainda é baixado para saber o tamanho); só o `tsconfig.json` mais próximo conta, sem seguir `references`; `extends` para pacote npm é ignorado; todo `package.json` com `name` fora da raiz e de `node_modules` é tratado como pacote do workspace; arquivos que não são Python nem TypeScript/JavaScript ficam fora do resultado.

## Extração por snapshot

A etapa `extract-snapshot-edges` usa as mesmas ferramentas (grimp e dependency-cruiser) sobre o código inteiro de cada snapshot, e acrescenta o registro dos imports não resolvidos. No TypeScript, a ferramenta roda uma vez com o `tsconfig.json` da raiz (ela não aceita um por pacote) e o que ela não resolve é resolvido de novo pelo `TsImportResolver`; veja `etapas.md`.

## Limitações conhecidas

- **Código Python 2.** O grimp interpreta o código-fonte; um arquivo com erro de sintaxe (como código Python 2) faz o worker falhar com `syntax error in <arquivo>`. O repositório então reprova no C12.
- **Repositórios TypeScript sem workspace** viram um único módulo `<root>` e reprovam no C11.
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

A etapa 3 já exercita o C11 e o C12 (detector de módulos e extrator no último commit). Veja o resultado em `status`, `n_modulos` e `criterio_reprovado` de `repos_Pn.csv` e os motivos em `logs/execucao_Pn.log`. Para ver as arestas, abra `dados/arestas_Pn.csv` depois da etapa 5. Para rodar uma ferramenta direto no clone, por exemplo o dependency-cruiser, entre em `work/owner__name` (dentro do `run.data_dir`) e rode:

```bash
npx --yes -p typescript@5.9.3 -p dependency-cruiser@18.5.0 -- dependency-cruiser --no-config --output-type json .
```
