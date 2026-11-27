"""Small, provider-agnostic online secret vault for Cloudflare Workers.

The vault has one responsibility: authenticate a caller and return a value
identified by ``context`` and ``key``. Applications such as marga own all
provider and routing configuration.
"""

from __future__ import annotations

import csv
import hmac
import json
from pathlib import Path
from urllib.parse import urlparse

from workers import Response, WorkerEntrypoint

SECRETS_DIR = Path(__file__).parent / "secrets"
DEFAULT_CONTEXT = "default"
DEFAULT_CSV = "secrets.csv"
CONTEXT_SUFFIX = ".secrets.csv"
VERSION = "2.0.0"


def _context_path(context: str) -> Path:
    filename = DEFAULT_CSV if context == DEFAULT_CONTEXT else f"{context}{CONTEXT_SUFFIX}"
    return SECRETS_DIR / filename


def _load_context(context: str) -> dict[str, dict[str, str]]:
    path = _context_path(context)
    if not path.is_file():
        return {}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return {
                key: {
                    "context": context,
                    "key": key,
                    "value": row.get("value", ""),
                    "label": row.get("label", ""),
                    "update_count": row.get("update_count", "0"),
                    "updated_at": row.get("updated_at", ""),
                }
                for row in csv.DictReader(handle)
                if (key := (row.get("key") or "").strip())
            }
    except (OSError, csv.Error, UnicodeDecodeError):
        return {}


def _secret(env: object, context: str, key: str) -> dict[str, str] | None:
    # Worker secrets are useful for bootstrap credentials and small deployments.
    # CSV/KV-backed values remain context-aware; direct bindings are global.
    direct = getattr(env, key, None)
    if isinstance(direct, str) and direct:
        return {
            "context": context,
            "key": key,
            "value": direct,
            "label": "",
            "update_count": "0",
            "updated_at": "",
        }
    record = _load_context(context).get(key)
    if record and record["value"]:
        return record
    return None


def _json(body: object, status: int = 200, headers: dict[str, str] | None = None) -> Response:
    merged = {"Content-Type": "application/json", **(headers or {})}
    return Response(json.dumps(body), status=status, headers=merged)


def _cors(env: object, origin: str | None) -> dict[str, str]:
    configured = str(getattr(env, "ALLOWED_ORIGINS", "*") or "*")
    if configured == "*":
        allowed = "*"
    elif origin and origin in {part.strip() for part in configured.split(",")}:
        allowed = origin
    else:
        allowed = ""
    return {"Access-Control-Allow-Origin": allowed, "Vary": "Origin"}


class Default(WorkerEntrypoint):
    """Cloudflare Worker entry point for the webenv vault."""

    async def fetch(self, request):
        """Authenticate and serve one health or secret lookup request."""
        parsed = urlparse(str(request.url))
        method = str(request.method).upper()
        cors = _cors(self.env, request.headers.get("Origin"))

        if method == "OPTIONS":
            return Response(
                None,
                status=204,
                headers={
                    **cors,
                    "Access-Control-Allow-Methods": "GET, OPTIONS",
                    "Access-Control-Allow-Headers": "Authorization, Content-Type",
                },
            )
        if method == "GET" and parsed.path == "/health":
            return _json({"status": "ok", "version": VERSION}, headers=cors)
        if method != "GET":
            return _json({"detail": "Not Found"}, status=404, headers=cors)

        segments = [part for part in parsed.path.split("/") if part]
        if segments[:1] != ["secrets"] and segments[:2] != ["v1", "secrets"]:
            return _json({"detail": "Not Found"}, status=404, headers=cors)
        if not self._authorized(request):
            return _json({"detail": "Unauthorized"}, status=401, headers=cors)

        offset = 1 if segments[0] == "secrets" else 2
        if len(segments) <= offset:
            return _json({"detail": "Context is required"}, status=400, headers=cors)
        context = segments[offset]
        allowed = str(getattr(self.env, "VAULT_ALLOWED_CONTEXTS", "*") or "*")
        if allowed != "*" and context not in {part.strip() for part in allowed.split(",")}:
            return _json({"detail": "Context is not authorized"}, status=403, headers=cors)

        if len(segments) == offset + 1:
            records = _load_context(context)
            return _json(
                {"context": context, "keys": sorted(records), "count": len(records)},
                headers=cors,
            )
        if len(segments) != offset + 2:
            return _json({"detail": "Not Found"}, status=404, headers=cors)
        record = _secret(self.env, context, segments[offset + 1])
        if record is None:
            return _json({"detail": "Secret not found"}, status=404, headers=cors)
        return _json(record, headers=cors)

    def _authorized(self, request) -> bool:
        token = getattr(self.env, "VAULT_BEARER_TOKEN", "")
        supplied = request.headers.get("Authorization", "")
        return bool(token) and hmac.compare_digest(str(supplied), f"Bearer {token}")
