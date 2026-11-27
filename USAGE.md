# Using webenv

`webenv` is a provider-agnostic online vault. Applications authenticate with
the vault bearer token and request a value by context and key.

## Configuration

```bash
export VAULT_URL="https://webenv.<your-subdomain>.workers.dev"
export VAULT_TOKEN="<vault-token>"
```

## HTTP

Read one value:

```bash
curl "$VAULT_URL/v1/secrets/marga/KEY_OPENCODE_GO" \
  -H "Authorization: Bearer $VAULT_TOKEN"
```

List key names without values:

```bash
curl "$VAULT_URL/v1/secrets/marga" \
  -H "Authorization: Bearer $VAULT_TOKEN"
```

The health endpoint is public:

```bash
curl "$VAULT_URL/health"
```

## CSV format

Create `worker/secrets/marga.secrets.csv`:

```csv
key,value,label,update_count,updated_at
KEY_OPENCODE_GO,secret-value,OpenCode Go,1,2026-11-27
```

Then redeploy. CSV files are ignored by git.

## Security

The context is part of the lookup path, but access is still controlled by the
bearer token. Set `VAULT_ALLOWED_CONTEXTS` to a comma-separated allowlist when
a deployment should expose only selected contexts. Rotate
`VAULT_BEARER_TOKEN` after suspected exposure.
