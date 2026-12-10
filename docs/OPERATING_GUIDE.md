# Bayline operating guide

The [README](../README.md) is the entry point for the project, current submission metrics, and recorded walkthroughs. The commands below run from the repository root.

## Two profiles

| Profile | Start | Exposed locally |
| --- | --- | --- |
| Advisor workspace | `docker compose -f docker-compose.yml -f docker-compose.web.yml up --build` | `127.0.0.1:5173` for the landing page, `/app`, proxied `/api/*`, and `/healthz`. |
| Assignment grader | `docker compose up --build` | `localhost:8000/process` and `/healthz` for grading, plus the supplied mock tool server at `localhost:8081`. |

The workspace override uses Compose 2.24.4 or newer for `!reset`. SQLite uses WAL mode in the `workspace-data` volume. Mock tickets, idempotency receipts, and slot inventory are in memory and reset when the mock server restarts. A saved case retains the receipt observed during processing.

With no `LLM_API_KEY`, Bayline runs rules-only. Set server-side values from [the example environment file](../.env.example) to enable contextual Groq or Gemini routing. Compose defaults to 15% injected mock HTTP 503s and 1–3 second delays. Keep separate fresh mock instances for full-corpus scoring and video captures so that they start with the expected inventory.

### Local development without Docker

Use Python 3.12 with uv and Node.js 22.12 or later. Start the three services in separate terminals.

```bash
uv sync --locked
npm --prefix web ci
```

```bash
uv run --locked uvicorn --app-dir mock-tools app:app --host 127.0.0.1 --port 8081
```

```bash
APP_PROFILE=web MOCK_TOOLS_URL=http://127.0.0.1:8081 \
  uv run --locked uvicorn agent.main:app --host 127.0.0.1 --port 8000
```

```bash
npm --prefix web run dev -- --host 127.0.0.1
```

Vite proxies `/api/*` and `/healthz` to `BAYLINE_API_TARGET`, which defaults to `http://127.0.0.1:8000`. The workspace shows **Ready** once the database and mock tools are available. The local default database path is `.runtime/workspace.sqlite3`. Set `WORKSPACE_DB` to use an isolated file.

### Hosted demo

Vercel serves the Vite build and proxies the enumerated workspace routes and health check to the Render origin. The single Render container runs FastAPI and the supplied tool server, with the mock API bound to loopback. The public host uses Groq server-side and ephemeral workspace storage. Use synthetic conversations on the public demo. Users have separate queues and share the underlying mock inventory and provider quota. Use the local grading profile for `POST /process` and the starter tool admin endpoints. [Public health](https://bayline-alpha.vercel.app/healthz) · [Web rewrites](../web/vercel.ts) · [Render startup](../deploy/render/start.sh)

## Workspace API

`POST /api/workspaces` issues a bearer token and an expiry time. The remaining workspace endpoints use `Authorization: Bearer <token>`. A browser tab retains its queue on refresh until the two-hour session expires.

| Endpoint | Behavior |
| --- | --- |
| `POST /api/threads` | Accepts one Trackaroo JSON object up to 128 KiB. Returns 202 for a queued or in-flight run, 200 for a terminal run, or 409 when the same workspace and thread ID are reused with different content. |
| `GET /api/runs/{run_id}` | Reports stage, timings and resulting case ID. An interrupted run remains failed on re-import, leaving the prior write for the advisor to review. |
| `GET /api/tickets` | Lists cases in the workspace. Cases requiring action sort first, followed by case time. |
| `GET /api/tickets/{id}` | Returns the original thread, structured ticket, evidence, receipt state, model and tool timings, and handoff history. |
| `POST /api/tickets/{id}/handoffs` | Accepts `{"destination":"manager"}` or `{"destination":"sales"}`. Repeated calls return the same recorded event. Sales requires verified lead evidence. |

The service permits one active run per workspace and two globally. Busy responses include `Retry-After`. Workspace creation is limited to 30 per minute and 100 live sessions. Handoffs record a decision in the workspace history.

## Verification and grading

```bash
uv run --locked ruff check .
uv run --locked pytest
uv run --locked python -m pytest -q mock-tools/tests
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web run build
```

With the local web profile running, install Playwright Chromium from the locked frontend dependencies and run the browser checks.

```bash
npm --prefix web exec -- playwright install chromium
npm --prefix web run test:e2e
```

`PLAYWRIGHT_CHROMIUM_PATH` selects a preinstalled browser. `BAYLINE_WEB_URL` defaults to `http://127.0.0.1:5173`. Set `BAYLINE_MOCK_URL` to a loopback mock origin for direct ledger assertions. The fault-injection browser test additionally requires `BAYLINE_FAULT_PROXY`, the origin for the isolated test proxy. [Browser suite](../web/e2e/phase4b.spec.ts) · [Fault-test scope](POST_RESERVE40_REMEDIATION.md#regression-and-compatibility)

For the official labelled development set, start with fresh grading tools and keep the provider key empty. To match the reported fault sequence, use an override that sets the mock's `SEED` to `42` and keeps the default 15% failure rate and 1–3 second delays.

```bash
uv run --locked python eval/run_dev.py \
  --agent http://localhost:8000/process --tools http://localhost:8081 \
  --threads dev/labelled/threads --out eval/outputs
uv run --locked python eval/score.py \
  --outputs eval/outputs --labels dev/labelled/labels --tools http://localhost:8081 --json
```

The starter runner and scorer are retained verbatim. The committed [current metrics](../results.json), [remediation report](POST_RESERVE40_REMEDIATION.md), and [Phase 1 baseline](../eval/baselines/phase1-rules-only.json) record separate runs.

## Starter material

Trackaroo supplied the brief, thread and ticket schemas, 60 labelled and 40 unlabelled practice threads, mock service and fixtures, and official runner and scorer. The [starter README](../STARTER_README.md) and [brief](../BRIEF.md) describe the grading contract. Bayline adds the agent, advisor workspace, landing page, and evaluation evidence. [Pinned starter revision](https://github.com/PratyushMishra-2nd/Trackaroo_Starter_Kit/tree/5b67e57aa45781c2f3fb5f3281ad393e37728fec) · [Third-party attribution](THIRD_PARTY_ATTRIBUTION.md)
