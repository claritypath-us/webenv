"""Command-line tool for the webenv secret vault (v2 API)."""

import argparse
import base64
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from webenv.client import SecretClient
from webenv.errors import VaultError
from webenv.scaffold import scaffold_worker


def _build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the vault CLI.

    Returns:
        The configured parser with secret retrieval subcommands.
    """
    parser = argparse.ArgumentParser(
        prog="webenv",
        description="Read secrets from the webenv Cloudflare Worker vault",
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("VAULT_URL"),
        help="Vault base URL (default: $VAULT_URL)",
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("VAULT_TOKEN"),
        help="Bearer token for authentication (default: $VAULT_TOKEN)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # get <context>/<key>
    get_cmd = subparsers.add_parser("get", help="Retrieve a secret")
    get_cmd.add_argument(
        "path",
        help="Secret path as context/key (use default/<key> for shared values)",
    )

    # list <context>
    list_cmd = subparsers.add_parser("list", help="List key names in a context")
    list_cmd.add_argument(
        "context",
        help="Context to list",
    )

    # gentoken
    subparsers.add_parser("gentoken", help="Generate a random bearer token")

    # init-worker <directory> [--name NAME]
    init_cmd = subparsers.add_parser(
        "init-worker", help="Scaffold your own vault Worker for Cloudflare"
    )
    init_cmd.add_argument("directory", help="Directory to create (must be empty or absent)")
    init_cmd.add_argument("--name", default="webenv", help="Cloudflare Worker name")

    return parser


def _parse_path(path: str) -> tuple[str, str]:
    """Parse a context/key path.

    Args:
        path: Path in the form "context/key". The context is mandatory.

    Returns:
        Tuple of (context, key).

    Raises:
        SystemExit: If the context or key is missing.
    """
    context, sep, key = path.partition("/")
    if sep and context and key:
        return context, key
    raise SystemExit(
        f"Invalid path '{path}': expected 'context/key' (use 'default/{path}' for a shared value)"
    )


def _make_client(url: str, token: str) -> SecretClient:
    """Create the vault client used by CLI subcommands.

    Args:
        url: Vault base URL.
        token: Bearer token for authentication.

    Returns:
        A configured SecretClient.
    """
    return SecretClient(base_url=url, token=token)


def _run_get(url: str, token: str, path: str) -> int:
    """Retrieve and print a secret value.

    Args:
        url: Vault base URL.
        token: Bearer token for authentication.
        path: Secret path as context/key.

    Returns:
        Process exit code.
    """
    context, key = _parse_path(path)
    try:
        with _make_client(url, token) as client:
            secret = client.get(context, key)
    except VaultError as exc:
        print(f"Error: {exc.status_code} - {exc.detail}", file=sys.stderr)
        return 1
    print(secret.value)
    return 0


def _run_list(url: str, token: str, context: str) -> int:
    """List key names in one context.

    Args:
        url: Vault base URL.
        token: Bearer token for authentication.
        context: Context to list.

    Returns:
        Process exit code.
    """
    try:
        with _make_client(url, token) as client:
            listing = client.list(context)
    except VaultError as exc:
        print(f"Error: {exc.status_code} - {exc.detail}", file=sys.stderr)
        return 1

    if listing.count == 0:
        print(f"No secrets found in context '{listing.context}'")
        return 0

    for key in listing.keys:
        print(f"{listing.context}/{key}")
    print(f"\nTotal: {listing.count} secrets")
    return 0


def _run_gentoken() -> int:
    """Generate a random bearer token.

    Returns:
        Process exit code.
    """
    token = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii").rstrip("=")
    payload = {
        "bearer_token": token,
        "next_steps": [
            "Production: npx wrangler secret put VAULT_BEARER_TOKEN",
            'Local dev: echo "VAULT_BEARER_TOKEN=<token>" > .dev.vars',
            "Set VAULT_TOKEN and VAULT_URL in your environment for CLI access",
            "Store the token in a secret manager or untracked env file; never commit it",
        ],
    }
    print(json.dumps(payload, indent=2))
    return 0


def _run_init_worker(directory: str, name: str) -> int:
    """Scaffold an independent vault Worker project.

    Args:
        directory: Directory to create.
        name: Cloudflare Worker name.

    Returns:
        Process exit code.

    """
    try:
        written = scaffold_worker(Path(directory), name)
    except (ValueError, FileExistsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    for path in written:
        print(path)
    print(f"Next: follow {Path(directory) / 'DEPLOY.md'}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the vault CLI.

    Args:
        argv: Argument list without the program name; defaults to sys.argv.

    Returns:
        Process exit code.
    """
    args = _build_parser().parse_args(argv)

    if args.command == "gentoken":
        return _run_gentoken()
    if args.command == "init-worker":
        return _run_init_worker(args.directory, args.name)

    if not args.url:
        print("Error: --url or $VAULT_URL is required", file=sys.stderr)
        return 1
    if not args.token:
        print("Error: --token or $VAULT_TOKEN is required", file=sys.stderr)
        return 1

    url = args.url.rstrip("/")

    if args.command == "get":
        return _run_get(url, args.token, args.path)
    if args.command == "list":
        return _run_list(url, args.token, args.context)

    raise SystemExit(f"unknown command {args.command!r}")


if __name__ == "__main__":
    sys.exit(main())
