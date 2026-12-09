# Phase 3C independent audit

## Release assessment

**APPROVED WITH DOCUMENTED LIMITATIONS for the audited backend.** The original restored Phase 3C had working extraction, receipts and tests, but made real mock reservations from unsupported requests. The audit corrected the reproduced paths and retained the existing typed extraction, workflow, tool client, and workspace architecture. A sealed independent evaluation remains pending.

## Baselines and scope

| Arm | Source |
| --- | --- |
| A | `c6d76cb3633fffc819301be8b3fecc357b2ad665`, archived into a disposable directory |
| B | Original restored uncommitted Phase 3C, 260-file SHA-256 manifest digest `651104c603a47ad059dadc7e6add52998f63e96e8e229cfd2879b17ce0497739` |
| C | Audited working tree as measured below. Runtime source digest recorded with the score artifacts |

The digest of each runtime manifest is SHA-256 over the sorted path-to-file-SHA-256 mapping in compact JSON. The locked dependency digest is `a2014448b038d7bb05a72fcbc8cebc418f5f02317eaf55d9cff3e636b4`. Audit tools used Python 3.12.13, uv 0.12.19, FastAPI 0.166.0, Pydantic 2.14.4, HTTPX 0.29.0, Groq SDK 1.7.0, Ruff 0.17.6, pytest 9.2.0, and Docker Compose 5.1.3. The agent image uses Python 3.12 from the checked-in Dockerfile. The restored snapshot excluded ignored local credentials and private AI logs. The blueprint found locally had SHA-256 `b05018997e499b4e91edce5cedea2855f1ea2539d29d36bffd3b3024bfe09518`.

The public assignment and schema govern the grading route. The local master blueprint specifies explicit carry-forward, exact source evidence, two isolated HTTP profiles, and the 95-second internal deadline. Upstream contains 175 paths at the pinned commit. The comparison mapped upstream README to Bayline's `STARTER_README.md`. The 173 byte-identical paths include the brief, schemas, data, labels, scorer, runner, and mock service. The pre-existing extensions to `.gitignore` and `docker-compose.yml` account for the other two. Neither changed in Phase 3C. [Official starter revision](https://github.com/PratyushMishra-2nd/Trackaroo_Starter_Kit/tree/5b67e57aa45781c2f3fb5f3281ad393e37728fec)

## Review and exposure

The review started from the official response fields and tool action contracts. The audit examples were written as original synthetic customer turns. Expected reservations specify actual slot date and window. Each isolated scenario resets only the evaluator's in-process mock state and verifies its stored ticket. Several cases specify only fields that distinguish the intended behavior. Variants test input transformations and meaning changes. Code changes followed reproduction on the preserved original. The audit then reran the original development suites, the new scenarios, and the official seeded evaluator.

| Data | Exposure |
| --- | --- |
| 60 official labelled threads | Available throughout development |
| 21 reused unlabelled threads with Bayline labels | Used in Phase 3 and Phase 3C refinement |
| 115 reported synthetic scenarios | Written by the original Phase 3C implementation session |
| 104 audit scenarios and 29 variants | Written independently of the original pack. Their labels were visible to this auditor during fixes |
| Remaining 19 official unlabelled threads | Exposure unknown |
| Sealed final evaluation | Pending. No separated evaluator or sealed final pack was available |

## Material findings and corrections

