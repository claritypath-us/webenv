"""Basic usage examples for the worker-env vault client.

The vault is read-only at runtime: secrets are added or edited in CSV files
under secrets/ and deployed with `wrangler deploy`.
"""

import os

from webenv import SecretClient

# Use a context manager for automatic cleanup. Credentials come from the
# environment (see ~/docker/stack/.env).
with SecretClient(
    base_url=os.environ["VAULT_URL"],
    token=os.environ["VAULT_TOKEN"],
) as client:
    # Retrieve a secret from a named context
    secret = client.get("homelab", "github-token")
    print(f"Secret value: {secret.value}")
    print(f"Label: {secret.label}")
    print(f"Update count: {secret.update_count}")
    print(f"Last updated: {secret.updated_at}")

    # Retrieve a secret from the default context (secrets/secrets.csv)
    secret = client.get("default", "example-key")
    print(f"Default context secret: {secret.value}")

    # List key names in a context (values are never listed)
    listing = client.list("homelab")
    print(f"\nFound {listing.count} secrets in 'homelab' context:")
    for key in listing.keys:
        print(f"  - {listing.context}/{key}")

    # The default context is explicit too: client.list("default") lists 'default'
    default_listing = client.list("default")
    print(f"\nDefault context keys: {default_listing.keys}")

# To add, edit, or delete a secret, modify the CSV files in worker/secrets/ and
# redeploy from the repo root: npm run deploy
