import httpx


def test_httpx_is_importable() -> None:
    assert hasattr(httpx, "MockTransport")