| Severity | Path and symbol | Reproduction, cause and impact | Correction and verification |
| --- | --- | --- | --- |
| P0 | `agent/extraction/conversation.py` · `_read_customer_turn`, `_read_dealer_turn` | Negated or hypothetical requests, availability questions, unrelated clauses, multiple windows, and same-turn confirmation deferrals reached a real reservation in B. The general request-marker and turn fallback combined dates and windows without establishing authority. An unrelated invoice follow-up also exposed a cross-request booking during audit development. | Require operative requesting or accepting evidence. Disable neutral date borrowing, block competing candidates, keep affirmative and withdrawn clauses distinct, and separate service requests from administrative tasks. Dealer offers need an available single pair and clear assent. The audit pack and variants exercise both sides against stored mock state. |
| P0 | `agent/extraction/conversation.py`, `agent/extraction/dates.py` · `_candidates`, `date_hits`, `window_hits` | A conflicting weekday, mismatched month or year, invalid numeric components, or the word “am” in “I am” could choose an available but unrequested seat. Dotted numeric dates and a.m. were split into fragments. | Reject contradictory calendars, protect complete explicit tokens from partial interpretations, parse standardized date forms with explicit years, and require a real clock to infer a window from AM. Added invalid, leap-year, month and year rollover, UTC reference, and no-window regressions. |
| P0 | `agent/extraction/evidence.py` · `build` | Two messages sharing an ID let a dealer's text overwrite the customer's view. B produced a booked ticket from the dealer's instruction. | Exclude ambiguous source IDs from automatic attribution, preserve a valid response, withhold the reservation, and flag human review. The regression checks the server-side write. |
| P0 | `agent/workflow.py` · `_write_ticket`, `_apply_receipt` | A repeated thread ID with revised date and time returned the first write's receipt as proof for the new request. | Preserve the original receipt ID, compare its slot with the currently requested slot's lookup, withhold mismatched confirmation, and mark review. Replays and distinct concurrent contenders still write exactly one ticket per thread. |
| P1 | `agent/llm.py`, `agent/workflow.py` · `Proposal`, `ground`, `_reconcile` | B treated a verbatim substring as semantic proof. A simulated neutral request for guidance could escalate as angry. Required keys and one enum were under-validated, and unsolicited model urgency could overwrite the computed deadline. | Strict typed JSON, exact unique quotes in operative clauses, field-specific signals and retraction checks, and question-limited reconciliation. Confirmed identity, deterministic booking, and escalation precedence stay authoritative. Existing tests that asserted acceptance from unrelated or differently cased evidence now test the actual contract. |
| P1 | `agent/extraction/fields.py` · `resolve_sales_lead`, `resolve_escalation` | A purchase in past tense and a negated exchange produced leads. An explicit review threat and a brake failure expressed as “not working” could miss escalation. | Require acquisition context, honor retraction and provenance, and handle negation inside a real safety fault. A repair must refer to the active safety concern to clear it. Tests cover positive reviews, unrelated legal language, past faults, complaint versus purchase, and four lead categories. |
| P1 | `agent/extraction/identity.py` · `collect_evidence`, `resolve_vehicle` | B selected the first registration even after an explicit correction and missed dictated individual letters. Unrelated named vehicles could dominate a verified service subject. | Favor recent corrected plates, support individual spoken initial letters, prefer verified matches attached to the active booking, and preserve weak aliases as lookup selectors. A cross-number partial correction needs an exact matching verified plate before reserving. |
| P1/P2 | `agent/extraction/spans.py`, `agent/workflow.py` · `analyse`, `_collect_evidence` | Per-character normalization lost canonical equivalence. Start-only offset maps could misplace expanded folds. Accepted dealer proposals lacked a reliable attributed slot trail. The first narrow-quote revision also broke the existing workspace evidence-card fixture. | Track source starts and ends through normalization and case folding. Retain a single contextual card when date and window share a clause, use distinct source spans otherwise, and attribute dealer offers and customer acceptance separately. Verify Python and JavaScript slicing with emoji, combining marks and expanded case folds. |
| P2 | `agent/llm.py`, `agent/tools.py`, `agent/workflow.py`, `agent/contracts.py` | Semaphore wait could count an undispatched attempt and consume the write reserve. SDK and HTTPX timeouts alone did not bound everything. Grading accepted numeric or timezone-free timestamps. | Deadline-aware semaphore and tool/request timeouts, actual dispatch counting, bounded provider retry, and aware thread times. Missing usage stays visible in the workspace. |

The focused audit tests originally produced 12 failures on B. Subsequent base measurements found 14 wrong reservations among 58 labelled booking cases. The earliest progress count of 13 omitted one cross-vehicle case. The full report uses the final enumerated counts.

## Anti-overfitting and provenance

