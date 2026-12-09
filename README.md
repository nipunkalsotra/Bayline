# Bayline

Rules-first AI service desk for auto dealerships. Turns WhatsApp and SMS conversations into structured
service tickets, bookings, and sales leads.

Bayline is built against the **Trackaroo Round 2 Service Desk Agent** brief. Phase 1 — this milestone —
is the local agent and its verification: one FastAPI service exposing `POST /process`, the supplied mock
tools, a regression suite, and a measured baseline from the official evaluator. The Service Advisor
cockpit, the landing page and the hosted deployment belong to later phases.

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

`docker-compose.yml` is the starter file with one Bayline service appended. Everything below is Bayline's
own work:

| Path | What it is |
|---|---|
| `agent/` | The agent: contracts, extraction rules, booking policy, tool client, model adapter |
| `agent/Dockerfile` | The agent image |
| `tests/` | Regression tests for the contract, extraction, policy, tool recovery and the model adapter |
| `pyproject.toml`, `uv.lock` | Pinned dependencies |

## Quick start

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
  unavailable becomes `awaiting_customer` with the request preserved.
- **Tool client** (`agent/tools.py`) retries transient failures up to four attempts with jittered backoff
  and a 4 s per-attempt timeout, shortened as the deadline approaches. The write carries an
  `Idempotency-Key` derived from the grader's thread ID and a payload frozen before the first attempt, so a
  replay after a timeout or 503 returns the original receipt rather than a second ticket. A definitive
  `409 slot_full` falls back to an open ticket under the same key.
- **Model** (`agent/llm.py`) is optional and off the hot path. Rules decide everything they can; Groq
  `openai/gpt-oss-20b` is asked only when a material field is still unresolved, with a strict JSON schema,
  SDK retries disabled, a per-thread call cap and evidence verified back against the thread. Reasoning
  models spend completion tokens thinking, so `LLM_REASONING_EFFORT` (default `low`) keeps the JSON
  inside the token cap; clear it for models without that knob. Without `LLM_API_KEY` the agent runs
  rules-only and reports zero calls honestly.

Conversation text is treated as untrusted throughout. Instructions aimed at the agent are flagged in
`injection_detected`, removed from the text the rules read, and never reach a tool payload — while a
genuine request in the same thread is still served. The agent never calls `/admin/*`.

## Phase 1 baseline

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

The root `results.json` is deliberately absent: it is reserved for the measured submission run in a later
phase, not for this baseline.

## Layout

```
agent/            FastAPI entry point, workflow, extraction, policy, tools, model adapter
tests/            Contract, extraction, identity, booking, tool-recovery and adapter tests
schema/           Supplied thread and ticket schemas
mock-tools/       Supplied mock tool server and fixtures
dev/              Supplied practice threads and labels
eval/             Supplied runner and scorer, plus recorded baselines
```

## Licence

MIT. See [LICENSE](LICENSE).
