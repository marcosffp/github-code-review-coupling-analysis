# Contêiner opcional do pipeline revarq: Python, git e Node.
# Contexto de build: o diretório Codigo/. Veja docs/docker.md.
FROM node:22-slim AS node

FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates git \
    && rm -rf /var/lib/apt/lists/*

# Node 22 (e npx) copiados da imagem oficial.
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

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
# Ferramenta Node da extração de imports local ao diff (tools/ts_imports).
COPY --chown=revarq:revarq tools ./tools
RUN uv sync --locked --no-dev

# O revarq.toml e os dados entram por volume (-v). Os comandos revarq-* ficam no PATH.
ENTRYPOINT []
CMD ["bash"]
