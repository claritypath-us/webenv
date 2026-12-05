"""Scaffold a self-hosted webenv vault Worker on your own Cloudflare account.

``webenv init-worker <dir>`` writes everything needed to run an independent
vault: the Worker entrypoint shipped with this package, a ``wrangler.toml``,
a ``package.json`` pinning wrangler, a ``.gitignore`` that keeps secret CSVs
out of git, and ``DEPLOY.md`` with the deployment steps. Nothing is shared with
any other deployment: the new Worker has its own name, token and secrets.
"""

from __future__ import annotations

import json
import re
from importlib import resources
from pathlib import Path

CSV_HEADER = "key,value,label,update_count,updated_at\n"
WORKER_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")

WRANGLER_TOML = """name = "{name}"
main = "worker/index.py"
compatibility_date = "2025-11-02"
compatibility_flags = ["python_workers"]

# Every secret is addressed as context + key. One CSV per context is bundled
# with the Worker: worker/secrets/<context>.secrets.csv, and the context named
# "default" is worker/secrets/secrets.csv.
[[rules]]
type = "Text"
globs = ["secrets/*.csv"]
fallthrough = true

# The bearer token is a Worker secret, never a [vars] entry:
#   npx wrangler secret put VAULT_BEARER_TOKEN
# The vault fails closed (every request returns 401) while it is unset.
[vars]
# Comma-separated CORS origin allowlist; "*" allows any origin.
ALLOWED_ORIGINS = "*"
# Comma-separated contexts this deployment serves; "*" serves all.
VAULT_ALLOWED_CONTEXTS = "*"

[observability]
enabled = true
"""

GITIGNORE = """# Secret values: never commit
worker/secrets/*.csv
.dev.vars
# Tooling
node_modules/
.wrangler/
"""

DEPLOY_MD = """# Deploying your own webenv vault ({name})

This Worker is yours alone: its own Cloudflare account, name, token and secrets.

1. Install wrangler: `npm install`
2. Sign in and confirm the account you are deploying to:
   `npx wrangler login`, then `npx wrangler whoami`
3. Create a bearer token: `webenv gentoken`, then store it in the Worker with
   `npx wrangler secret put VAULT_BEARER_TOKEN`
4. Add secrets, one CSV per context, with the header
   `key,value,label,update_count,updated_at`:
   - `worker/secrets/<context>.secrets.csv` for an app's own context
   - `worker/secrets/secrets.csv` is the context named `default`
   The same key may exist in several contexts with different values; callers
   always name the context. The CSVs are gitignored: keep them out of git.
5. Deploy: `npm run deploy`. Wrangler prints the Worker URL.
6. Point clients at it:
   `export VAULT_URL=https://{name}.<your-subdomain>.workers.dev`
   `export VAULT_TOKEN=<the token from step 3>`
   then check with `webenv list default`.

To change secrets, edit the CSVs and run `npm run deploy` again.
"""


def worker_source() -> str:
    """Return the Worker entrypoint shipped with this package.

    Wheels carry it as ``webenv/_worker/index.py``; an editable checkout reads
    the repository's ``worker/index.py`` instead, so there is one source.

    Returns:
        The Python source of the Worker entrypoint.

    Raises:
        FileNotFoundError: If this installation carries no Worker source.

    """
    packaged = resources.files("webenv") / "_worker" / "index.py"
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    repo_copy = Path(__file__).resolve().parents[2] / "worker" / "index.py"
    if repo_copy.is_file():
        return repo_copy.read_text(encoding="utf-8")
    msg = "webenv Worker source not found in this installation"
    raise FileNotFoundError(msg)


def scaffold_worker(target: Path, name: str = "webenv") -> list[Path]:
    """Write a deployable, independent webenv Worker project.

    Args:
        target: Directory to create. It must not exist or must be empty.
        name: Cloudflare Worker name: lowercase letters, digits and hyphens.

    Returns:
        Paths of the files written, in creation order.

    Raises:
        ValueError: If ``name`` is not a valid Worker name.
        FileExistsError: If ``target`` exists and is not empty.

    """
    if not WORKER_NAME.match(name):
        msg = f"Invalid Worker name {name!r}: use lowercase letters, digits and hyphens"
        raise ValueError(msg)
    target = Path(target)
    if target.exists() and any(target.iterdir()):
        msg = f"{target} is not empty"
        raise FileExistsError(msg)
    package_json = {
        "name": name,
        "private": True,
        "scripts": {"deploy": "wrangler deploy", "dev": "wrangler dev"},
        "devDependencies": {"wrangler": "^4.0.0"},
    }
    files = {
        "wrangler.toml": WRANGLER_TOML.replace("{name}", name),
        "package.json": json.dumps(package_json, indent=2) + "\n",
        ".gitignore": GITIGNORE,
        "DEPLOY.md": DEPLOY_MD.replace("{name}", name),
        "worker/index.py": worker_source(),
        "worker/secrets/secrets.csv": CSV_HEADER,
    }
    written: list[Path] = []
    for relative, text in files.items():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written
