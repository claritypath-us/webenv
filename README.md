# webenv

`webenv` is a provider-agnostic, read-only online secret vault for Cloudflare
Workers. It is independent of marga and can serve any application.

## Storage

Context CSV files live in `worker/secrets/`:

```text
secrets.csv              # default context
marga.secrets.csv        # marga context
homelab.secrets.csv      # homelab context
```

CSV format:

```csv
key,value,label,update_count,updated_at
KEY_EXAMPLE,value,Example,1,2026-11-27
```

Files are git-ignored. For small deployments, Wrangler secrets such as
`KEY_OPENCODE_GO` may also be used; those bindings are global to the Worker.

## API

```text
GET /health
GET /v1/secrets/{context}
GET /v1/secrets/{context}/{key}
```

Secret routes require:

```text
Authorization: Bearer <VAULT_BEARER_TOKEN>
```

The legacy `/secrets/...` route remains available during migration. Contexts
are explicit; there is no implicit default-context fallback.

## Deploy

```bash
npm install
npx wrangler secret put VAULT_BEARER_TOKEN
npm run deploy
```

The deployed Worker name is `webenv`. Applications should configure:

```text
VAULT_URL=https://webenv.<your-subdomain>.workers.dev
VAULT_TOKEN=<vault bearer token>
```

## Python client

The existing `worker_env` import remains available for compatibility:

```python
from worker_env import SecretClient
```

The client requests secrets using the explicit context and key.
