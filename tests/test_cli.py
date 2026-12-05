"""Tests for the vault CLI (v2 API) using the mocked worker transport."""

import json

import httpx
import pytest

from test_client import BASE_URL, TOKEN, _handler
from webenv import cli
from webenv.client import SecretClient


@pytest.fixture
def mock_client(monkeypatch):
    """Route CLI-created clients through the mock worker transport."""

    def factory(url: str, token: str) -> SecretClient:
        return SecretClient(base_url=url, token=token, transport=httpx.MockTransport(_handler))

    monkeypatch.setattr(cli, "_make_client", factory)


def run_cli(*argv: str) -> int:
    """Invoke the CLI with explicit credentials."""
    return cli.main(["--url", BASE_URL, "--token", TOKEN, *argv])


def test_get_prints_value(mock_client, capsys):
    assert run_cli("get", "homelab/github-token") == 0
    assert capsys.readouterr().out.strip() == "ghp_example"


def test_get_shared_value_names_default_context(mock_client, capsys):
    assert run_cli("get", "default/shared-key") == 0
    assert capsys.readouterr().out.strip() == "shared-value"


def test_get_without_context_is_rejected(mock_client):
    with pytest.raises(SystemExit, match="context/key"):
        run_cli("get", "shared-key")


def test_get_missing_key_exits_1(mock_client, capsys):
    assert run_cli("get", "homelab/nope") == 1
    assert "404" in capsys.readouterr().err


def test_get_bad_token_exits_1(monkeypatch, capsys):
    def factory(url: str, token: str) -> SecretClient:
        return SecretClient(base_url=url, token=token, transport=httpx.MockTransport(_handler))

    monkeypatch.setattr(cli, "_make_client", factory)
    assert cli.main(["--url", BASE_URL, "--token", "wrong", "get", "homelab/github-token"]) == 1
    assert "401" in capsys.readouterr().err


def test_list_prints_keys_and_count(mock_client, capsys):
    assert run_cli("list", "homelab") == 0
    out = capsys.readouterr().out
    assert "homelab/github-token" in out
    assert "Total: 1 secrets" in out
    assert "ghp_example" not in out


def test_list_requires_context(mock_client):
    with pytest.raises(SystemExit):
        run_cli("list")


def test_list_default_context_by_name(mock_client, capsys):
    assert run_cli("list", "default") == 0
    assert "default/shared-key" in capsys.readouterr().out


def test_list_unknown_context_reports_empty(mock_client, capsys):
    assert run_cli("list", "missing") == 0
    assert "No secrets found" in capsys.readouterr().out


def test_gentoken_emits_json(capsys):
    assert cli.main(["gentoken"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["bearer_token"]) >= 32
    assert payload["next_steps"]


def test_missing_url_exits_1(monkeypatch, capsys):
    monkeypatch.delenv("VAULT_URL", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    assert cli.main(["get", "homelab/github-token"]) == 1
    assert "VAULT_URL" in capsys.readouterr().err


def test_invalid_path_exits():
    with pytest.raises(SystemExit):
        run_cli("get", "homelab/")
