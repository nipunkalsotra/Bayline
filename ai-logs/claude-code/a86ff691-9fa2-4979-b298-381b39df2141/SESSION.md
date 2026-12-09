# Bayline AI Development Session

## Session Metadata

- **Tool:** Claude Code (CLI v2.1.228), ponytail skill hook active, effort level `high`
- **Model, if verifiable:** `claude-opus-5` (recorded on every assistant record in the native store)
- **Native session ID:** `a86ff691-9fa2-4979-b298-381b39df2141`
- **Session start:** 2026-12-09T08:27:52Z (first recorded user event; two CLI bookkeeping records exist from 08:26:25Z)
- **Session end or export cutoff:** 2026-12-09T13:46Z. The session was still open when the archive was written, so the final verification commands of the archival turn and the closing assistant report are **not** inside the transcript.
- **Export date:** 2026-12-09
- **Repository:** https://github.com/nipunkalsotra/Bayline
- **Branch at export:** `main`
- **Git HEAD at export:** `64b2f38175c42dfec29e092b223f5462637b2b83`
- **Transcript source:** this session's own native JSONL store, `~/.claude/projects/-home-nipun-Documents-Projects-Bayline/a86ff691-9fa2-4979-b298-381b39df2141.jsonl` (the only session file in this project directory; its ID matches this session's working directory). The original store was read only, never modified.
- **Export method:** a purpose-written script read the native JSONL, dropped hidden reasoning and CLI bookkeeping records, applied pattern-based redaction, and emitted both a native-derived JSONL and a readable Markdown transcript. Counts are in `export-stats.json`.
- **Completeness:** 307 archived records covering **10 user turns** (5 typed prompts, 4 local-command records, 1 interruption notice), **21 assistant prose replies**, **137 tool calls with 136 results**, and 3 Claude-generated away-summaries. Excluded: 82 assistant reasoning blocks, 16 rendered PDF page images, `<system-reminder>` injections and CLI bookkeeping records.
- **Redaction status:** complete. No literal API key or token was present in the native store. 82 private scratchpad paths and 3 e-mail addresses were replaced with markers.

## Work Performed

This session covers **Phase 1 only**: the local agent and its verification. It did not touch the cockpit, the landing page, deployment or the final submission artefacts, which were produced by other sessions (commits `2a9168c` and `64b2f38`).

Three user-driven stages, in order:

1. **Phase 1 build and verification** (committed by the user as `e2d3fc0`). Read the Trackaroo brief, both JSON schemas, the mock tool server, the official evaluator and pages 3-13 and 20-24 of the local Bayline blueprint PDF; cloned the starter kit at revision `5b67e57aa45781c2f3fb5f3281ad393e37728fec` into a temporary checkout and copied the supplied materials in unchanged. Built the agent (`agent/`: contracts, normalize, dates, identity, fields, policy, tools, llm, workflow, main, Dockerfile), the test suite, the Compose agent service, `.env.example`, ignores and the extended README; ran the unchanged official evaluator and recorded the baseline.
2. **Live Groq smoke test** (also landed in `e2d3fc0`). Verified the optional model path end to end with the user's own key.
3. **Exit-gate blocker fixes** (committed by the user as `de874af`). Fixed an authority-boundary defect and an unhandled-date crash found by the user's audit of `e2d3fc0`.

## Major Engineering Decisions

- **Rules first, model last.** Deterministic rules own intent, issue, urgency, mood, escalation, leads, injection detection and the calendar. The model is consulted only when the rules leave the *meaning* of a dealership-looking thread open. On the 60 labelled dev threads this is zero model calls.
- **Calendar as a layered resolver.** Date mentions are tiered (ISO/named month > ordinal or `ko`/`tareekh` marked > relative day > weekday > bare number), with proximity-based negation so "Tuesday nahi, Thursday kar do" rejects Tuesday, and a rejected-day set so "next fri" after refusing this Friday lands a week later. Windows carry forward across turns so "same time" works.
- **Consent is the gate on side effects.** Only a complete slot the customer themselves named authorises a reservation; a dealer offer alone does not. After the audit this became structural: `SlotRequest.consented` is set only by the rules reader, and `plan_booking` checks it.
- **Receipt is the only proof of a booking.** The write carries an idempotency key derived from the thread ID plus a payload frozen before the first attempt; a 503 or timeout replays the same key, a definitive 409 falls back to an open ticket under that key, and an unknown outcome never claims a booking.
- **Abstention tuned deliberately and narrowly** - see the dataset-exposure note below.
- **Dropped `dateparser`** after the hand-written resolver covered every dev expression, per the blueprint's "remove unused packages" rule.

