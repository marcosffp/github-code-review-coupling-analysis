# Contêiner opcional do pipeline revarq: Python, git, Java, Node e o Depends.
# Contexto de build: o diretório Codigo/. Veja docs/docker.md.
FROM node:22-slim AS node

FROM python:3.12-slim

ARG DEPENDS_VERSION=0.9.7
ARG DEPENDS_ZIP=depends-0.9.7-package-20221104a.zip
ARG DEPENDS_SHA256=b40eb8773429ac406796db4ea6d55f927a3d2fe25c8a78dedf3631cc9c9b0b25

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl git unzip default-jre-headless \
    && rm -rf /var/lib/apt/lists/*

# Node 22 (e npx) copiados da imagem oficial.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# Depends: release oficial, com o checksum conferido, e o JAR renomeado com a versão.
RUN curl -fsSL -o /tmp/depends.zip \
        "https://github.com/multilang-depends/depends/releases/download/v${DEPENDS_VERSION}/${DEPENDS_ZIP}" \
    && echo "${DEPENDS_SHA256}  /tmp/depends.zip" | sha256sum -c - \
    && mkdir -p /opt/depends \
    && unzip -q -j /tmp/depends.zip "depends-${DEPENDS_VERSION}/depends.jar" -d /tmp/depends \
    && mv /tmp/depends/depends.jar "/opt/depends/depends-${DEPENDS_VERSION}.jar" \
    && rm -rf /tmp/depends.zip /tmp/depends

RUN pip install --no-cache-dir uv==0.12.21

RUN useradd --create-home --uid 1000 revarq \
    && mkdir /app \
    && chown revarq:revarq /app
USER revarq
WORKDIR /app

ENV UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:${PATH}"

COPY --chown=revarq:revarq pyproject.toml uv.lock README.md ./
COPY --chown=revarq:revarq src ./src
RUN uv sync --locked --no-dev

# O revarq.toml e os dados entram por volume (-v). Os comandos revarq-* ficam no PATH.
ENTRYPOINT []
CMD ["bash"]
