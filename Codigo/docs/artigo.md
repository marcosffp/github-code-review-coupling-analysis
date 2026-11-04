# Artigo (LaTeX) e o comando `paper`

O artigo no template da SBC fica em [`../../Artefatos/artigo/`](../../Artefatos/artigo/). O código (`Codigo/`) só fornece a ferramenta de compilação, para que ninguém precise instalar TeX no sistema.

## Compilar

Dentro de `Codigo/`:

```bash
uv run paper            # gera Artefatos/artigo/main.pdf
uv run paper --check    # só confere/instala o TinyTeX e os pacotes, sem compilar
uv run paper --clean    # apaga o PDF e os arquivos auxiliares
```

`uv sync` instala o grupo de dependências `paper` (PyTinyTeX) por padrão (`default-groups` em `pyproject.toml`).

## O que acontece

1. **Primeira execução:** o PyTinyTeX baixa o TinyTeX (~100 MB) para `~/.pytinytex`, uma vez por usuário. Precisa de internet. Depois disso, as próximas execuções reaproveitam essa instalação.
2. Os pacotes TeX da lista `TL_PACKAGES` (em `scripts/build_paper.py`) são instalados com `tlmgr`. Pacotes que faltarem durante a compilação também são instalados sozinhos.
3. Sequência de compilação: `pdflatex`, `bibtex`, `pdflatex`, `pdflatex`.

O comando `paper` é um lançador fino (`src/revarq/cli/paper.py`) que executa [`scripts/build_paper.py`](../scripts/build_paper.py). Ele exige o checkout do repositório, porque os caminhos são relativos a ele.

## Estrutura de `Artefatos/artigo/`

| Arquivo | O que é |
|---|---|
| `main.tex` | Texto do artigo (esboço; trechos `TODO` pendem de decisão do grupo) |
| `refs.bib` | Referências (BibTeX, estilo `sbc`) |
| `sbc-template.sty`, `sbc.bst`, `caption2.sty` | Arquivos do template SBC, copiados de `__template__/` |
| `__template__/` | Template original, intocado, como referência |

`main.pdf` e os auxiliares (`.aux`, `.bbl`, `.log` etc.) são ignorados pelo git.

## Se algo falhar

- **Sem internet na primeira vez:** o download do TinyTeX falha; rode de novo com rede.
- **`Falha ao compilar`:** abra `Artefatos/artigo/main.log`. Se for pacote faltando, acrescente o nome em `TL_PACKAGES`.
- **Fonte não encontrada (`.tfm`):** costuma faltar o pacote de fontes (por exemplo, `courier` para o Courier do template); acrescente-o em `TL_PACKAGES`.
- **TeX do sistema:** o comando usa só o TinyTeX do PyTinyTeX, e não o TeX instalado no sistema.

Os números do texto vêm de [`../../Artefatos/relatorio_final_rqs.md`](../../Artefatos/relatorio_final_rqs.md) e hoje estão digitados à mão no `main.tex`; se a consolidação mudar, atualize-os.
