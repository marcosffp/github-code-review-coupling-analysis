"""Cliente HTTP roteirizado: devolve respostas ou levanta exceções na ordem dada."""

import json
from collections import deque
from collections.abc import Iterable, Mapping

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse

__all__ = ["FakeHttpClient", "json_response", "rate_headers"]


class FakeHttpClient:
    def __init__(self, responses: Iterable[HttpResponse | Exception]) -> None:
        self._script: deque[HttpResponse | Exception] = deque(responses)
        self.requests: list[HttpRequest] = []

    def send(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        if not self._script:
            raise AssertionError(f"scripted responses exhausted at request {len(self.requests)}")
        step = self._script.popleft()
        if isinstance(step, Exception):
            raise step
        return step


def json_response(
    body: object, status: int = 200, headers: Mapping[str, str] | None = None
) -> HttpResponse:
    return HttpResponse(status=status, headers=headers or {}, body=json.dumps(body).encode())


def rate_headers(remaining: int, reset_epoch: int) -> dict[str, str]:
    return {"x-ratelimit-remaining": str(remaining), "x-ratelimit-reset": str(reset_epoch)}
