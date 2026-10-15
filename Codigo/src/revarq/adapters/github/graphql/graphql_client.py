"""Cliente GraphQL: executa uma consulta e classifica as falhas."""

from collections.abc import Mapping
from typing import Final

from revarq.adapters.github.http.http_client import HttpClient
from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import ConfigurationError, PermanentError, TransientError

__all__ = ["GraphQLClient"]

_UNAUTHORIZED: Final = 401
_CLIENT_ERROR_FLOOR: Final = 400
_SERVER_ERROR_FLOOR: Final = 500
_SUCCESS_STATUS: Final = 200
_TRANSIENT_TYPES: Final = frozenset({"RATE_LIMITED", "TIMEOUT", "INTERNAL"})


def _check_status(response: HttpResponse) -> None:
    status = response.status
    if status == _UNAUTHORIZED:
        raise ConfigurationError("GitHub rejected the token")
    if status >= _SERVER_ERROR_FLOOR:
        raise TransientError(f"GitHub GraphQL server error (HTTP {status})")
    if status != _SUCCESS_STATUS:
        kind = "client error" if status >= _CLIENT_ERROR_FLOOR else "unexpected status"
        raise PermanentError(f"GitHub GraphQL {kind} (HTTP {status})")


def _error_entries(body: Mapping[str, object]) -> list[Mapping[str, object]]:
    errors = body.get("errors")
    if errors is None:
        return []
    if not isinstance(errors, list) or not all(isinstance(entry, dict) for entry in errors):
        raise PermanentError("GraphQL response has a malformed 'errors' field")
    return errors


def _message(entry: Mapping[str, object]) -> str:
    message = entry.get("message")
    return message if isinstance(message, str) else "<no message>"


def _is_transient(entry: Mapping[str, object], data_is_null: bool) -> bool:
    error_type = entry.get("type")
    if error_type is None:
        # Timeouts de validação do GitHub chegam sem `type`, com `data` nulo.
        return data_is_null and "timeout" in _message(entry).lower()
    return error_type in _TRANSIENT_TYPES


def _raise_for_errors(entries: list[Mapping[str, object]], data_is_null: bool) -> None:
    if not entries:
        return
    messages = "; ".join(_message(entry) for entry in entries)
    if all(_is_transient(entry, data_is_null) for entry in entries):
        raise TransientError(f"GitHub GraphQL transient error: {messages}")
    raise PermanentError(f"GitHub GraphQL error: {messages}")


def _extract_data(body: Mapping[str, object]) -> Mapping[str, object]:
    data = body.get("data")
    if not isinstance(data, dict):
        raise PermanentError("GraphQL response has no 'data' object")
    return data


_NOT_FOUND: Final = "NOT_FOUND"


def _alias_of(entry: Mapping[str, object]) -> str | None:
    path = entry.get("path")
    if isinstance(path, list) and path and isinstance(path[0], str):
        return path[0]
    return None


class GraphQLClient:
    def __init__(self, http: HttpClient, endpoint: str) -> None:
        self._http = http
        self._endpoint = endpoint

    def execute(
        self, query: str, variables: Mapping[str, object], scope: str
    ) -> Mapping[str, object]:
        request = HttpRequest(
            method="POST",
            url=self._endpoint,
            scope=scope,
            json_body={"query": query, "variables": variables},
        )
        response = self._http.send(request)
        _check_status(response)
        body = response.json()
        _raise_for_errors(_error_entries(body), body.get("data") is None)
        return _extract_data(body)

    def execute_by_alias(
        self, query: str, variables: Mapping[str, object], scope: str
    ) -> tuple[Mapping[str, object], dict[str, str]]:
        """Como ``execute``, mas um ``NOT_FOUND`` de um apelido não derruba a consulta toda.

        Devolve os dados e a mensagem de cada apelido não encontrado (o campo vem ``null``);
        qualquer outro erro continua levantando, como em ``execute``.
        """
        request = HttpRequest(
            method="POST",
            url=self._endpoint,
            scope=scope,
            json_body={"query": query, "variables": variables},
        )
        response = self._http.send(request)
        _check_status(response)
        body = response.json()
        missing: dict[str, str] = {}
        others: list[Mapping[str, object]] = []
        for entry in _error_entries(body):
            alias = _alias_of(entry)
            if entry.get("type") == _NOT_FOUND and alias is not None:
                missing[alias] = _message(entry)
            else:
                others.append(entry)
        _raise_for_errors(others, body.get("data") is None)
        return _extract_data(body), missing
