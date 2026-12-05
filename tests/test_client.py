"""Tests for the v2 SecretClient against a mocked vault transport."""

import httpx
import pytest

from webenv.client import SecretClient
from webenv.errors import AuthenticationError, SecretNotFoundError, VaultError

BASE_URL = "https://webenv.test.workers.dev"
TOKEN = "test-token"

# One secret per context, mirroring the worker's CSV-backed store.
STORE = {
    ("homelab", "github-token"): {
        "context": "homelab",
        "key": "github-token",
        "value": "ghp_example",
        "label": "GitHub",
        "update_count": "2",
        "updated_at": "2026-11-01T00:00:00Z",
    },
    ("default", "shared-key"): {
        "context": "default",
        "key": "shared-key",
        "value": "shared-value",
        "label": "",
        "update_count": "0",
        "updated_at": "",
    },
}


def _handler(request: httpx.Request) -> httpx.Response:
    """Simulate the v2 worker: bearer auth, explicit contexts, keys-only lists."""
    if request.headers.get("Authorization") != f"Bearer {TOKEN}":
        return httpx.Response(401, json={"detail": "Unauthorized"})
    parts = [p for p in request.url.path.split("/") if p]
    if parts[:2] != ["v1", "secrets"]:
        return httpx.Response(404, json={"detail": "Not Found"})
    if len(parts) == 3:
        context = parts[2]
        keys = sorted(key for ctx, key in STORE if ctx == context)
        return httpx.Response(200, json={"context": context, "keys": keys, "count": len(keys)})
    if len(parts) == 4:
        record = STORE.get((parts[2], parts[3]))
        if record is None:
            return httpx.Response(404, json={"detail": "Secret not found"})
        return httpx.Response(200, json=record)
    return httpx.Response(404, json={"detail": "Not Found"})


def _client() -> SecretClient:
    """Build a client wired to the mock transport."""
    return SecretClient(
        base_url=BASE_URL,
        token=TOKEN,
        transport=httpx.MockTransport(_handler),
    )


def test_get_named_context():
    with _client() as client:
        secret = client.get("homelab", "github-token")
    assert secret.value == "ghp_example"
    assert secret.context == "homelab"
    assert secret.update_count == 2


def test_get_none_context_is_rejected():
    with _client() as client, pytest.raises(ValueError, match="context is required"):
        client.get(None, "shared-key")  # type: ignore[arg-type]


def test_get_default_context_by_name():
    with _client() as client:
        secret = client.get("default", "shared-key")
    assert secret.context == "default"
    assert secret.value == "shared-value"


def test_get_missing_key_raises_not_found():
    with _client() as client, pytest.raises(SecretNotFoundError) as excinfo:
        client.get("homelab", "nope")
    assert excinfo.value.context == "homelab"
    assert excinfo.value.key == "nope"


def test_get_has_no_default_fallback():
    """A key present only in 'default' must 404 in a named context (v2 rule)."""
    with _client() as client, pytest.raises(SecretNotFoundError):
        client.get("homelab", "shared-key")


def test_bad_token_raises_authentication_error():
    with (
        SecretClient(
            base_url=BASE_URL, token="wrong", transport=httpx.MockTransport(_handler)
        ) as client,
        pytest.raises(AuthenticationError),
    ):
        client.get("homelab", "github-token")


def test_list_returns_keys_only():
    with _client() as client:
        listing = client.list("homelab")
    assert listing.context == "homelab"
    assert listing.keys == ["github-token"]
    assert listing.count == 1


@pytest.mark.parametrize("context", ["", "   "])
def test_context_is_required(context):
    with _client() as client, pytest.raises(ValueError, match="context is required"):
        client.get(context, "shared-key")
    with _client() as client, pytest.raises(ValueError, match="context is required"):
        client.list(context)


def test_list_default_context():
    with _client() as client:
        listing = client.list("default")
    assert listing.context == "default"
    assert listing.keys == ["shared-key"]


def test_list_unknown_context_is_empty():
    with _client() as client:
        listing = client.list("missing")
    assert listing.keys == []
    assert listing.count == 0


def test_connection_error_wrapped():
    def explode(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with (
        SecretClient(
            base_url=BASE_URL, token=TOKEN, transport=httpx.MockTransport(explode)
        ) as client,
        pytest.raises(VaultError) as excinfo,
    ):
        client.get("homelab", "github-token")
    assert excinfo.value.status_code == 0


def test_non_json_error_body_falls_back_to_status():
    def html_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="<html>bad gateway</html>")

    with (
        SecretClient(
            base_url=BASE_URL, token=TOKEN, transport=httpx.MockTransport(html_error)
        ) as client,
        pytest.raises(VaultError) as excinfo,
    ):
        client.get("homelab", "github-token")
    assert excinfo.value.detail == "HTTP 500"


def test_legacy_list_route_is_gone():
    """The old GET /secrets listing route must not be used by the client."""
    seen: list[str] = []

    def spy(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return _handler(request)

    with SecretClient(base_url=BASE_URL, token=TOKEN, transport=httpx.MockTransport(spy)) as client:
        client.list("homelab")
        client.get("default", "shared-key")
    assert seen == ["/v1/secrets/homelab", "/v1/secrets/default/shared-key"]
