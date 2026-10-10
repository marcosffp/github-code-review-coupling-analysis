import importlib
import pkgutil

import pytest

import revarq.adapters.github.graphql as graphql_package


def _queries() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for module_info in pkgutil.iter_modules(graphql_package.__path__):
        module = importlib.import_module(f"{graphql_package.__name__}.{module_info.name}")
        for name, value in vars(module).items():
            if "QUERY" in name and isinstance(value, str):
                found.append((f"{module_info.name}.{name}", value))
    return found


@pytest.mark.parametrize(("name", "query"), _queries())
def test_query_braces_and_parentheses_are_balanced(name: str, query: str) -> None:
    """A chave a mais só era recusada pela API real: o teste pega isso sem rede."""
    for opening, closing in (("{", "}"), ("(", ")")):
        assert query.count(opening) == query.count(closing), name


def test_the_package_has_queries_to_check() -> None:
    assert len(_queries()) >= 4