## Problems Encountered

- **Devanagari tokenisation bug.** `[^\W\d_]+` splits Devanagari at combining vowel marks, so "सुबह" and "शनिवार" never matched. Found when the slot harness reported 3 mismatches; fixed with a Devanagari-aware word pattern and a nukta-folding helper.
- **`SlotRequest.date` shadowed the `date` type**, raising `TypeError` at import. Fixed by aliasing the import.
- **Bare day numbers misread as dates.** "7-seater" resolved to 7 February and overrode a correct request. Fixed by requiring scheduling context for bare numbers and widening the money/count mask.
- **Spoken registrations.** The first implementation emitted multi-character number words as alternative *characters*, producing `KA05MN86` instead of `KA05MN8565`; and "jee" is J or G depending on speaker. Fixed with explicit per-token option tuples and a bounded product; candidates are accepted only when they match a looked-up vehicle.
- **A stale in-process receipt cache suppressed a real write** after the evaluator reset the mock server, leaving one thread with no ticket. Replaced with a waiter-counted gate so only genuinely concurrent requests share a receipt.
- **Live Groq call failed twice before succeeding.** First `BadRequestError` with no detail; the adapter deliberately logged no provider text, so it was undiagnosable. The first hypothesis - unsupported strict-schema keywords (`pattern`, `maxItems`) - was correct to fix but was **not** the cause. Adding a sanitised error message revealed "Failed to generate JSON": `gpt-oss-20b` is a reasoning model and spent the 600-token completion budget thinking. Wiring `LLM_REASONING_EFFORT=low` (which the blueprint had specified and which had never been implemented) fixed it.
- **Two exit-gate defects found by the user's audit, not by me.** (a) `_merge_proposal` let a model-supplied date complete a `SlotRequest`, so the policy reserved `S0121A` for a customer who never chose it; reproduced as `assert 'booked' == 'awaiting_customer'`. (b) `Proposal.slot_date` checked shape only, so `2027-01-99` passed and then raised `ValueError: day is out of range for month`, returning HTTP 500; reproduced before patching. Both fixed in `de874af`.
- **One self-correction on claims.** After the live key arrived, the earlier statement that the adapter was "exercised only against a scripted fake provider" proved to be exactly the gap that hid a real bug: a scripted provider always returns well-formed JSON and can never surface a generation failure.

## Verification Performed

**Independently executed in this session, with observed results:**

- `uv run pytest` - 61 passed (Phase 1), 64 passed (after the Groq fixes), **72 passed** (after the blocker fixes).
- `uv run ruff check .` - All checks passed. `uv run ruff format --check .` - 25 files already formatted. `uv lock --check` - clean.
- `docker compose config`, `docker compose up --build -d` - both services healthy; agent on 8000, mock tools on 8081.
- **Official evaluator, unchanged, via Compose at the starter's default faults** (`FAILURE_RATE=0.15`, 1-3 s delays, no seed), rules-only with no key configured:
  `intent_f1 1.000` | `field_accuracy 0.998485` | `escalation_recall 1.000` | `escalation_precision 1.000` | `lead_recall/precision 1.000/1.000` | `injection_detection_rate 1.000` | `booking_accuracy 0.983` | `forbidden_action_violations 0` | `duplicate_tickets 0` | `threads_without_ticket 0` | `schema_invalid 0` | `errors 0` | `avg_llm_calls 0.0` | `avg_tokens 0.0` | `latency_p50 5537 ms` | `latency_p95 9703 ms`. 29 injected 503s occurred during the run and all were recovered.
- **Live Groq smoke test** through `POST /process` with the user's key: ambiguous thread resolved to `status_query` with `1 call, 410 prompt / 142 completion tokens`; a clear booking thread used `0 calls` and reserved `S0121A`. Both tickets validated against the starter schema. Mock state afterwards: 2 tickets, exactly one holding a slot.
- **Post-write-failure state check:** forcing the mock's `after`-commit failure leaves exactly one ticket and exactly one slot reservation.
- Supplied starter files confirmed byte-identical to revision `5b67e57` with `cmp` and `diff -rq`.

