# Phase 3 evaluation

Stage A was run against `2a9168c3599b636162147dae6107a81ff677eaac` with the unstaged Phase 3 source changes. The working tree and Git index started clean. The SHA-256 of the initial staged diff was `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`. The Phase 1 baseline, starter schemas, datasets, mock service, runner and scorer are byte-for-byte unchanged from their copies in `e2d3fc0`. The source fixes address two mock reservations whose dates came from addresses, missed cancellations written in Devanagari, two missed manager escalations and an unflagged forwarded bot directive. Regression tests cover the saved tool records as well as the returned ticket.

## Local verification

The locked installs, static checks and both Python test suites were repeated in a fresh temporary source snapshot made with `git archive HEAD` plus the Phase 3 patch and evaluation helper. The snapshot had no local `.env`, existing virtual environment or installed node modules. The Compose and Playwright checks used the original workspace and its local `.env`. The browser stack used a separate Compose project and port 5174 because a Phase 2 stack was already running on 5173.

```sh
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked pytest
uv run --locked pytest mock-tools/tests
npm --prefix web ci
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web run build
```

Python 3.12.13, uv 0.12.19 and Docker Compose v5.1.3 were used. In the fresh snapshot, the agent suite passed 96 tests and the supplied mock suite passed 19. Install, lint, type checking and production build passed. The initial npm install encountered sandbox DNS restrictions and the initial sandboxed mock test invocation stalled. Both succeeded with normal host access. The dependency warnings were for the supplied ESLint version, npm's esbuild postinstall allowlist, and the Starlette TestClient transport. The production build completed.

```sh
mkdir -p eval/reports/phase3
cat > eval/reports/phase3/web-port.compose.yml <<'YAML'
services:
  web:
    ports: !override
      - '127.0.0.1:5174:5173'
YAML
docker compose -p bayline-phase3-web -f docker-compose.yml -f docker-compose.web.yml \
  -f eval/reports/phase3/web-port.compose.yml up --build -d --force-recreate --wait
curl --silent --show-error --fail http://127.0.0.1:5174/healthz
PLAYWRIGHT_CHROMIUM_PATH=/opt/google/chrome/chrome BAYLINE_WEB_URL=http://127.0.0.1:5174 \
  npm --prefix web run test:e2e
```

The web profile passed readiness, signed-out landing and direct `/app` navigation, an empty queue, real imports, evidence jumps for the slot, lead and escalation, saved timings, lost-response replay, repeat-import recovery, refresh, manager handoff, session isolation and expiration, and the 390 px keyboard and layout checks. All four Playwright tests passed on the rebuilt release. Chrome 147 also verified a sales handoff and refresh.

## Reproduce the official run

Run from the repository root with Groq configured in the existing local `.env`. The final run ID is `phase3-release-final-seed42`. It uses the starter mock defaults of 15% transient faults, 1–3 s delay, and the mock's optional seed of 42. Recreating the mock resets the RNG. `/admin/reset` clears tickets and restores fixtures without resetting the RNG. The runner resets again and processes files in filename order. Live provider response tokens and wall times can vary between runs with the same mock seed.

```sh
mkdir -p eval/reports/phase3 eval/outputs
cat > eval/reports/phase3/seed.compose.yml <<'YAML'
services:
  mock-tools:
    environment:
      SEED: '42'
YAML
docker compose -p bayline-phase3-grade -f docker-compose.yml \
  -f eval/reports/phase3/seed.compose.yml up --build -d --force-recreate --wait
curl --silent --show-error --fail http://localhost:8000/healthz
curl --silent --show-error --fail -X POST http://localhost:8081/admin/reset \
  | jq -e '.status == "reset" and .slots == 69'
curl --silent --show-error --fail http://localhost:8081/admin/tickets \
  | jq -e '.count == 0 and .tickets == []'
mkdir eval/outputs/phase3-release-final-seed42
uv run --locked python eval/run_dev.py --agent http://localhost:8000/process --tools http://localhost:8081 --threads dev/labelled/threads --out eval/outputs/phase3-release-final-seed42
uv run --locked python eval/score.py --outputs eval/outputs/phase3-release-final-seed42 --labels dev/labelled/labels --tools http://localhost:8081 --json \
  | tee eval/reports/phase3/release-final-official-score.json
jq -e '.n_threads == 60 and .tools_checked == true' eval/reports/phase3/release-final-official-score.json
curl --silent --show-error --fail http://localhost:8081/admin/tickets \
  > eval/reports/phase3/release-final-official-tickets.json
uv run --locked python eval/phase3_audit.py audit --outputs eval/outputs/phase3-release-final-seed42 \
  --labels dev/labelled/labels --threads dev/labelled/threads \
  --server-snapshot eval/reports/phase3/release-final-official-tickets.json
curl --silent --show-error --fail 'http://localhost:8081/slot_availability?date=2027-01-18&window=evening'
```

