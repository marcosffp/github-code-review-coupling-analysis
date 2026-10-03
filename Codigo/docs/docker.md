# Docker

O `Codigo/Dockerfile` é opcional. Ele monta uma imagem com Python 3.12, git, um JRE headless, Node 22 (com `npx`), o `uv`, o pacote `revarq` e o Depends v0.9.7. Voltar para o [README](../README.md). A instalação manual das ferramentas está na página de [extratores](extratores.md).

> **O build desta imagem não foi testado.** O Docker CLI está instalado na máquina onde o Dockerfile foi escrito, mas o daemon não estava rodando, então nenhum `docker build` foi executado. Conferimos por fora o que dá: a URL e o tamanho do release do Depends (resposta 200, 44.263.718 bytes), o checksum SHA-256 do arquivo, o caminho do JAR dentro do zip, a existência das tags `python:3.12-slim` e `node:22-slim` e da versão `uv` 0.12.21 no PyPI. A cópia do Node (binário e `node_modules` da imagem oficial) e os nomes dos pacotes `apt` seguem a convenção dessas imagens e não foram verificados. Se o build falhar, o erro estará em uma dessas partes.

## O que a imagem contém

- Base `python:3.12-slim`, com `git`, `curl`, `unzip` e `default-jre-headless` instalados por `apt`.
- Node 22 e `npx`, copiados da imagem `node:22-slim`.
- O Depends v0.9.7, baixado em tempo de build do release oficial (`multilang-depends/depends`, arquivo `depends-0.9.7-package-20221104a.zip`), com o SHA-256 conferido, e o JAR salvo como `/opt/depends/depends-0.9.7.jar`.
- `uv` 0.12.21 e o projeto instalado em `/app/.venv` com `uv sync --locked --no-dev`. Os comandos `revarq-*` ficam no `PATH`.
- Usuário comum `revarq` (uid 1000), `WORKDIR /app` e `ENTRYPOINT` vazio: você escolhe o comando a rodar.

O build baixa o Depends do GitHub e usa a rede do `apt`, do PyPI e das imagens base. O `revarq.toml`, os dados e os tokens **não** entram na imagem.

## Construir

Dentro de `Codigo/`:

```bash
docker build -t revarq .
```

## Configurar

Crie um `revarq.toml` (a partir do `revarq.example.toml`) pensando nos caminhos do contêiner. O arquivo será montado em `/app/revarq.toml`, e `run.data_dir` é relativo a ele. Com `data_dir = "../dados"`, os dados ficam em `/dados`. O JAR do Depends está em um caminho fixo:

```toml
[run]
member = "P1"
data_dir = "../dados"
seed = 42

[extractors]
depends_jar = "/opt/depends/depends-0.9.7.jar"
```

As demais chaves seguem o `revarq.example.toml`.

## Rodar

> **Atenção:** as etapas 1, 2 e 4 consomem o rate limit dos seus tokens e as etapas 3 a 7 clonam repositórios. O pipeline ainda não foi executado contra o GitHub real. Teste antes com `--only`.

Passe os tokens por variável de ambiente (nunca grave em arquivo ou na imagem), monte o `revarq.toml` e uma pasta de dados. `GITHUB_TOKENS` sem valor (`-e GITHUB_TOKENS`) copia o valor do seu ambiente:

```bash
docker run --rm -e GITHUB_TOKENS -v "$PWD/revarq.toml:/app/revarq.toml:ro" -v "$PWD/dados:/dados" revarq revarq-collect-releases --config revarq.toml --only apache__kafka
```

Os arquivos gerados ficam em `./dados` na sua máquina e valem entre execuções, então o checkpoint, o cache de `brutos/` e os clones de `work/` sobrevivem. Em Linux, se a pasta `dados` pertencer a outro usuário que não o uid 1000, acrescente `--user "$(id -u):$(id -g)"` ao comando para que o contêiner consiga gravar nela.

Para um shell dentro do contêiner:

```bash
docker run --rm -it -e GITHUB_TOKENS -v "$PWD/revarq.toml:/app/revarq.toml:ro" -v "$PWD/dados:/dados" revarq
```