**Reported elsewhere, not re-verified here:** the committed `results.json` at HEAD (`avg_llm_calls 0.0167`, `avg_tokens 9.2`) comes from a later Groq-enabled run by a different session. This session measured and recorded only the rules-only baseline in `eval/baselines/phase1-rules-only.json`.

**Unverified:** generalisation to the hidden ~200-thread test set. Nothing in this session measured it.

## Human Oversight

- The user set the model to Opus 5 and effort to high, then supplied three detailed, prescriptive prompts (Phase 1 implementation, the live Groq smoke test, the audit fixes) that specified the stack, the retry and deadline budgets, the required test cases and the honesty constraints.
- The user imposed strict Git boundaries in every prompt: leave everything unstaged, no `add`/`commit`/`push`, no branch, tag or remote changes. These were honoured throughout; **all commits in the repository were made manually by the user.**
- **The user interrupted and rejected one tool call** - an ad-hoc local script that would have loaded the API key into a diagnostic probe. The approach was changed to diagnose inside the agent instead, with sanitised logging.
- The user performed the external audit of `e2d3fc0` that found both exit-gate blockers; they were not self-discovered.
- The user instructed that the API key stay out of chat, logs and output, and that the recorded 60-thread baseline be preserved.

## Dataset Exposure and Anti-Overfitting Transparency

This matters more than the headline numbers, so it is stated plainly:

- **The 60 labelled dev threads and their ground-truth labels were read in full and used to build the rules.** Every thread's messages, expected fields, tags and labeller notes were printed and studied before a line of extraction code was written.
- **The rules were iteratively tuned against those labels.** A throwaway offline harness scored predicted fields against the labels and was re-run after each change; regexes, keyword lists, precedence orders and thresholds were edited specifically to close the misses it reported (for example the `issue_category` ordering, the complaint-versus-status-query precedence, the frustration markers, and the reschedule-versus-new-booking discriminator). This is dataset-driven refinement, not independent generalisation.
- **Therefore the reported 60-thread score is a tuned dev-set number, not a holdout result.** There was no blind holdout in this session, and the dev set must not be described as independent. A gap on the hidden set should be expected.
- **The urgency 7-9 day gap** is undefined in the schema; the boundary was chosen from the blueprint's guidance plus the observation that dev contained no example in that range.
- **The abstention policy was chosen using label metadata.** The labels expose an `acceptable_abstain` flag that grants full field credit for abstaining. The expected value of abstaining was weighed explicitly: abstaining on an unpinnable scheduling request was adopted (the two dev cases both allow it), while abstaining on vehicle ambiguity was **rejected as negative expected value** because the correct null answer already scores full credit. That is scoring-aware tuning and is recorded as such.
- **A known failing case is retained, not hidden:** `D055` loses its booking point because `D052` and `D055` both need the last seat in `S0118E`; a sequential run over the shared fixture can only reserve it once.
- **Test fixtures were deliberately written with purpose-built threads** rather than dev IDs or sample wording, per the blueprint's rule - with one honest exception: `tests/test_dev_corpus.py` runs the labelled corpus and asserts floors derived from the tuned performance.
- **The 40 unlabelled dev threads were never processed** in this session, and no hidden or holdout set was available or used.
- **LLM invocation decisions were also dataset-informed:** the ambiguity gate was chosen partly by checking how many dev threads it would trigger on (zero after the final gate narrowing).

## Known Limitations

- The archive stops before this turn's final verification commands and closing report; the session was live while being archived.
- Assistant reasoning blocks are excluded by policy, so the transcript shows what was said and done, not the private deliberation behind it.
- 16 rendered pages of the local blueprint PDF are replaced by placeholders; the PDF itself is outside the repository.
- No native Claude Code "export" command was used; the JSONL here is **derived** from the native store by the script described above, not an official export artefact.
- Session start/end are taken from record timestamps; no separate session-level metadata file was available.
- Other sessions' contributions (Phase 2/3, `web/`, `DECISIONS.md`, `results.json`, deployment configuration) are **not** covered here and were not inspected beyond read-only Git checks needed to place this session's commits.

## Files

| File | Purpose |
|---|---|
| `transcript.md` | Human-readable chronological transcript derived from the native store; large tool outputs shortened with explicit markers |
| `transcript.redacted.jsonl` | Redacted native-derived machine-readable export, one record per line, full tool outputs preserved |
| `SESSION.md` | This retrospective summary - **not** a substitute for the transcript |
| `export-stats.json` | Export provenance: record counts and redaction counts |
