"""Tests for scaffolding a self-hosted vault Worker."""

import tomllib
from pathlib import Path

import pytest

from webenv import cli
from webenv.scaffold import CSV_HEADER, scaffold_worker, worker_source


def test_scaffold_writes_independent_project(tmp_path: Path) -> None:
    target = tmp_path / "my-vault"
    written = scaffold_worker(target, "acme-vault")
    names = {p.relative_to(target).as_posix() for p in written}
    assert names == {
        "wrangler.toml",
        "package.json",
        ".gitignore",
        "DEPLOY.md",
        "worker/index.py",
        "worker/secrets/secrets.csv",
    }
    config = tomllib.loads((target / "wrangler.toml").read_text())
    assert config["name"] == "acme-vault"
    assert config["main"] == "worker/index.py"
    assert "VAULT_BEARER_TOKEN" not in config.get("vars", {})
    assert (target / "worker/index.py").read_text() == worker_source()
    assert (target / "worker/secrets/secrets.csv").read_text() == CSV_HEADER
    assert "worker/secrets/*.csv" in (target / ".gitignore").read_text()


def test_scaffold_refuses_non_empty_directory(tmp_path: Path) -> None:
    (tmp_path / "existing.txt").write_text("x")
    with pytest.raises(FileExistsError):
        scaffold_worker(tmp_path, "acme")


@pytest.mark.parametrize("name", ["Has_Caps", "", "-lead", "a" * 64])
def test_scaffold_rejects_bad_names(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="Invalid Worker name"):
        scaffold_worker(tmp_path / "x", name)


def test_cli_init_worker(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["init-worker", str(tmp_path / "v"), "--name", "team-vault"]) == 0
    assert "DEPLOY.md" in capsys.readouterr().out
    assert cli.main(["init-worker", str(tmp_path / "v")]) == 1
