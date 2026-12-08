import pytest

from placeholder_bridge.runtime import ensure_local_url


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434",
        "http://LOCALHOST:11434/api/generate",
        "http://127.0.0.1:11434",
        "http://[::1]:11434",
        "https://localhost:8443",
    ],
)
def test_ensure_local_url_accepts_loopback_addresses(url: str) -> None:
    assert ensure_local_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example-eu.invalid",
        "http://localhost.example.invalid:11434",
        "http://127.0.0.1.nip.io:11434",
        "http://localhost@example.invalid",
        "http://example.invalid#@localhost",
        "http://192.168.1.20:11434",
        "http://0.0.0.0:11434",
        "file://localhost/etc/passwd",
        "localhost:11434",
        "",
    ],
)
def test_ensure_local_url_rejects_everything_else(url: str) -> None:
    with pytest.raises(ValueError):
        ensure_local_url(url)
