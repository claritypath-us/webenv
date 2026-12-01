"""Pydantic models for the simple vault API."""

from pydantic import BaseModel, ConfigDict, Field


class Secret(BaseModel):
    """A secret stored in the vault.

    Attributes:
        context: Logical grouping (e.g., "homelab", "finance", "commerce").
                 Derived from CSV filename (e.g., homelab.secrets.csv).
        key: Secret identifier within the context.
        value: The actual secret content.
        label: Human-readable description of the secret.
        update_count: Number of times this secret has been updated.
        updated_at: ISO 8601 timestamp of last update.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    context: str
    key: str
    value: str
    label: str = ""
    update_count: int = Field(default=0, ge=0)
    updated_at: str


class SecretList(BaseModel):
    """Response envelope for a context listing (v2 API).

    Listings expose key names only, never values or metadata. Fetch an
    individual key with ``SecretClient.get()`` to read its value.

    Attributes:
        context: Context that was listed (e.g., "homelab", "default").
        keys: Sorted secret key names present in the context.
        count: Number of keys returned.
    """

    model_config = ConfigDict(extra="forbid")

    context: str
    keys: list[str]
    count: int = Field(ge=0)
