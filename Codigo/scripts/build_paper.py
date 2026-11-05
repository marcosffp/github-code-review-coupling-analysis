"""Compila o artigo (Artefatos/artigo/main.tex) com o TinyTeX baixado pelo PyTinyTeX.

Uso (dentro de ``Codigo/``)::

    uv run paper                 # baixa o TinyTeX se preciso e gera main.pdf
    uv run paper --clean         # apaga os arquivos auxiliares e o PDF
    uv run paper --check         # só confere o ambiente, sem compilar

Ninguém precisa instalar TeX no sistema: o TinyTeX fica em ``~/.TinyTeX`` (uma vez por
usuário) e os pacotes que faltarem são instalados com ``tlmgr``. A sequência de compilação é
``pdflatex`` -> ``bibtex`` -> ``pdflatex`` -> ``pdflatex``, que resolve citações e referências.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PAPER_DIR = REPO_ROOT / "Artefatos" / "artigo"
MAIN_TEX = PAPER_DIR / "main.tex"
# Pacotes que o template SBC e o artigo usam. Os que faltarem durante a compilação também são
# instalados sozinhos (auto_install); esta lista só evita falhas em fontes e hifenização, que o
# pdflatex não reporta como "pacote faltando".
TL_PACKAGES = (
    "babel",
    "babel-portuges",
    "hyphen-portuguese",
    "booktabs",
    "caption",
    "courier",
    "float",
    "geometry",
    "graphics",
    "grfext",
    "helvetic",
    "microtype",
    "pgf",  # TikZ: as figuras do artigo são desenhadas no próprio main.tex
    "psnfss",
    "titlesec",
    "times",
    "tools",  # tabularx
    "url",
)
AUX_SUFFIXES = (".aux", ".bbl", ".blg", ".log", ".out", ".toc", ".lof", ".lot", ".pdf")
EXTRA_JUNK = ("missfont.log",)
LOG = logging.getLogger("paper")


def _import_pytinytex():
    try:
        import pytinytex  # noqa: PLC0415
    except ImportError:
        sys.exit(
            "pytinytex não está instalado. Rode `uv sync` dentro de Codigo/ "
            "(o grupo de dependências `paper` é instalado por padrão)."
        )
    return pytinytex


def ensure_tinytex(pytinytex) -> None:
    """Garante o TinyTeX instalado (baixa na primeira vez)."""
    try:
        pytinytex.ensure_tinytex_installed()
    except RuntimeError:
        LOG.info("TinyTeX não encontrado; baixando (só na primeira vez, ~100 MB)...")
        pytinytex.download_tinytex(variation=1)
        pytinytex.ensure_tinytex_installed()
    LOG.info("TinyTeX: %s", pytinytex.get_tinytex_path())


def ensure_packages(pytinytex) -> None:
    installed = {p["name"] for p in pytinytex.list_installed() if p.get("installed")}
    missing = [p for p in TL_PACKAGES if p not in installed]
    for name in missing:
        LOG.info("instalando pacote TeX: %s", name)
        try:
            pytinytex.install(name)
        except RuntimeError as exc:  # pacote opcional pode não existir com esse nome
            LOG.warning("não foi possível instalar %s: %s", name, exc)


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=PAPER_DIR,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )


def compile_paper(pytinytex) -> Path:
    """pdflatex -> bibtex -> pdflatex x2. Devolve o caminho do PDF."""
    first = pytinytex.compile(MAIN_TEX, auto_install=True, num_runs=1)
    if not first.success and not (PAPER_DIR / "main.aux").exists():
        _fail(first)
    bib = _run(["bibtex", "main"])
    if bib.returncode != 0:
        LOG.warning("bibtex retornou %s:\n%s", bib.returncode, bib.stdout)
    final = pytinytex.compile(MAIN_TEX, auto_install=True, num_runs=2)
    if not final.success:
        _fail(final)
    for warning in final.warnings:
        LOG.warning("%s", warning)
    return PAPER_DIR / "main.pdf"


def _fail(result) -> None:
    for err in result.errors:
        LOG.error("%s", err)
    sys.exit(f"Falha ao compilar. Veja {result.log_path}")


def clean() -> None:
    for suffix in AUX_SUFFIXES:
        for f in PAPER_DIR.glob(f"main{suffix}"):
            f.unlink()
            LOG.info("removido %s", f.name)
    for name in EXTRA_JUNK:
        (PAPER_DIR / name).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="paper", description=__doc__.split("\n")[0])
    parser.add_argument("--clean", action="store_true", help="apaga auxiliares e o PDF")
    parser.add_argument("--check", action="store_true", help="só confere o ambiente")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if args.clean:
        clean()
        return 0
    if not MAIN_TEX.is_file():
        sys.exit(f"{MAIN_TEX} não existe.")

    pytinytex = _import_pytinytex()
    ensure_tinytex(pytinytex)
    ensure_packages(pytinytex)
    if args.check:
        LOG.info("ambiente ok")
        return 0
    pdf = compile_paper(pytinytex)
    LOG.info("PDF gerado: %s", pdf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
