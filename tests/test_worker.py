"""Tests for the provider-agnostic webenv Worker."""

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

WORKER_PATH = Path(__file__).resolve().parent.parent / "worker" / "index.py"
TOKEN = "test-token"
CSV_HEADER = "key,value,label,update_count,updated_at"


class FakeResponse:
    def __init__(self, body: str, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.body = body
        self.status = status
        self.headers = headers or {}

    def json(self) -> Any:
        return json.loads(self.body)


class FakeHeaders:
    def __init__(self, values: dict[str, str]) -> None:
        self.values = {key.lower(): value for key, value in values.items()}

    def get(self, name: str, default: str | None = None) -> str | None:
        return self.values.get(name.lower(), default)


class FakeRequest:
    def __init__(
        self,
        url: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.url = url
        self.method = method
        self.headers = FakeHeaders(headers or {})


def _load_worker(monkeypatch: pytest.MonkeyPatch, secrets_dir: Path) -> types.ModuleType:
    fake_workers = types.ModuleType("workers")
    fake_workers.Response = FakeResponse
    fake_workers.WorkerEntrypoint = type("WorkerEntrypoint", (), {})
    monkeypatch.setitem(sys.modules, "workers", fake_workers)
    spec = importlib.util.spec_from_file_location("worker_index", WORKER_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SECRETS_DIR = secrets_dir
    return module


def _call(
    module: types.ModuleType,
    request: FakeRequest,
    token: str | None = TOKEN,
    **extra: Any,
) -> FakeResponse:
    entry = module.Default()
    values = {
        "VAULT_BEARER_TOKEN": token,
        "ALLOWED_ORIGINS": "*",
        "VAULT_ALLOWED_CONTEXTS": "*",
    }
    values.update(extra)
    entry.env = types.SimpleNamespace(**values)
    return asyncio.run(entry.fetch(request))


@pytest.fixture
def worker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "marga.secrets.csv").write_text(
        f"{CSV_HEADER}\nKEY_OPENCODE_GO,secret-value,OpenCode,1,2026-01-01\n",
        encoding="utf-8",
    )
    return _load_worker(monkeypatch, secrets_dir)


def test_health_is_public(worker: types.ModuleType) -> None:
    response = _call(worker, FakeRequest("https://vault/health"), token=None)
    assert response.status == 200
    assert response.json()["status"] == "ok"


def test_secret_requires_authentication(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest("https://vault/v1/secrets/marga/KEY_OPENCODE_GO"),
        token=None,
    )
    assert response.status == 401


def test_context_and_key_lookup(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest(
            "https://vault/v1/secrets/marga/KEY_OPENCODE_GO",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ),
    )
    assert response.status == 200
    assert response.json()["context"] == "marga"
    assert response.json()["value"] == "secret-value"


def test_context_listing_exposes_keys_not_values(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest(
            "https://vault/v1/secrets/marga",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ),
    )
    assert response.status == 200
    assert response.json()["keys"] == ["KEY_OPENCODE_GO"]
    assert "secret-value" not in response.body


def test_context_allowlist_is_enforced(worker: types.ModuleType) -> None:
    response = _call(
        worker,
        FakeRequest(
            "https://vault/v1/secrets/other/KEY_OPENCODE_GO",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ),
        VAULT_ALLOWED_CONTEXTS="marga",
    )
    assert response.status == 403


def test_worker_bindings_are_not_served_as_secrets(worker: types.ModuleType) -> None:
    """Secrets are context + key only; a Worker binding never answers a lookup."""
    for key in ("ONLY_A_BINDING", "VAULT_BEARER_TOKEN"):
        response = _call(
            worker,
            FakeRequest(
                f"https://vault/v1/secrets/marga/{key}",
                headers={"Authorization": f"Bearer {TOKEN}"},
            ),
            ONLY_A_BINDING="binding-secret",
        )
        assert response.status == 404
