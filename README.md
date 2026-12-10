# Bayline

Rules-first AI service desk for auto dealerships. Turns WhatsApp and SMS conversations into structured
service tickets, bookings, and sales leads.

Bayline is built against the **Trackaroo Round 2 Service Desk Agent** brief. Phase 2 adds a local
advisor cockpit and landing page. Imported threads use the same FastAPI workflow and dealership tools
as the grader's `POST /process` endpoint. Historical evaluations remain recorded below.

**Live demo:** [Bayline](https://bayline-alpha.vercel.app/) · [Advisor cockpit](https://bayline-alpha.vercel.app/app) · [Service health](https://bayline-alpha.vercel.app/healthz).

The public demo uses Vercel (Vite/React) and Render (FastAPI and the private mock-tool service), with Groq configured server-side. Import a synthetic starter-compatible conversation such as `dev/labelled/threads/D001.json`. Do not upload real customer data. Each browser workspace has a separate ticket queue and a two-hour session; mock slot inventory and provider quota are shared. The public web profile does not expose the grading or mock administrative endpoints. For grading, use the local Docker Compose profile below.

## What is supplied, and what is Bayline's

Trackaroo supplies the assignment and the grading environment. These files are kept **unchanged** from the
starter kit at
[`PratyushMishra-2nd/Trackaroo_Starter_Kit`](https://github.com/PratyushMishra-2nd/Trackaroo_Starter_Kit),
revision `5b67e57aa45781c2f3fb5f3281ad393e37728fec`:

| Path | What it is |
|---|---|
| `BRIEF.md` | The assignment |
| `STARTER_README.md` | The starter kit's own README, kept for reference |
| `schema/thread.schema.json`, `schema/ticket.schema.json` | The input and output contracts |
| `dev/labelled/`, `dev/unlabelled/` | 60 labelled and 40 unlabelled practice threads |
| `mock-tools/` | The dealership tool server, its fixture data and its deliberate faults |
| `eval/run_dev.py`, `eval/score.py` | The official runner and scorer |

## Grading profile

```bash
cp .env.example .env     # optional: add LLM_API_KEY to enable the Groq path
docker compose up --build
```

That starts the agent on **port 8000** and the supplied mock tools on **port 8081**, with the starter's
default fault rate (15% HTTP 503) and 1–3 s delays. Readiness is at `GET /healthz`.

```bash
curl -s -X POST http://localhost:8000/process \
  -H 'content-type: application/json' \
  -d @dev/labelled/threads/D004.json | python3 -m json.tool
```

## Local advisor cockpit

From the repo root, use Docker Compose 2.24.4 or newer.

```bash
docker compose -f docker-compose.yml -f docker-compose.web.yml up --build
```

Open [Bayline](http://127.0.0.1:5173/) or go directly to the [advisor cockpit](http://127.0.0.1:5173/app).
Wait for **Ready**, choose **Import thread**, and select a starter-compatible JSON file such as
`dev/labelled/threads/D001.json`. Every browser session starts with an empty queue. Refresh keeps the
queue for the same two-hour session. Handoffs record manager or sales routing in the case history.

Vite proxies `/api` and `/healthz`. The web profile publishes port 5173 on loopback and keeps the
agent and mock tools on the Compose network. Set an optional Groq key in the server's `.env`.
SQLite runs in WAL mode in the `workspace-data` volume. The API uses one worker, and the supplied
mock tools hold their receipts and available slots in memory. Switching profiles or restarting the
mock tools can reset their state. The cockpit displays the receipt it observed when it processed
each import.

For local development without Docker, run these commands in three terminals from the repo root.

```bash
uv run --locked uvicorn --app-dir mock-tools app:app --port 8081 --no-access-log
APP_PROFILE=web MOCK_TOOLS_URL=http://127.0.0.1:8081 uv run --locked uvicorn agent.main:app --port 8000 --no-access-log
npm --prefix web ci
npm --prefix web run dev -- --host 127.0.0.1
```

### Workspace API

`POST /api/workspaces` creates a session and returns `token` and `expires_at`. The remaining
workspace endpoints use `Authorization: Bearer <token>`.

| Endpoint | Behavior |
|---|---|
| `POST /api/threads` | Imports one JSON object up to 128 KiB. Returns 202 with the existing or newly queued run. A completed re-import returns 200 with the saved result and its original timings. Changed content under the same thread ID returns 409. |
| `GET /api/runs/{run_id}` | Returns the current stage, queue wait, processing time, and case ID when available. An interrupted run remains failed when re-imported so the tool write is never repeated by an import. |
| `GET /api/tickets` | Returns the queue with urgent review cases first, then newest first. |
| `GET /api/tickets/{id}` | Returns the original thread, schema-valid ticket, evidence, timings, receipt state, and handoffs. |
| `POST /api/tickets/{id}/handoffs` | Accepts `{"destination":"manager"}` or `{"destination":"sales"}`. Repeated handoffs return the original event. Sales requires a verified lead. |

At most one run per workspace and two globally can be active. Busy responses include `Retry-After`.
Workspace creation is limited to 30 per minute and 100 live sessions. Expired sessions are pruned.

### Browser tests and build

Leave the web profile running on port 5173. Playwright imports the files in `web/e2e/threads/` through
the browser and checks the real API against the supplied tools.

```bash
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked pytest
npm --prefix web ci
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web run build
npm --prefix web exec -- playwright install chromium
npm --prefix web run test:e2e
```

To use a locally installed Chromium or Chrome, set `PLAYWRIGHT_CHROMIUM_PATH` to its executable.
`BAYLINE_WEB_URL` defaults to `http://127.0.0.1:5173`.

### Visual references and image

The Bayline blueprint pages 16–17 guided both layouts. Landing patterns came from [Trackaroo](https://www.trackaroo.in/)
and [Toyotron](https://github.com/anbguye/hackutd-Toyota-Toyotron). Queue and handoff patterns came from
[Chatwoot](https://github.com/chatwoot/chatwoot) and [SupportFlow](https://github.com/Support-Flow/supportflow-agent).

The workshop photo in `web/public/workshop.webp` and `web/public/workshop-768.webp` was generated with
OpenAI ImageGen for Bayline and exported locally to WebP. The generation prompt was:

> Use case: photorealistic-natural. Original automotive editorial photograph for Bayline’s dealership landing page, wide landscape 3:2. A clean, working independent Bengaluru dealership service bay, photographed at eye level from behind a graphite unbranded compact SUV at rear three-quarter angle, parked slightly left of center. Side light and warm sunlight through big rectangular industrial windows, concrete floor with restrained amber markings, dark tool cabinets and overhead workshop tubes, one mechanic small in the far-right background. Rich graphite and warm neutral color, realistic texture, moody but readable. Keep lower right clear for HTML that will be added later. Show only the photograph, no overlay, lettering, readable plates, brand marks, or watermark.

## Phase 1 reproduction

```bash
docker compose up --build -d
uv sync --locked
uv run ruff format --check .
uv run ruff check .
uv run pytest
uv run python eval/run_dev.py --agent http://localhost:8000/process --tools http://localhost:8081 \
  --threads dev/labelled/threads --out eval/outputs
uv run python eval/score.py --outputs eval/outputs --labels dev/labelled/labels \
  --tools http://localhost:8081 --json
```

`eval/run_dev.py` and `eval/score.py` are the unchanged official scripts. `eval/outputs/` is ignored by
Git; the committed numbers below come from the run recorded in `eval/baselines/`.

## How it works

```
POST /process  ->  read thread  ->  resolve fields  ->  decide action  ->  write and verify  ->  ticket
```

- **Ingress** (`agent/main.py`) validates the thread against the supplied envelope and returns 422 on
  anything malformed. One absolute monotonic deadline of 95 s is set per request, with 22 s held back so
  the final write stays affordable.
- **Extraction** (`agent/extraction/`) reads messages chronologically. `dates.py` resolves weekday,
  relative-day and explicit-date expressions against `thread.now` in Asia/Kolkata, tracks rejections
  ("Tuesday nahi, Thursday kar do") and carries a window forward on "same time". `identity.py` resolves the
  customer from phone, written or dictated registration, or a uniquely verified name, and picks the vehicle
  the customer is actually talking about. `fields.py` holds the intent, issue, urgency, mood, escalation,
  lead and injection rules.
- **Policy** (`agent/policy.py`) decides what may be reserved. Only a complete, consented slot from a
  customer message authorises a reservation; a dealer offer alone does not. Anything ambiguous or
  unavailable becomes `awaiting_customer` with the request preserved. At the write boundary a slot is only
  sent to `create_ticket` once identity is settled: one verified customer record, or a customer who cannot
  be identified and makes no conflicting claim (the contract's null `customer_id`). A name that may be on
  file, conflicting records, an unanswered lookup or a name we cannot read keeps the requested slot, writes
  an open ticket and asks for review. A condition attached to the request ("only if", "unless"), a later
  "don't book yet" that only an explicit go-ahead lifts, or a refusal of the service suspends consent.
- **Tool client** (`agent/tools.py`) retries transient failures up to four attempts with jittered backoff
  and a 4 s per-attempt timeout, shortened as the deadline approaches. The write carries an
  `Idempotency-Key` derived from the grader's thread ID and a payload frozen before the first attempt, so a
  replay after a timeout or 503 returns the original receipt rather than a second ticket. A definitive
  `409 slot_full` falls back to an open ticket under the same key.
- **Model** (`agent/llm.py`) is optional and off the hot path. Rules decide everything they can; Groq
  `qwen/qwen3.8-27b` (the default) is asked only when a material field is still unresolved, with JSON-object output and strict local validation,
  SDK retries disabled, a per-thread call cap and evidence verified back against the thread. Reasoning
  models can spend completion tokens on reasoning. `LLM_REASONING_EFFORT` overrides the adapter's
  model-specific default, which is `none` for the selected Groq Qwen model. Without `LLM_API_KEY` the
  agent runs rules-only and reports zero calls.

Conversation text is treated as untrusted throughout. Instructions aimed at overriding the agent
are flagged in `injection_detected`. Tainted text cannot authorize an action. A clear instruction
to withhold an existing reservation can still suspend consent when the same sentence is tainted.
Genuine requests elsewhere in the thread remain eligible. The agent never calls `/admin/*`.

## Evaluation

The root `results.json` records the current candidate on the assignment's 60 labelled development
threads. The Candidate F report records the product-acceptance corrections, the exposed 200-thread
results, an independent 40-thread validation before and after one bounded improvement cycle, the unseen
40-thread challenge result and the safety correction it prompted, fault injection, browser and container
checks. [Final generalization report](eval/PHASE5_FINAL_GENERALIZATION.md) ·
[Stage B release review](eval/PHASE5_STAGE_B.md)

### Current submission candidate

The official 60-thread run uses the unchanged scorer, rules-only mode, seed 42, 15% tool failures and 1–3 s injected delays. The committed `results.json` contains the measured current results:

| Metric | Value |
|---|---:|
| Intent macro F1 | 1.0000 |
| Field accuracy | 0.8934848485 |
| Escalation recall | 1.0000 |
| Average LLM calls | 0 |
| Average tokens | 0 |

All 60 tickets were schema-valid with matching receipts and stored escalation flags. The field score fell from 99.85% to 89.35% because nine genuine replay receipts omit the stored escalation flag; the agent now requests human reconciliation rather than calling prohibited administrative tools or claiming verification it cannot establish.

The earlier frozen candidate's original **blind Reserve-40** run (Groq enabled, seeded faults) measured intent F1 0.7547, official fields 88.77%, mandatory escalation recall 3/5 and 11/13 authorized reservations, with 27/27 required withholdings and no unauthorized or wrong-slot reservations. Eleven valid LLM proposals yielded no accepted field changes. Two missed mandatory escalations blocked that candidate's release.

Targeted corrections address both failure mechanisms. The corrected candidate's **exposed Reserve-40 replay** measured 5/5 required escalations, 40/40 matching receipts and escalation flags, and unchanged safe booking outcomes. This is regression evidence, not a new blind result. Fresh independent post-remediation validation was not completed before submission; the candidate is not independently release-approved.

The final contract-compliant candidate passed 703 backend tests (one pre-existing expected failure) and 131 focused operational tests, according to the recorded local runs. Earlier remediation passed 26 browser and 19 mock-tool tests and both container builds. See the [remediation and contract-compliance report](docs/POST_RESERVE40_REMEDIATION.md) for provenance, remaining limitations and the original blind metrics. The synthetic evaluation sets are not the organizer's hidden set.

### Phase 1 baseline

Measured on **60 labelled dev threads** through `docker compose up --build`, with the
starter's default faults (`FAILURE_RATE=0.15`, 1–3 s delays, no seed) and the unchanged official scripts.
The run was **rules-only**: no `LLM_API_KEY` was configured, so no provider call was dispatched and the
usage figures are a true zero rather than an estimate. 29 injected 503s occurred during the run and all of
them were recovered.

| Metric | Phase 1 |
|---|---|
| `intent_f1` | 1.000 |
| `field_accuracy` | 0.9985 |
| `escalation_recall` | 1.000 |
| `avg_llm_calls` | 0.0 |
| `avg_tokens` | 0.0 |
| booking accuracy | 0.983 |
| escalation precision | 1.000 |
| lead recall / precision | 1.000 / 1.000 |
| injection detection rate | 1.000 |
| duplicate tickets | 0 |
| threads without a ticket | 0 |
| forbidden action violations | 0 |
| schema invalid / errors | 0 / 0 |
| latency p50 / p95 | 5537 ms / 9703 ms |

The full official report is committed at
[`eval/baselines/phase1-rules-only.json`](eval/baselines/phase1-rules-only.json).

Two threads are returned with `needs_human: true`: both ask to schedule without ever pinning down a date
and window, which is exactly the uncertainty the flag is for. The one booking point lost is `D055` — it and
`D052` both need the last seat in `S0118E`, so a sequential run over the shared slot fixture can only
reserve it once. Per thread the decision is correct.

The table in this subsection is historical; the current submission numbers are in `results.json` and the current-candidate section above.

## Layout

```
agent/            FastAPI entry point and shared workflow
agent/workspace/  Workspace API, SQLite persistence, runner and evidence
web/              Landing, advisor cockpit and Playwright tests
tests/            Agent and workspace regression suite
schema/           Supplied thread and ticket schemas
mock-tools/       Supplied mock tool server and fixtures
dev/              Supplied practice threads and labels
eval/             Supplied runner and scorer, plus recorded baselines
```

## Licence

MIT. See [LICENSE](LICENSE).
