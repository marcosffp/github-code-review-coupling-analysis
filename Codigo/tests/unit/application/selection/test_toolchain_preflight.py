import pytest

from revarq.application.selection.toolchain_preflight import check_toolchain
from revarq.domain.errors import ConfigurationError
from revarq.domain.models.language import Language
from revarq.domain.rules.node_support import (
    DEPENDENCY_CRUISER_NODE_RANGES,
    node_major,
    supported_node_range,
)

CRUISER = "18.5.0"


class _Probe:
    def __init__(self, node: str | None, git: str | None = "git version 2.45.0") -> None:
        self._node = node
        self._git = git

    def node_version(self) -> str | None:
        return self._node

    def git_version(self) -> str | None:
        return self._git


def test_the_pinned_dependency_cruiser_range_is_the_published_engines() -> None:
    assert DEPENDENCY_CRUISER_NODE_RANGES[CRUISER].spec == "^22 || ^24 || >=26"
    assert supported_node_range("0.0.0") is None


@pytest.mark.parametrize("version", ["v22.13.0", "v24.0.0", "v26.0.0", "v28.1.2"])
def test_a_supported_node_passes(version: str) -> None:
    check_toolchain(_Probe(version), Language, CRUISER)


@pytest.mark.parametrize("version", ["v25.6.1", "v20.11.1", "v23.0.0", "v18.0.0"])
def test_an_unsupported_node_aborts_with_the_found_version_and_the_range(version: str) -> None:
    with pytest.raises(ConfigurationError) as raised:
        check_toolchain(_Probe(version), Language, CRUISER)

    message = str(raised.value)
    assert version in message
    assert "^22 || ^24 || >=26" in message
    assert "nvm" in message


def test_a_missing_node_aborts_when_typescript_is_in_the_run() -> None:
    with pytest.raises(ConfigurationError, match="node não encontrado"):
        check_toolchain(_Probe(None), [Language.TYPESCRIPT], CRUISER)


def test_python_only_does_not_require_node() -> None:
    check_toolchain(_Probe(None), [Language.PYTHON], CRUISER)
    check_toolchain(_Probe("v25.6.1"), [Language.PYTHON], CRUISER)


def test_a_missing_git_aborts_even_without_typescript() -> None:
    with pytest.raises(ConfigurationError, match="git não encontrado"):
        check_toolchain(_Probe("v24.0.0", git=None), [Language.PYTHON], CRUISER)


def test_an_unknown_dependency_cruiser_version_only_requires_node_to_exist() -> None:
    check_toolchain(_Probe("v25.6.1"), Language, "99.0.0")
    with pytest.raises(ConfigurationError):
        check_toolchain(_Probe(None), Language, "99.0.0")


def test_node_major_rejects_garbage() -> None:
    assert node_major("v22.13.0\n") == 22
    with pytest.raises(ConfigurationError):
        node_major("not a version")
