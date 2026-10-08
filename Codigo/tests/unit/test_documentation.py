import re
import tomllib
from pathlib import Path

_PROJECT = Path(__file__).resolve().parents[2]
_FENCE = re.compile(r"^(```|~~~).*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE = re.compile(r"`[^`\n]*`")
_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)", re.IGNORECASE)


def _documents(project: Path) -> list[Path]:
    return [project / "README.md", *sorted((project / "docs").glob("*.md"))]


def _relative_targets(markdown: str) -> list[str]:
    text = _INLINE_CODE.sub("", _FENCE.sub("", markdown))
    targets = (match.group(1).split("#", 1)[0] for match in _LINK.finditer(text))
    return [target for target in targets if target and not _EXTERNAL.match(target)]


def _broken_links(project: Path) -> list[str]:
    broken: list[str] = []
    for document in _documents(project):
        for target in _relative_targets(document.read_text(encoding="utf-8")):
            if not (document.parent / target).exists():
                broken.append(f"{document.relative_to(project)} -> {target}")
    return broken


def _all_text(project: Path) -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in _documents(project))


def _missing_scripts(project: Path) -> list[str]:
    with (project / "pyproject.toml").open("rb") as handle:
        scripts = tomllib.load(handle)["project"]["scripts"]
    text = "\n".join(
        (project / "docs" / name).read_text(encoding="utf-8")
        for name in ("etapas.md", "analise.md")
    )
    return [
        name
        for name in scripts
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text) is None
    ]


def _missing_sections(project: Path) -> list[str]:
    with (project / "revarq.example.toml").open("rb") as handle:
        sections = list(tomllib.load(handle))
    text = _all_text(project)
    return [name for name in sections if f"[{name}]" not in text]


def test_relative_links_point_to_existing_files() -> None:
    assert _broken_links(_PROJECT) == []


def test_every_project_script_is_documented() -> None:
    assert _missing_scripts(_PROJECT) == []


def test_every_example_config_section_is_documented() -> None:
    assert _missing_sections(_PROJECT) == []


def test_documents_include_readme_and_pages() -> None:
    names = {path.name for path in _documents(_PROJECT)}

    assert {"README.md", "etapas.md", "analise.md"} <= names


def test_collection_changes_page_is_linked_and_names_the_export_command() -> None:
    page = _PROJECT / "docs" / "mudancas_da_coleta.md"
    readme = (_PROJECT / "README.md").read_text(encoding="utf-8")

    assert page.exists()
    assert "docs/mudancas_da_coleta.md" in readme
    assert "revarq-export-csv" in page.read_text(encoding="utf-8")


def test_link_checker_reports_a_broken_link(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text(
        "[ok](docs/a.md) [quebrado](docs/ausente.md) [web](https://example.com/x)\n"
        "[ancora](#topo) `[codigo](nada.md)`\n```\n[bloco](nada.md)\n```\n",
        encoding="utf-8",
    )
    (tmp_path / "docs" / "a.md").write_text("[volta](../README.md#x)\n", encoding="utf-8")

    assert _broken_links(tmp_path) == ["README.md -> docs/ausente.md"]


def test_script_checker_reports_a_missing_script(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project.scripts]\nrevarq-a = "x:y"\nrevarq-b = "x:z"\n', encoding="utf-8"
    )
    (tmp_path / "docs" / "etapas.md").write_text(
        "use revarq-a-extra e revarq-a\n", encoding="utf-8"
    )
    (tmp_path / "docs" / "analise.md").write_text("nada\n", encoding="utf-8")

    assert _missing_scripts(tmp_path) == ["revarq-b"]


def test_section_checker_reports_a_missing_section(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "revarq.example.toml").write_text("[run]\nx = 1\n[extra]\ny = 2\n", "utf-8")
    (tmp_path / "README.md").write_text("seção `[run]` apenas\n", encoding="utf-8")

    assert _missing_sections(tmp_path) == ["extra"]
