# webenv package structure

```text
worker/index.py          Cloudflare vault Worker
worker/secrets/          Ignored context CSV files
src/worker_env/          Backward-compatible Python client and CLI
tests/                   Client and Worker tests
wrangler.toml            Cloudflare deployment configuration
```

The Worker contains no provider catalogue or LLM gateway. Those concerns
belong to consuming applications such as marga.
