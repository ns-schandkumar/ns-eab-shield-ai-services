# Shield Contracts

This directory contains the versioned API and data contracts shared by the Shield backend, WebUI, and Chromium clients.

- `openapi.json` is exported from the FastAPI application.
- `rule.schema.json` is exported from the internal Pydantic rule model.
- `manifest.schema.json` describes the signed client manifest response.
- `policy.schema.json` describes the policy draft/publication payload.

Regenerate after changing an API or schema:

```bash
PYTHONPATH=apps/api:packages/rule_engine uv run python demo/scripts/export_contracts.py
```