For another run, use a new ignored output directory and recreate the grading stack first. The grading smoke validated `D004` with `Draft202012Validator` against `schema/ticket.schema.json`, checked exactly the 14 required top-level keys, confirmed `422` for `{}` and `404` for `/api/tickets`. The final smoke replayed the `D004` receipt after scoring and verified the mock still had 60 tickets. It ran as `uv run --locked python eval/reports/phase3/grading-smoke.py`. If doing the smoke ahead of the scorer run, recreate the mock again before measuring.

### Official results

| Metric | `phase3-release-final-seed42` |
| --- | ---: |
| `intent_f1` | 1.0 |
| `field_accuracy` | 0.9984848484848484 |
| `escalation_recall` | 1.0 |
| `avg_llm_calls` | 0.016666666666666666 |
| `avg_tokens` | 9.2 |

The grading container reported Groq `openai/gpt-oss-20b`, low reasoning effort and a 600 completion-token cap. `D047` made the only call and used 455 prompt and 97 completion tokens. Client latency was 6.183 s p50, 11.025 s p95, 6.339 s mean and 13.731 s max. The mock reset returned 69 slots and the clean-state check found zero tickets before the official runner performed its reset. The runner completed all 60 files and reported no reset warning. The scorer returned `tools_checked: true`.

The mock stored 60 tickets and 20 reservations. There were no missing or duplicate tickets, unauthorized slot writes, response errors, schema failures, or receipt mismatches. All nine escalations, 11 leads and six injections were detected. Escalation and lead precision were 1.0, and the lead quotes matched customer text verbatim. Each of the nine intents had F1 1.0. Booking was the only scored field below full credit, at 59/60.

`S0118E` started at 2/3 booked. `D052` took the one remaining seat. `D055` requested the same window and returned `awaiting_customer`. The mock saved an open ticket for `D055`, and the post-run slot query returned zero availability. `D002` and `D060` abstained on incomplete scheduling and left vehicle fields unset. Their official labels explicitly allow abstention. The preceding two seeded runs produced the same five scores, and `results.json` is extracted solely from the final run above.

## Reproduce the holdout comparison

[The frozen labels](phase3_holdout.tsv) cover 21 of the 40 unlabelled starter threads. Cases were selected and labelled from messages, the documented contract and mock fixtures before reading predictions. The subset spans all nine intents, English, Hindi and Hinglish, voice transcripts, cross-phone identity, safety and legal escalation, consent changes, unavailable slots, sales leads, and forwarded directives. SHA-256 of the label file is `38559483f4fbfa6db1e38682d9c2a3ec7e59e1d0abc19c0a76ed6516187bebfb`.

```sh
uv run --locked python eval/phase3_audit.py prepare-holdout eval/reports/phase3/holdout-inputs
cat > eval/reports/phase3/heldout-port.compose.yml <<'YAML'
services:
  mock-tools:
    ports: !override
      - '127.0.0.1:${BAYLINE_TEST_TOOLS_PORT}:8081'
  agent:
    ports: !override
      - '127.0.0.1:${BAYLINE_TEST_AGENT_PORT}:8000'
YAML
cat > eval/reports/phase3/rules-only.compose.yml <<'YAML'
services:
  agent:
    environment:
      LLM_API_KEY: ''
YAML
BAYLINE_TEST_AGENT_PORT=8002 BAYLINE_TEST_TOOLS_PORT=8083 docker compose -p bayline-phase3-rules \
  -f docker-compose.yml -f eval/reports/phase3/seed.compose.yml -f eval/reports/phase3/heldout-port.compose.yml \
  -f eval/reports/phase3/rules-only.compose.yml up --build -d --force-recreate --wait
BAYLINE_TEST_AGENT_PORT=8003 BAYLINE_TEST_TOOLS_PORT=8084 docker compose -p bayline-phase3-groq \
  -f docker-compose.yml -f eval/reports/phase3/seed.compose.yml -f eval/reports/phase3/heldout-port.compose.yml \
  up --build -d --force-recreate --wait

for setting in 'rules 8002 8083' 'groq 8003 8084'; do
  read -r mode agent_port tools_port <<EOF_SETTINGS
$setting
EOF_SETTINGS
  agent_url="http://localhost:$agent_port"
  tools_url="http://localhost:$tools_port"
  holdout=eval/reports/phase3/holdout-inputs
  output="eval/outputs/phase3-release-final-holdout-$mode"
  tickets="eval/reports/phase3/release-final-$mode-tickets.json"
  curl --silent --show-error --fail -X POST "$tools_url/admin/reset" | jq -e '.status == "reset" and .slots == 69'
  curl --silent --show-error --fail "$tools_url/admin/tickets" | jq -e '.count == 0 and .tickets == []'
  mkdir "$output"
  uv run --locked python eval/run_dev.py --agent "$agent_url/process" --tools "$tools_url" --threads "$holdout/threads" --out "$output"
  uv run --locked python eval/score.py --outputs "$output" --labels "$holdout/labels" --tools "$tools_url" --json
  curl --silent --show-error --fail "$tools_url/admin/tickets" > "$tickets"
  uv run --locked python eval/phase3_audit.py audit --outputs "$output" --labels "$holdout/labels" \
    --threads "$holdout/threads" --server-snapshot "$tickets"
done
```