| Production risk | Review and disposition |
| --- | --- |
| Fixture IDs, expected answers, development dependencies | Scanned production and deployment sources for dev paths, fixture-style identifiers, labels and test imports. The grading and Render build contexts omit the evaluation and test trees. No direct answer leakage was found. |
| Sales vocabulary that implies a classification | “Exchange,” “new car,” upgrades and related words need a substantive enquiry or acquisition context. Checked purchase, existing accessory failure, an old purchase, a dealer offer, a third-party speaker and a later rejection. Generic service vocabulary and vehicle model names remain domain knowledge. |
| Product model names and aliases | Removed a speculative spelling-to-variant promotion. Model and family strings still cover a finite dealership vocabulary. Verified data decides the canonical model for weak aliases such as XUV, Innova and Scorpio. |
| Character-distance thresholds | Original values were 6/12 for local negation and 2/14 for local past. They remain linguistic heuristics for residual extraction. Booking adds action-predicate and clause checks, handles ineligible dates before pairing, and checks the relation between a correction and its source. The remaining distances are sensitive to transcript punctuation and unusual word order. |
| Single-case vocabulary | No sample IDs, expected decisions or exact audit sentences entered runtime. The exact-example comments describe generic grammatical cases. Sales, complaint and issue regexes still need coverage for unseen phrasings. |
| Global state and tuning switches | The temporary in-process receipt gate is keyed by thread and released. Workspace IDs scope write keys. `LLM_ROUTING=always` is an explicit measurement setting. The default route is uncertainty-based and uses no shared cross-thread learning. |
| Borrowed work | Inspected IncogRx at the commit in the attribution record. The repository had no licence file at that revision. Bayline applies the concepts of protected text spans, normalization, graded evidence, contradiction checks and contrastive tests in the dealership domain. The audit copied no IncogRx source. A 28-token scan found no shared source windows between the runtime and the compared IncogRx package. Existing attribution remains in place. [IncogRx revision](https://github.com/Nikitha1727/IncogRx/tree/2a521e6556332d3aec56434d5e987ece054cabb1) |

The original Devanagari failure mechanism is reproducible because Python treats vowel signs as combining marks and `\b` can fall inside a word. Nuktas in regex source can also disagree with the normalized input. Verification exercised Devanagari and nukta variants at the API, ASCII and Indic/Arabic-Indic digits, spoken days and plates, Hindi negated booking, mixed-script offsets, and cross-channel ordering. This confirms the mechanisms and tested behavior. The historical counts of 77 and 29 were not used as correctness criteria.

## Audit development results

| Arm | Base intent macro F1 | Base selected-field accuracy | Base lead P/R | Base escalation P/R | Base booking | Wrong reservations | Base abstentions |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: |
| A | 0.5556 | 0.5345 | 0.3846 / 0.8333 | 0.5000 / 0.8000 | 0.5690 | 20 | 11 |
| B | 0.7778 | 0.7931 | 0.5556 / 0.8333 | 1.0000 / 0.8000 | 0.7241 | 14 | 23 |
| C | 1.0000 | 1.0000 | 1.0000 / 1.0000 | 1.0000 / 1.0000 | 1.0000 | 0 | 34 |

| Arm | Variant selected-field accuracy | Variant booking | Wrong reservations | Variant abstentions |
| --- | ---: | ---: | ---: | ---: |
| A | 0.5000 | 0.6154 | 6 | 2 |
| B | 0.2500 | 0.7692 | 3 | 3 |
| C | 1.0000 | 1.0000 | 0 | 4 |

The 104 base scenarios include 12 explicit intent labels, 58 selected field assertions, 58 booking labels, 15 lead labels and 13 escalation labels. The 29 variants include 26 booking checks and four selected semantic assertions. The variant pack contains no explicit intent labels and insufficient positive lead labels for recall. C wrote one valid ticket per case, booked exactly 17 base and 19 variant cases among the booking-labelled groups, and made zero provider calls. The figures measure the actual exposed assertions. They do not measure full-schema semantic accuracy across all 133 cases. Dataset SHA-256 `0cb6007e92a427cd7ef4922b78805995999c02f6095018a73f70fedc1b8ed6d0`.

### Reused development runs

| Arm | 21-thread intent macro F1 | Field accuracy | Booking accuracy | Lead P/R |
| --- | ---: | ---: | ---: | --- |
| A | 0.8000 | 0.9104 | 0.9048 | 0.667 / 0.667 |
| B | 0.9677 | 0.9537 | 1.0000 | 1.000 / 1.000 |
| C | 0.9677 | 0.9740 | 1.0000 | 1.000 / 1.000 |

The reused slice runs were rules-only. Both B and C reserved 8 of 21. C reported one abstention compared with two in B. Intermediate snapshots missed three legitimate requests in this slice. Contrastive tests recovered a clear Hindi acceptance, a verified cross-number correction split across clauses, and a correctly scoped deferral. Existing uncertainty in mood and forwarded issue context remains. On the 115-case pack, A scored 0.8510 intent F1 and 0.8964 field accuracy with four wrong reservations. B and C both reproduced the original perfect scored fields with zero unauthorized reservations and duplicates. The old throughput comparison on 21 exposed threads measured 0.0476 versus 1.4286 model calls and 47.7 versus 301.7 tokens per thread, about 30× fewer calls and 6.3× fewer tokens. These are historical results from B and are separate from the audit's rules-only results.

## Official 60-thread development evaluation

The unchanged runner and scorer ran with fresh mock state, 15% failures and 1–3 seconds of delay. All six scored comparisons used rules-only mode. Seed 42 was chosen in advance for the root artifact. The reported runner latencies include the local tools and retries.

| Arm | Seed | Intent F1 | Field accuracy | Booking | Tickets / reservations | Abstentions | p50 / p95 ms | Max ms |
| --- | ---: | ---: | ---: | ---: | --- | ---: | --- | ---: |
| A | 42 | 1.0000 | 0.998485 | 0.9833 | 60 / 20 | 2 | 6099 / 10993 | 13875 |
| A | 7 | 1.0000 | 0.998485 | 0.9833 | 60 / 20 | 2 | 5941 / 9995 | 12425 |
| B | 42 | 1.0000 | 0.998485 | 0.9833 | 60 / 20 | 2 | 5932 / 11020 | 12650 |
| B | 7 | 1.0000 | 0.998485 | 0.9833 | 60 / 20 | 2 | 5369 / 10356 | 13527 |
| C | 42 | 1.0000 | 0.998485 | 0.9833 | 60 / 20 | 2 | 5974 / 10415 | 13747 |
| C | 7 | 1.0000 | 0.998485 | 0.9833 | 60 / 20 | 2 | 5815 / 9814 | 13870 |

Each arm returned valid schema output and had `tools_checked: true`. All six runs had zero duplicate or missing tickets, zero labelled forbidden writes, zero receipt mismatches, and no processing or schema errors. Escalation and lead precision/recall were 1.0 and the rules-only runs dispatched zero model calls. The historical B hybrid telemetry of 0.05 calls and 31 tokens per thread remains a reported prior result. The comparable audit runs deliberately exclude the provider to avoid sending starter conversations. [Machine-readable measurements](independent_audit_metrics.json)

Runtime source hashes are `8466b015867ddf4928ff52f6c41a6f381116de29a217afa66d142d6e9854ff94` for A, `deacd1542f53c70b07d5730f358e361429060bc28cedb14813f6c1eec3a4cbe5` for B, and `1709ed0cb78f83f680897c1fb9787679d70fa1325135a5ae76ee06011d7ea745` for C.

## Provider smoke and regression verification

Groq `openai/gpt-oss-20b` was exercised only with synthetic inputs using the existing local development configuration. The first sandbox run timed out. In the permitted network run all three initial responses returned valid structured output and usage. The supported status-query quote included its terminal question mark and was rejected by the initial clause check. A fourth response reproduced that issue. After correction, one final request accepted the exact sentence and grounded the intended status query. The provider reported 616 prompt and 213 completion tokens. The adapter rejected or ignored unrelated fields. This verifies the wire adapter on the tested path and provides no live population accuracy estimate.

| Check | Final result |
| --- | --- |
| `uv run --locked pytest` | 296 passed, including grading, provider-adapter, contention, Unicode, workspace and recovery cases |
| `uv run --locked pytest mock-tools/tests` | 19 passed. The sandbox stalled in the unchanged TestClient, so this ran outside it |
| `uv run --locked ruff check .` | Passed |
| `uv run --locked ruff format --check .` | Passed |
| Grading network preflight | Health 200, workspace route isolated, invalid body 422, exact ticket schemas across seeded runs |
| Existing web compatibility | `npm ci --ignore-scripts --offline --no-audit` and `npm run typecheck` passed in the disposable snapshot |
| Packaging | Built grading with `agent/Dockerfile` and built the existing Render Dockerfile locally |

This audit tested pre-write and post-commit failure, exhausted lookup and availability, idempotent recovery, final-write deadline, concurrent write contention, duplicate workspace import, live provider failure handling and exact API contract. Browser integration for Phase 4B and the production deployment remain separate.


## Cockpit integration

- Use `POST /api/workspaces`, then authenticated `POST /api/threads`. Poll the returned run by ID. An in-flight duplicate joins the original run and a completed duplicate loads the same ticket.
- Render the official nested `ticket` and separate `confirmed_slot`. Display `requested_slot` and `booking.ticket_id` independently. A receipt can confirm a ticket without reserving a seat.
- Highlight by `message_id` and half-open `start`/`end` UTF-16 offsets against preserved source text. Several quote entries can describe one field. Dealer data can identify an offered slot and only the customer's entry evidences consent.
- Post handoffs to `/api/tickets/{ticket_id}/handoffs` with destination `manager` or `sales`. Sales requires verified evidence. Handoffs are scoped and idempotent. Preserve the original service ticket.
- Use `needs_review` and `ticket.needs_human` along with escalation and booking status. Use stage durations, tool attempts, and `model_usage_available` to distinguish counted attempts from reported tokens. The existing backend workspace tests and frontend TypeScript check passed.

## Remaining limitations and sealed handoff

Residual syntax heuristics include finite transliteration and vehicle dictionaries, word-distance scoping, implied complaint severity, implicit purchases and poorly segmented voice text. Ties in multi-vehicle or multi-party conversations can require an advisor. The public audit pack was available during fixes and is intentional regression data. It cannot establish hidden-set performance. Full integrated Phase 4B Playwright and production frontend deployment were outside this audit.

A separate evaluator should receive only the public brief, schemas, tool contract and scenario coverage requirements. They should freeze their own scenario and label files, record hashes, and keep the files private until after the release runtime digest is fixed. Use fresh local tool state, evaluate actual writes along with tickets, and record failure configuration, provider, latency, and abstention. If a resulting defect prompts code changes, treat that pack as exposed and use another sealed evaluation for any blind claim.

## Reproduce

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv run --locked pytest mock-tools/tests
uv run --locked python eval/independent_eval.py
uv run --locked python eval/synthetic_eval.py --json
uv run --locked python eval/phase3_audit.py prepare-holdout /tmp/bayline-new-audit-holdout
uv run --locked python eval/devrun.py --threads /tmp/bayline-new-audit-holdout/threads \
  --labels /tmp/bayline-new-audit-holdout/labels --out /tmp/bayline-new-audit-holdout/outputs --json
(cd web && npm ci --ignore-scripts && npm run typecheck)
```

For the official run, make one Compose override per seed and choose unused loopback ports and a distinct project name. The seed-42 configuration below gives the addresses used in the commands. For seed 7, change the seed and both published ports.

```yaml
services:
  mock-tools:
    environment:
      SEED: "42"
      FAILURE_RATE: "0.15"
      MIN_DELAY_MS: "1000"
      MAX_DELAY_MS: "3000"
    ports: !override
      - "127.0.0.1:21245:8081"
  agent:
    environment:
      APP_PROFILE: grading
      LLM_API_KEY: ""
    ports: !override
      - "127.0.0.1:21244:8000"
```

 Keep `FAILURE_RATE=0.15`, `MIN_DELAY_MS=1000`, `MAX_DELAY_MS=3000`, set `SEED` to 42 or 7, select the grading profile and set `LLM_API_KEY` empty for like-for-like rules-only comparisons. Run the starter scripts on that instance and check the scorer with the same tool URL.

```sh
docker compose -p bayline-audit-c42 -f docker-compose.yml -f /tmp/bayline-c42.compose.yml up --build -d --wait
uv run --locked python eval/run_dev.py --agent http://127.0.0.1:21244/process \
  --tools http://127.0.0.1:21245 --threads dev/labelled/threads --out /tmp/bayline-c42-outputs
uv run --locked python eval/score.py --outputs /tmp/bayline-c42-outputs \
  --labels dev/labelled/labels --tools http://127.0.0.1:21245 --json
docker compose -p bayline-audit-c42 -f docker-compose.yml -f /tmp/bayline-c42.compose.yml down
```
