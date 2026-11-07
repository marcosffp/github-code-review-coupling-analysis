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
| `main.tex` | Texto do artigo (Introdução, Trabalhos Relacionados, Metodologia, Resultados, Discussão e Conclusão). As três figuras (metodologia, desenho temporal e estimativas da RQ3/RQ4) são desenhadas em TikZ no próprio arquivo. O `TODO` restante é o nome completo e a matrícula do Guilherme Vieira no bloco de autores |
| `refs.bib` | Referências (BibTeX, estilo `sbc`); as citadas foram conferidas no Crossref |
| `figures/metodologia.png` | Figura antiga da metodologia, substituída pela Figura 1 em TikZ e não mais usada no texto |
| `sbc-template.sty`, `sbc.bst`, `caption2.sty` | Arquivos do template SBC, copiados de `__template__/` |
| `__template__/` | Template original, intocado, como referência |

`main.pdf` e os auxiliares (`.aux`, `.bbl`, `.log` etc.) são ignorados pelo git.

## Se algo falhar

- **Sem internet na primeira vez:** o download do TinyTeX falha; rode de novo com rede.
- **`Falha ao compilar`:** abra `Artefatos/artigo/main.log`. Se for pacote faltando, acrescente o nome em `TL_PACKAGES`.
- **Fonte não encontrada (`.tfm`):** costuma faltar o pacote de fontes (por exemplo, `courier` para o Courier do template); acrescente-o em `TL_PACKAGES`.
- **TeX do sistema:** o comando usa só o TinyTeX do PyTinyTeX, e não o TeX instalado no sistema.

Os números do texto vêm de [`../../Artefatos/relatorio_final_rqs.md`](../../Artefatos/relatorio_final_rqs.md) e de [`../../Artefatos/resultados_normalidade/`](../../Artefatos/resultados_normalidade/) e hoje estão digitados à mão no `main.tex` (inclusive nas figuras); se a consolidação mudar, atualize-os.

O limite da disciplina é de 15 páginas de texto, sem contar as referências. Depois de editar, confira no PDF que a Conclusão ainda termina até a página 15 (as Referências podem começar na página 16). Hoje sobram só algumas linhas na página 15.
