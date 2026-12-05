"""HTTP client for the read-only webenv vault (v2 API).

The v2 API requires an explicit context on every request. Listings return key
names only; values are fetched one key at a time. Every secret is addressed
as context + key, so the same key name can hold different values in different
contexts. Callers always name the context; there is no implicit default and no
fallback between contexts (shared values live in the context named ``default``).
"""

from typing import Self

import httpx

from webenv.errors import AuthenticationError, SecretNotFoundError, VaultError
from webenv.models import Secret, SecretList

# HTTP status codes
HTTP_UNAUTHORIZED = 401
HTTP_NOT_FOUND = 404

# v2 API route prefix
API_PREFIX = "/v1/secrets"


def _require_context(context: str) -> str:
    """Validate that a context was supplied.

    Args:
        context: Context name given by the caller.

    Returns:
        The context with surrounding whitespace removed.

    Raises:
        ValueError: If the context is missing or blank. Every secret is
            addressed as context + key; use ``"default"`` for shared values.
    """
    if not isinstance(context, str) or not context.strip():
        raise ValueError(
            "A context is required: every secret is addressed as context + key "
            "(use 'default' for shared values)."
        )
    return context.strip()


class SecretClient:
    """Read-only synchronous HTTP client for the vault.

    This client provides a Python interface to the webenv vault API, using
    bearer token authentication for all requests. The vault is read-only:
    it only exposes ``get()`` and ``list()``.

    Example:
        >>> client = SecretClient(
        ...     base_url="https://webenv.example.workers.dev",
        ...     token="your-bearer-token",
        ... )
        >>> secret = client.get("homelab", "github-token")
        >>> print(secret.value)
        ghp_...
        >>> listing = client.list("homelab")
        >>> for key in listing.keys:
        ...     print(f"{listing.context}/{key}")

    Attributes:
        base_url: Base URL of the deployed vault Worker.
        timeout: Request timeout in seconds.
    """

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Create a vault client with bearer token authentication.

        Args:
            base_url: Base URL of the vault (e.g., "https://webenv.workers.dev").
            token: Bearer token for authentication.
            timeout: HTTP request timeout in seconds (default: 10.0).
            transport: Optional httpx transport, primarily for testing with
                ``httpx.MockTransport``. Defaults to normal HTTP transport.
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._token = token
        self._client = httpx.Client(timeout=timeout, transport=transport)

    def __enter__(self) -> Self:
        """Support context manager protocol."""
        return self

    def __exit__(self, *args: object) -> None:
        """Close the HTTP client on context manager exit."""
        self.close()

    def close(self) -> None:
        """Close the underlying HTTP connection pool.

        It's recommended to use the client as a context manager to ensure
        proper cleanup, or explicitly call this method when done.
        """
        self._client.close()

    def _get(self, path: str) -> httpx.Response:
        """Send an authenticated GET request to the vault.

        Args:
            path: Request path (e.g., "/v1/secrets/homelab/key").

        Returns:
            The HTTP response object.

        Raises:
            AuthenticationError: If authentication fails (401).
            VaultError: If the vault returns any other error response or the
                connection fails.
        """
        url = f"{self.base_url}{path}"
        headers = {"Authorization": f"Bearer {self._token}"}

        try:
            response = self._client.get(url, headers=headers)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            detail = self._extract_detail(exc.response)
            if status_code == HTTP_UNAUTHORIZED:
                raise AuthenticationError(detail) from exc
            raise VaultError(status_code, detail) from exc
        except httpx.RequestError as exc:
            raise VaultError(0, f"Connection error: {exc}") from exc
        else:
            return response

    @staticmethod
    def _extract_detail(response: httpx.Response) -> str:
        """Extract error detail from a vault response.

        Args:
            response: HTTP error response from the vault.

        Returns:
            Human-readable error message.
        """
        try:
            data = response.json()
            if isinstance(data, dict) and "detail" in data:
                return str(data["detail"])
        except ValueError:
            # JSON decode failed or detail missing - fall through to default
            pass
        return f"HTTP {response.status_code}"

    def get(self, context: str, key: str) -> Secret:
        """Retrieve one secret by explicit context and key.

        Args:
            context: Context containing the secret (required). Use
                ``"default"`` for values shared across apps.
            key: Secret key to retrieve.

        Returns:
            The secret with its metadata.

        Note:
            There is no fallback between contexts: a 404 means the key is
            absent from the requested context.

        Raises:
            ValueError: If no context is given.
            SecretNotFoundError: If the key does not exist in the context.
            AuthenticationError: If the bearer token is invalid.
            VaultError: If the vault returns any other error.

        Example:
            >>> secret = client.get("homelab", "github-token")
            >>> print(secret.value)
            >>> # Shared values live in the context named "default"
            >>> secret = client.get("default", "example-key")
        """
        resolved = _require_context(context)
        path = f"{API_PREFIX}/{resolved}/{key}"
        try:
            response = self._get(path)
        except VaultError as exc:
            if exc.status_code == HTTP_NOT_FOUND:
                raise SecretNotFoundError(resolved, key) from exc
            raise
        return Secret.model_validate(response.json())

    def list(self, context: str) -> SecretList:
        """List key names in one context (values are never listed).

        Args:
            context: Context to list (required).

        Returns:
            Listing envelope with the context, sorted key names, and count.
            An unknown context yields an empty listing, not an error.

        Raises:
            ValueError: If no context is given.
            AuthenticationError: If the bearer token is invalid.
            VaultError: If the vault returns any other error.

        Example:
            >>> listing = client.list("homelab")
            >>> print(listing.keys, listing.count)
        """
        resolved = _require_context(context)
        response = self._get(f"{API_PREFIX}/{resolved}")
        return SecretList.model_validate(response.json())
