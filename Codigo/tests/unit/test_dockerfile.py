import re
from pathlib import Path

_PROJECT = Path(__file__).resolve().parents[2]
_TOKEN_PATTERNS = (
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"^\s*(?:ENV|ARG)\s+GITHUB_TOKENS?\s*=\s*\S+", re.MULTILINE),
)


def _problems(dockerfile: str) -> list[str]:
    problems: list[str] = []
    if re.search(r"^FROM\s+python:3\.12", dockerfile, re.MULTILINE) is None:
        problems.append("does not use python:3.12")
    if re.search(r"apt-get install[^\n]*(?:\\\n[^\n]*)*\bgit\b", dockerfile) is None:
        problems.append("does not install git")
    if re.search(r"jre|jdk|\bjava\b|depends", dockerfile, re.IGNORECASE) is not None:
        problems.append("installs the removed Java extractor")
    if any(pattern.search(dockerfile) for pattern in _TOKEN_PATTERNS):
        problems.append("contains a token")
    return problems


def test_dockerfile_exists_and_passes_the_static_checks() -> None:
    dockerfile = _PROJECT / "Dockerfile"

    assert dockerfile.is_file()
    assert _problems(dockerfile.read_text(encoding="utf-8")) == []


def test_dockerfile_installs_node_for_the_typescript_extractor() -> None:
    text = (_PROJECT / "Dockerfile").read_text(encoding="utf-8")

    assert "node:22" in text
    assert "npx" in text


def test_dockerfile_copies_the_node_tools_used_by_the_diff_local_extractor() -> None:
    text = (_PROJECT / "Dockerfile").read_text(encoding="utf-8")

    assert re.search(r"^COPY\s+(?:--\S+\s+)*tools\s+\./tools\s*$", text, re.MULTILINE)
    assert (_PROJECT / "tools" / "ts_imports" / "ts_imports.js").is_file()


def test_dockerignore_keeps_config_and_virtualenv_out() -> None:
    lines = (_PROJECT / ".dockerignore").read_text(encoding="utf-8").splitlines()

    assert {"revarq.toml", ".venv"} <= set(lines)


def test_checker_accepts_a_minimal_valid_dockerfile() -> None:
    text = "FROM python:3.12-slim\nRUN apt-get install -y git\n"

    assert _problems(text) == []


def test_checker_reports_each_problem() -> None:
    text = (
        "FROM ubuntu\nRUN apt-get install -y default-jre-headless\nENV GITHUB_TOKENS=abc\n"
        "RUN echo ghp_" + "a" * 30 + "\n"
    )

    assert _problems(text) == [
        "does not use python:3.12",
        "does not install git",
        "installs the removed Java extractor",
        "contains a token",
    ]
