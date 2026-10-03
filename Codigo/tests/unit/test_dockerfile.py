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
    if "depends-${DEPENDS_VERSION}.jar" not in dockerfile and "depends-0.9.7.jar" not in dockerfile:
        problems.append("does not name the jar depends-0.9.7.jar")
    if any(pattern.search(dockerfile) for pattern in _TOKEN_PATTERNS):
        problems.append("contains a token")
    return problems


def test_dockerfile_exists_and_passes_the_static_checks() -> None:
    dockerfile = _PROJECT / "Dockerfile"

    assert dockerfile.is_file()
    assert _problems(dockerfile.read_text(encoding="utf-8")) == []


def test_dockerfile_pins_the_depends_version_to_0_9_7() -> None:
    text = (_PROJECT / "Dockerfile").read_text(encoding="utf-8")

    assert "ARG DEPENDS_VERSION=0.9.7" in text


def test_dockerignore_keeps_config_and_virtualenv_out() -> None:
    lines = (_PROJECT / ".dockerignore").read_text(encoding="utf-8").splitlines()

    assert {"revarq.toml", ".venv"} <= set(lines)


def test_checker_accepts_a_minimal_valid_dockerfile() -> None:
    text = (
        "FROM python:3.12-slim\n"
        "RUN apt-get install -y git\n"
        "RUN mv a /opt/depends/depends-0.9.7.jar\n"
    )

    assert _problems(text) == []


def test_checker_reports_each_problem() -> None:
    text = "FROM ubuntu\nENV GITHUB_TOKENS=abc\nRUN echo ghp_" + "a" * 30 + "\n"

    assert _problems(text) == [
        "does not use python:3.12",
        "does not install git",
        "does not name the jar depends-0.9.7.jar",
        "contains a token",
    ]
