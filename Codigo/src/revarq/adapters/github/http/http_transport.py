"""Transporte HTTP: o único ponto do pipeline que fala com a rede."""

import httpx

from revarq.adapters.github.http.http_types import HttpRequest, HttpResponse
from revarq.domain.errors import NetworkUnreachable, TransientError

__all__ = ["HttpTransport"]


class HttpTransport:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def send(self, request: HttpRequest) -> HttpResponse:
        try:
            response = self._client.request(
                request.method,
                request.url,
                headers=dict(request.headers),
                json=None if request.json_body is None else dict(request.json_body),
            )
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.NetworkError) as error:
            raise NetworkUnreachable(
                f"{type(error).__name__} while calling {request.url}"
            ) from error
        except (httpx.TimeoutException, httpx.TransportError) as error:
            raise TransientError(f"{type(error).__name__} while calling {request.url}") from error
        return HttpResponse(
            status=response.status_code,
            headers=dict(response.headers),
            body=response.content,
        )
