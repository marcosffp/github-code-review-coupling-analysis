"""Carrega o ``tipo_pr.toml`` para a ``PullRequestTypeTable`` (decisão D5)."""

from pathlib import Path

from revarq.config.toml_section import TomlSection
from revarq.domain.errors import ConfigurationError, ContractViolation
from revarq.domain.models.pull_request_type import PullRequestType
from revarq.domain.rules.pull_request_type_table import PullRequestTypeTable

__all__ = ["load_pr_type_table"]

_PREFIXES = "prefixes"
_LABELS = "labels"
_SECTIONS = (_PREFIXES, _LABELS)
_TYPES = tuple(pr_type for pr_type in PullRequestType if pr_type is not PullRequestType.OTHER)


def load_pr_type_table(path: Path) -> PullRequestTypeTable:
    root = TomlSection.load(path)
    try:
        return _build(root)
    except (ConfigurationError, ContractViolation) as error:
        raise ConfigurationError(f"{path}: {error}") from error


def _build(root: TomlSection) -> PullRequestTypeTable:
    _require_known_sections(root)
    return PullRequestTypeTable(
        title_prefixes=_terms(root, _PREFIXES),
        labels=_terms(root, _LABELS),
    )


def _require_known_sections(root: TomlSection) -> None:
    for key in root.key_names():
        if key not in _SECTIONS:
            raise ConfigurationError(f"unknown section {key!r}; expected: {', '.join(_SECTIONS)}")


def _terms(root: TomlSection, name: str) -> dict[PullRequestType, tuple[str, ...]]:
    section = root.section(name)
    terms = {_pr_type(name, key): _entries(section, name, key) for key in section.key_names()}
    _require_unique_terms(name, terms)
    return terms


def _require_unique_terms(name: str, terms: dict[PullRequestType, tuple[str, ...]]) -> None:
    owners: dict[str, PullRequestType] = {}
    for pr_type, entries in terms.items():
        for term in (entry.lower() for entry in entries):
            owner = owners.setdefault(term, pr_type)
            if owner is not pr_type:
                raise ConfigurationError(
                    f"{name}.{pr_type.value}: {term!r} already used by {name}.{owner.value}"
                )
        _require_no_repeats(name, pr_type, entries)


def _require_no_repeats(name: str, pr_type: PullRequestType, entries: tuple[str, ...]) -> None:
    lowered = [entry.lower() for entry in entries]
    for term in lowered:
        if lowered.count(term) > 1:
            raise ConfigurationError(f"{name}.{pr_type.value}: {term!r} is listed more than once")


def _pr_type(section: str, key: str) -> PullRequestType:
    for pr_type in _TYPES:
        if pr_type.value == key:
            return pr_type
    allowed = ", ".join(pr_type.value for pr_type in _TYPES)
    raise ConfigurationError(f"{section}.{key} is not a PR type; expected one of: {allowed}")


def _entries(section: TomlSection, name: str, key: str) -> tuple[str, ...]:
    terms = section.string_list(key)
    if any(not term.strip() for term in terms):
        raise ConfigurationError(f"{name}.{key} entries must not be blank")
    return terms