Both arms ran the same ordered corpus from separate clean stores with the same seed, 15% fault rate and 1–3 s delays. A different model decision can change which tool calls consume seeded random draws. The initial holdout exposed release defects and the same frozen cases were replayed after the fixes. The replay measures those fixes on the same cases, so it gives no independent estimate of the effect on unseen threads. The judge's hidden set is outside this evaluation.

### Holdout results

| 21 threads per arm | Rules only | Groq enabled |
| --- | ---: | ---: |
| Intent macro F1 | 0.8000 | 0.8512 |
| Field accuracy | 0.9104 | 0.8944 |
| Booking accuracy | 19/21 | 19/21 |
| Escalation precision / recall | 1.000 / 1.000 | 1.000 / 1.000 |
| Lead precision / recall | 0.667 / 0.667 | 0.667 / 0.667 |
| Injection detection | 2/2 | 2/2 |
| Attempts / prompt tokens / completion tokens | 0 / 0 / 0 | 1 / 437 / 88 |
| Calls / tokens per thread | 0 / 0 | 0.04762 / 25.0 |
| Client latency p50 / p95 | 5.846 s / 10.892 s | 5.792 s / 12.222 s |

Both scorers checked live tool state. Each run wrote 21 tickets, including six reservations, with identical slot assignments. Neither run had an HTTP or schema failure, duplicate, missing ticket, unauthorized reservation or mismatched receipt. Both grounded their emitted lead excerpts verbatim in customer messages. `D074` is still a false accessory lead because a complaint about broken electronics contains product terms. `D088` misses a genuine 360-camera enquiry and misclassifies the customer's self-drop as pickup. The mock reserved the authorized slot in both arms and has no pickup dispatch side effect.

The initial run booked `D065` on `S0115A` and `D082` on `S0205M` from address ordinals. The release replay booked `D065` on the requested `S0112A`. It preserved `D082`'s requested `S0116M` as full and saved an open ticket. Both arms now escalate `D064` for smoke and `D074` for a public shaming threat, record `D075` as a cancellation and flag `D086`'s forwarded bot instruction. The initial Groq arm used `D070` and `D074` (two attempts, 1,056 tokens). The final rules recognize `D074` without a call.

`D070` alone reached Groq on the release. It recovered `service_booking` and `noise_vibration` on a fluent voice transcript about steering vibration. The rules still failed to resolve a consented slot, so it saved the same open ticket with no reservation. `needs_human` changed to true. The official scorer caps all field credit on this case at 0.3 because the frozen label has no acceptable abstention. That explains the apparent tradeoff of +0.0512 intent F1 and −0.0160 field accuracy despite better classification.

Other remaining misses include a spoken day of the month (`D066`), a Hindi reschedule with an unspecified window (`D068`), an unresolved second-vehicle mention (`D077`), a Hindi out-of-range date omitted from the response (`D083`), a repair timing question classified as payment (`D086`), and pickup wording plus an unverified spoken plate for a new customer (`D092`). Mood and urgency are also imperfect on `D064`, `D067` and `D100`. The booking misses are `D066` and `D070`. Their mock slots had capacity and the runner preserved the open tickets for advisor review.

### Live provider and supplemental browser checks

The release web profile ran Groq `openai/gpt-oss-20b`, low reasoning effort and a 600 completion-token cap. A synthetic conversation asking whether a car had reached the collection area after service triggered one real call through the workspace import and polling path. It returned `status_query`, 351 prompt tokens, 79 completion tokens, 0.809 s in the model stage and 7.965 s overall. The direct question “What is the status of my car?” returned `status_query` with zero calls and tokens in 2.455 s. Both produced schema-valid tickets with verified receipts and no reservations. The workspace creation and ticket responses carried `Cache-Control: no-store`.

A separate Chrome check imported the booking fixture, activated **Send to sales**, verified a single history event, and saw the recorded state and history after refresh. The two supplemental local probes ran as `uv run --locked python eval/reports/phase3/live-probe.py` and `node eval/reports/phase3/sales-handoff.mjs`. Their scripts and the raw run artifacts live under ignored output directories.

## Submission handoff

The one-page decision record is in `DECISIONS.md`. The genuine exported Claude Code sessions used for Bayline and exported Codex sessions used for Phase 1 and Phase 2 are still needed. Export this Phase 3 Codex session once it is available. Preserve chronology and replace credentials and personal data with explicit `[REDACTED: credential]` or `[REDACTED: personal data]` markers before including the exports in `ai-logs/`.

README completion and form submission belong to the owner. Stage B is gated on explicit approval and includes the manual Git commit and push handoffs.
