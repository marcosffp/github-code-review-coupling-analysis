import importlib
import pkgutil

import pytest

import revarq.adapters.github.graphql as graphql_package
from revarq.adapters.github.graphql.connection_completion import _document
from revarq.adapters.github.graphql.pull_request_query import (
    CONNECTION_NODE_FIELDS,
    THREAD_COMMENT_FIELDS,
)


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


def _completion_documents() -> list[tuple[str, str]]:
    documents = [
        (f"PullRequest.{name}", _document("PullRequest", name, fields))
        for name, fields in CONNECTION_NODE_FIELDS.items()
    ]
    thread = _document("PullRequestReviewThread", "comments", THREAD_COMMENT_FIELDS)
    documents.append(("PullRequestReviewThread.comments", thread))
    return documents


@pytest.mark.parametrize(("name", "query"), _completion_documents())
def test_completion_documents_are_balanced_and_closed(name: str, query: str) -> None:
    """Estes documentos são montados por função, fora do alcance da varredura de constantes."""
    for opening, closing in (("{", "}"), ("(", ")")):
        assert query.count(opening) == query.count(closing), name
    assert query.rstrip().endswith("} } }"), name
