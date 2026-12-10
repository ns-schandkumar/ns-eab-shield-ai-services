# Shield AI Services

Backend, admin WebUI, contracts, fixtures, and demo infrastructure for the Shield AI enterprise-browser hackathon.

## Architecture

- `apps/api`: FastAPI catalogue, policy, release, report, ML, and AI APIs.
- `apps/worker`: validation, compilation, and release jobs.
- `apps/web`: React and TypeScript admin WebUI.
- `packages/contracts`: versioned OpenAPI and JSON Schema contracts.
- `packages/rule_engine`: Traditional Shield parser and validator.
- `demo`: local deterministic browser fixtures and demo scripts.
- `infra`: local PostgreSQL and MinIO infrastructure.

The Chromium integration is maintained separately in `ns-eab-chromium/src` under `netskope/` on the `feature/shield-ai-hackathon` branch.

## Runtime order

`Admin policy/cache -> Traditional Shield -> ML Shield -> eligible AI Shield escalation`

AI does not run for every request, navigation, or reload. Verified AI discoveries can become reviewed, tested, signed traditional rules.

## Development

Requires Python 3.11+, `uv`, Node.js, and Docker for the complete local environment.

```bash
uv sync
uv run pytest
uv run ruff check apps/api packages/rule_engine tests demo/scripts
cd apps/web && npm ci && npm test && npm run build
```

## Run the local demo

Terminal 1:

```bash
make api
```

Terminal 2:

```bash
cd apps/web && npm run dev
```

Terminal 3:

```bash
make seed
make demo-pages
```

Open `http://127.0.0.1:3000` for the admin console, `http://127.0.0.1:8080/docs` for OpenAPI, and `http://127.0.0.1:4100` for browser fixtures. Demo authentication uses explicit local headers and is not production OIDC.

For PostgreSQL and MinIO, use `docker compose -f infra/docker-compose.yaml up --build` on a Docker installation with the Compose plugin.

See the [implementation status HTML dashboard](../../task_docs/hackathon/Shield_AI_Implementation_Status.html) or [Markdown source](../../task_docs/hackathon/Shield_AI_Implementation_Status.md) for implemented and pending scope. Export API contracts with `PYTHONPATH=apps/api:packages/rule_engine uv run python demo/scripts/export_contracts.py`.

This repository is intended for a private hackathon demo until security, licensing, and product review are complete. Do not commit credentials, customer data, private signing keys, or proprietary browser source.
