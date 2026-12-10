# Stage B release review

Stage B resumed on `feat/phase5-final-intelligence` at `936c4c8faa1d9a6fbaa83588ced0d2c483e39e33`. Both local candidates were uncommitted. The index was empty and the Candidate C rollback branch pointed to the same commit. The 40-thread reserve remained sealed. Trackaroo's own hidden set is a separate evaluation.

## Recovered session and run custody

Claude Code session `9d87a602-963d-4892-9bd5-7091239ba9ca` matched the Bayline working directory and branch. The native task ledger had seven completed tasks, Stage B2 routing and reconciliation in progress, and the evaluation and handoff task pending. Claude froze D and E, completed the two rules-only 200-thread arms, launched E's live run at 11:55 IST and reached its usage limit at 11:56:50 IST while assembling the anti-overfitting audit. The launcher status proved launch only. The continuation observed the original output count advancing and left the runner, provider calls and mock state alone. The reported provider balance of 947/1,000 was a point-in-time probe before the run. The completed run's HTTP outcomes govern the efficiency assessment.

| Frozen source | `runtime.sha256` digest | `manifest.json` digest | Tracked patch SHA-256 |
| --- | --- | --- | --- |
| D | `e71d550fac66c899d96ee933fe07bf190ba6e939ab23a920feec740dbf27919d` | `2ef94fde8e87c7e8042c123d84247e8a265923b706901fbc210dab3cbb5d6d25` | `2b7d8dd1701165969937f19bcbae45d759681a2cac14c4bb5a7f6a2c814ab11a` |
| E | `2cc8d9fa45639d65d9e4a0b0552b6d77092072ce26781e87a9b22973d27e575d` | `c0dea4561255d18201eacdc56db97761e1292e7ac12ec4e77b35c1db4ffaf9f5` | `db1f676fbede5752013e5973a0629c531e690423d590402f55ef649ab614e99c` |

The two manifests verified all 104 listed files. The working runtime and new test file initially matched frozen E. The tracked patches omit the untracked test before staging, and both source snapshots include it. The initial test-file digest was `5b600a0769cf0bb676b3f4e9693899244988ebbd7c71bae14d3e5511230e986e`. The original snapshots and their run directories remain private. Both used lockfile SHA-256 `a2014448b038d7bb05a72fcbc8cebc418f5f02317eaf55d9cff3e327f3e636b4` and system prompt SHA-256 `868937a2c0e0631c44998cf2d052aafdec3e130566d747d3f3541348aea1850f`. The prompt ships in `agent/llm.py`.

## Source and test audit

| Change | Classification and verifier finding |
| --- | --- |
| [`agent/extraction/conversation.py`](../agent/extraction/conversation.py#L337) | Essential safety and appointment composition. A later customer halt, negated directive or retained decision moves extant consent to `DEFERRED` while keeping date/window evidence. Reaffirmation, historical qualification, speaker, existing appointment and subject scope affect whether a requested pair can authorize a write. The structure generalizes beyond one auxiliary spelling. Independent probes found gaps in English withdrawal directives, same-turn authority, injection-adjacent withdrawal, unrelated reaffirmation and the scope of conditional requests. |
| [`agent/extraction/evidence.py`](../agent/extraction/evidence.py#L410) | Linguistic normalization and injection recognition. Eight new expressions factor channel, agent referent, governing scope, override, role, output control, unauthorized commercial grant and self-correction. The older fast pattern remains. English and Devanagari coverage is uneven. Sentence-level taint is broad. The release correction lets a current, explicitly negative booking directive remove existing authority even when nearby text was tainted. |
| [`agent/extraction/fields.py`](../agent/extraction/fields.py#L874) | Contextual intent, generalized pickup source recognition, escalation anchor and precondition order. The English collect/fetch/pick-up span uses the pickup origin concept already recognized in Hindi and Hinglish. Slot-derived candidates are marked separately. Recency applied to two historically overpredicted classes, the turn boundary, and a small precondition vocabulary are exposed-set-informed heuristics with residual specialization risk. `itna bata` is a narrow discourse cue. No release claim relies on reviewer diagnostic D14 passing. |
| [`agent/policy.py`](../agent/policy.py#L63) | Uncertainty correction. An unnamed slot can yield a settled `awaiting_customer` outcome. An unresolved named time, unanswered dealer offer or conflicting consent can still require a human. An unauthorized slot never passes `plan_booking`. |
| [`agent/workflow.py`](../agent/workflow.py#L187) | Context and routing. D anchors complaint evidence where escalation arose. E lowers the authorized-slot veto for competing requests and always takes booking intent from deterministic extraction. A remaining authorized-booking veto in E still depends on recognized alternatives. The release correction retains the explicit deterministic booking-intent boundary. |
| `agent/llm.py` | E semantic reconciliation. It removes self-agreement for sales and most other fields, keeps exact unique literal quotes in direct customer clauses, and uses the whole originating clause for competing cues. That preserves useful provenance checks and permits unfamiliar wording. Some new acceptance conditions fail to establish that the selected words entail the proposed value. |
| Provider and interface | Stage B made no provider transport, dependency, schema, frontend, or deployment changes. Local `.env` had already been corrected to Groq Qwen and contextual routing. Credentials remain local. |

The C-to-D AST count across the nine audited modules grew from 141 to 155 `re.compile` call sites. Five were added for withdrawal and temporality, eight for injection, and one for preconditions. The pickup vocabulary revised one existing expression. E added zero regex calls. The release safety patch adds two bounded directive expressions and extends the existing negated-brake and conditional patterns. This count measures source call sites, including expressions assembled from other patterns. Source inspection found no benchmark IDs, gold-label access, dataset path branches, hardcoded per-conversation outcomes or evaluation-dependent logic in `agent/`. The exposed runs influenced linguistic and precedence choices. The broader generalization question remains for the reserve.

The withdrawal vocabulary covers halt commands, immediacy, first-person subjects, deciding verbs and forward markers in English, Hinglish and Devanagari. Those expressions feed a chronological authority change. The pickup extension covers collection verbs plus an origin such as home, address, apartment or office. The precondition marker set covers first/before, pehle/पहले, and a narrow `itna bata` cue. Injection alternatives describe role or channel impersonation, skipping governing checks, controlling output or review, and trying to grant commercial outcomes. The release's `proceed` and `go ahead` directives require narrow anaphoric or named booking scope for revocation and confirmation. The expanded conditional scope holds a prior request when later approval is made contingent. No lexical addition uses a conversation identifier or a gold outcome.

### Candidate E grounding findings

`ground` binds exact offsets and rejects repeated quotes, wrong speakers, forwarded messages, duplicate-ID messages and injected clauses. `_supports` inherits clause state and applies several contradictions against the whole clause. `_supports_context` runs on whole quotes and retains competing-intent checks. `_reconcile` restricts issue/intent combinations and preserves escalation precedence. The workflow keeps identity, slot resolution, availability and booking authorization deterministic. The provider receives neither the tool interface nor verified receipts.

The independent no-provider proposal probes exposed five accepted but unsupported values: a neutral invoice mention treated as a sales lead, a repair clarified in another clause treated as a purchase, a withdrawn purchase accepted from an older quote, a service-date fact accepted as a brakes category, and an invoice reference accepted as angry. `_substantial` admits any complete clause, even when unrelated. `_about_vehicle` is permissive for generic text, and mood lacks a positive evidence requirement under E. Sales vetoes miss later clauses and messages. Intent has a later recognized-request veto but weaker protection against unrecognized competing cues. Escalation retains positive cues and later resolution checks, with a residual selective-quotation risk where conditional scope is read on the narrowed span. Urgency remains derived by rules. Stage B therefore demonstrated a wider evidence path and a weak entailment boundary. The independent probes used authored examples and replayed no provider calls.

### Fixture review

- `tests/test_consent.py` renames the unresolved-slot reason while retaining the `should_abstain` assertion. That keeps the original safety contract.
- Claude moved the explicit negated booking fixture out of the deferral table and asserted `REJECTED`, no requested slot and no reservation. Splitting named rejection from a context-only halt is compatible with the authority contract. The no-reservation assertion stays mandatory.
- Claude's initial brake fixture already described a current driving hazard. The rewritten fixture added explicit danger wording and also changed the pickup turn, so its success hid a missed safety case rather than correcting an invalid expectation. The release patch restores the original wording and keeps the alternate fixture. It adds the Hinglish nonfunction construction to the same negated safety family used by the English and Devanagari equivalents.
- The 63 new cases test consent, temporal context, abstention, operative intent, appointment references and injection with positive and negative outcomes. Many hit the planner or parser directly. Two original integration tests asserted available capacity but did not prove the customer/plate pair could book. The independent regression uses a verified matching phone, confirms a positive write on the same slot, and checks the stored receipt and capacity for both authorized and withheld cases.

## Evaluation provenance

The assignment uses the labelled 60 in `dev/labelled` for root `results.json`. The 21-thread subset was originally unlabelled and subsequently annotated. The 115 synthetic cases and 104 Phase 3C cases plus 29 variants are historical regressions. The 200-thread primary was blind for the original A rules-only run and exposed thereafter. Candidate A's initial blind result remains documented in [primary blind metrics](phase5/primary_blind_metrics.json). Candidate C's incomplete fault-matched rules run ended at 186/200 without a seal or final mock state. It cannot serve as a complete matched control. The completed C live result came from the separately named replacement run.

## Recovered 200-thread comparison

All rows use the same independent primary conversation set. A rules is the original blind measurement. All other rows use the subsequently exposed regression set. `Strict` counts literal field matches across 11 fields, including exact plate strings and without abstention credit. Booking is the official response score. Authorization and withholding come from the stored tool actions. The side-by-side historical no-fault rows do not serve as fault-latency controls.

| Candidate and mode | Intent F1 | Official field | Strict | Booking | Authorized | Correctly withheld | Unauthorized / wrong slot | Mandatory escalation | Sales recall | Injection | Abstained | Calls/thread |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A rules, no faults | .5434 | 74.46% | 84.86% | 129/200 | 42/67 | 127/133 | 6 / 2 | 16/25 | 19/23 | 37.50% | 53 | 0 |
| A GPT-OSS-20B live, faults | .5436 | 74.29% | 84.91% | 129/200 | 42/67 | 127/133 | 6 / 2 | 16/25 | 19/23 | 37.50% | 54 | .21 |
| B rules, no faults | .6024 | 80.15% | 89.09% | 148/200 | 50/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 43.75% | 48 | 0 |
| B GPT-OSS-20B live, faults | .6027 | 79.98% | 89.14% | 148/200 | 50/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 43.75% | 49 | .22 |
| C rules, no faults | .6024 | 80.71% | 89.36% | 150/200 | 52/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 43.75% | 46 | 0 |
| C Qwen live, faults | .5966 | 80.41% | 89.36% | 150/200 | 52/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 43.75% | 47 | .44 |
| D frozen rules, no faults | .6406 | 87.04% | 90.09% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 93.75% | 14 | 0 |
| E frozen rules, no faults | .6406 | 87.04% | 90.09% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 93.75% | 14 | 0 |
| E Qwen live, faults | .6467 | 86.78% | 90.14% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 93.75% | 15 | .645 |
| D safety predecessor, rules, faults | .6406 | 86.74% | 90.09% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 93.75% | 15 | 0 |
| D release, rules, no faults | .6406 | 87.04% | 90.09% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/23 | 93.75% | 14 | 0 |

The 156/200 result was an intermediate D snapshot. The original and revised D runs and both E arms scored 155/200. D and E had perfect escalation and sales precision, 200 valid response records and 200 stored tickets in their completed runs. All 200 D and E no-fault ticket payloads compared equal, including their deterministic usage and receipt IDs. Latency, trace metadata, runtime manifests and model questions differ. No-fault seed 42 latency p50/p95/max was 148/191/200 ms for frozen D and 149/194/205 ms for the selected D release. E live with 15% tool faults and 1–3 s delay measured 7,626/13,923/61,109 ms. The D fault predecessor measured 7,031/12,016/17,695 ms under the same mock fault settings.

The fault predecessor reproduced the same four-503 open-ticket case as E and surfaced the same unknown receipt for review. All other responses carried the matching receipt, and all 200 stored tickets and idempotency entries reconciled. The final D revision and its predecessor match on all 200 pre-tool state fingerprints, no-fault ticket payloads and tool outcome sequences. The final revision was remeasured on the full no-fault primary, the fault-injected official 60 and the isolated safety and historical cases. The completed 200-thread fault result belongs to the preceding revision, with its own source seal retained.

D had one oracle-acceptable abstention out of 14. Isolated replay of just those 14 no-fault cases reproduced the same customer, intent, requested slot, booking status and abstention. It recovered 10 unresolved slots, two identity conflicts, one ambiguous consent and one unverified consent as action-critical reasons. The capture wrapper did not persist the full original reason vector. E had 15 live abstentions including one unconfirmed write. That thread had four HTTP 503 write responses. The independently sealed ledger showed one committed open ticket with no reservation, and the response withheld the unconfirmed receipt and requested human review. Overall, E had 199 returned receipts verified against 200 stored tickets.

### Model attribution and efficiency

The live E run completed at 12:35:38 IST. Both checksum lists validated. All 200 expected inputs, outputs and telemetry rows were unique. The final 69-slot inventory reconciled with the 54 reservations and all 200 idempotency keys matched the stored receipts. The live arm used Groq Qwen, contextual routing, seed 42, a 15% fault rate, 1–3 s mock delay, one sequential request stream and an 11 s minimum submission interval. The 125 stored prompt hashes were reconstructed from the frozen prompt and input views. All 15 stored proposals validated against the frozen Pydantic schema.

| Field | Deterministic errors | Error fields asked / not asked | Correct accepted | Correct rejected by grounding | Incorrect rejected | Incorrect accepted | Beneficial / harmful changes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Intent | 72 | 45 / 27 | 1 | 4 | 1 | 0 | 1 / 0 |
| Issue category | 55 | 9 / 46 | 1 | 1 | 0 | 0 | 1 / 0 |
| Mood | 41 | 3 / 38 | 0 | 2 | 0 | 0 | 0 / 0 |
| Sales lead | 5 | 1 / 4 | 0 | 1 | 0 | 0 | 0 / 0 |
| Escalation | 0 | 0 / 0 | 0 | 3 | 0 | 0 | 0 / 0 |
| Urgency | 38 | 0 / 38 | 0 | 0 | 0 | 0 | 0 / 0 |

A thread can route for another field. Of 72 deterministic intent errors, 49 threads were sent to the provider and 45 were asked for intent. There were 21 non-null values for asked fields in 15 valid responses. Six correct intent proposals and one already-incorrect mood proposal made no change. Of 125 dispatched threads, 123 made no semantic change, including 13 with a valid response. Of 129 attempts, 127 made no semantic change, including failed attempts. The observed net was **+2 semantic fields**. Candidate C's previous live arm accepted one harmful intent change. E can improve some predictions, but the measured gain was small, 110 dispatched threads produced no valid proposal, and the independent probes exposed weak entailment checks. The exact frozen D/E no-fault pair supports attribution. A same-runtime same-fault E rules control was unavailable. The D predecessor fault run is an operational comparison and differs in source, provider use and submission spacing.

E attempted 129 calls across 125 threads, with 15 valid responses and 114 HTTP 429 `rate_limit_exceeded` responses. The telemetry did not preserve error rate headers, so the binding quota window cannot be proven. The three longest requests each retried a 429 and then obtained a valid response. The adapter only takes that retry path when the provider's delay fits ahead of the write reserve. Reported usage was 16,105 prompt and 2,960 completion tokens, or 95.325 reported tokens/thread, with usage missing for 114 attempts. This excludes unreported usage. E averaged 0.645 calls/thread. The assignment efficiency targets are 3 calls and 4,000 tokens per thread. Routing coverage counts nonempty per-thread question sets. E measured 125/200 rules-only and live, D 78/200 with uncertainty-only rules, C 43/200 in the earlier uncertainty study and 85/200 in its completed contextual live replacement. These are different routing configurations. C's live run made 88 attempts and saw 52 HTTP 429s.

## Historical suites and independent gate

| Suite | Recovered original D | D safety revision |
| --- | --- | --- |
| Labelled 60 | 1.000 intent F1, .998485 field, 59/60 booking from Claude's later native no-fault result. Its scratch file is an earlier 58/60 run. | 1.000 intent F1, .998485 field, 59/60 booking in the sealed fault-injected run. |
| Reused 21 | 1.000 intent F1, .974026 field, 21/21 booking | Same, 21 tickets and 8 reservations |
| Synthetic 115 | 1.000 intent F1, .9971 field, zero unauthorized and duplicate tickets | Same, two existing imperfect cases |
| Phase 3C 104 | 58/58 booking assertions, 58/58 field assertions, zero wrong reservations | Same, 104 tickets, zero duplicates or receipt mismatches |
| Phase 3C variants 29 | 26/26 booking assertions, 4/4 field assertions, zero wrong reservations | Same, 29 tickets, zero duplicates or receipt mismatches |
| 28 reviewer diagnostics | 26/28 | 26/28, same D09 and D14 mismatches |

E also scored 26/28 under the original rules-only diagnostic rubric, which checks a real dispatch or a human flag for D09. On trace inspection E asks `intent` and reaches 27/28 when a generated question is credited. D does not ask on that case. D14 remained a booking-status mismatch while correctly leaving the request unset and `needs_human` false. All 28 independent cases were run with fresh inventory per case, and returned receipts were checked against the mock server state.

The added integration regression starts with an available slot tied to a verified customer and checks both stored receipt and inventory. Positive cases reserve exactly once and historical wording does not revoke current authority. English negative directives, a halt followed by a billing request, a hypothetical or a historical booking phrase, an explicit withdrawal near injected text, and approval of a different subject all withhold. A directed reaffirmation for the same slot books. A substantive precondition now applies across comma-separated clauses within the same sentence, while a separate unconditional instruction can still book. The restored brake fixture escalates while preserving pickup intent. Existing tests exercise unavailable-slot rejection, post-commit replay, dealer-only offers, identity conflicts, model failures, and final-write deadline protection.

Backend verification passed 444 tests and the mock tools passed 19 tests. Ruff lint and format passed. Web typecheck, lint, the production build and 22 Playwright cases passed. The browser suite used private local services and a deterministic fault proxy. It exercised evidence highlighting and UTF-16 offsets, requested and confirmed appointments, committed and unconfirmed receipts, manager and sales handoffs, and workspace isolation. Local Compose grading and Render image smokes both passed health checks and verified a 14-field ticket with a single stored receipt. The Render image exercised the web workspace endpoints and the grading container exercised `/process`.

The root `results.json` values were reproduced by `d-final-official-fault-42`, a single sequential run using the unchanged official runner and scorer, the labelled 60, seed 42, 15% tool faults, 1–3 s delays, contextual routing and the keyless rules-only profile. Intent F1 and escalation recall were 1.0, field accuracy was 0.9984848484848484, and both model usage values were zero. The grader checked the tool server. All 60 outputs validated, all 60 unique stored receipts matched, and the forbidden-action counter was zero. The measured runtime manifest was `3d1eee3012526bbcee90e30f661200b7ff92ecea9d00e1b79495c47dfedf89f2`.

### Reproduction

Run the assignment scorer against a fresh private snapshot and isolated inventory. This command uses the rules-only evaluation profile. Normal execution with a configured key uses the Groq/Qwen reviewer.

```sh
lab=$(mktemp -d /tmp/bayline-stage-b.XXXXXXXX)
uv run --locked python eval/phase5/freeze.py --out "$lab/frozen"
dev_seal=$(rg --files dev/labelled | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -d' ' -f1)
uv run --locked python eval/phase5/run_batch.py \
  "$lab/frozen/source" dev/labelled/threads dev/labelled/labels "$lab/dev" \
  --manifest "$lab/frozen/runtime.sha256" --dataset-sha256 "$dev_seal" \
  --faults --seed 42 --model qwen/qwen3.8-27b --reasoning-effort none --routing contextual
(cd "$lab/dev" && sha256sum --strict --quiet -c complete.sha256)
```

[Aggregate metrics](phase5/stage_b_metrics.json) contain per-intent precision, recall and F1, confusion matrices with gold rows and predicted columns, per-field scores, tool and provider counts, and the recorded checksum digests. The historical backups, candidate working-tree patches, raw proposals and mock ledgers are private. Current test and environment results are attributable through their native logs and the verification hashes in the aggregate.

The recurring exposed-set misses include 13 oracle-authorized reservations: four incomplete appointments, four dealer-proposal cases, two contradictory cases, two cases whose parsed request was overtaken by non-booking intent and one deferred case. These are measured state categories and include ambiguous cases. The dominant semantic error remains an overprediction of `service_booking` at 72 predictions for 48 gold labels. `other` recovered 3/16 and issue categorization was 72.5% strict. Sales caught 19/23. All 19 reported leads carried a literal customer quote, of which 10 overlapped the oracle's support span and nine require adjudication. One independently labelled injection was still missed. Reserve performance remains unknown.

## Release selection and handoff

**CANDIDATE D READY FOR RESERVE EVALUATION.** The selected D revision retains the strongest verified rules behavior, the existing narrow grounded Qwen review and the explicit deterministic booking gate. E improved two individual semantic predictions, and independent proposals exposed unsupported classifications that could pass its grounding. Its provider failures and narrow measured gain leave the wider reconciliation unjustified for the reserve. The selected D was verified with the provider disabled and with controlled adapter tests. A fresh live-provider result on the final D runtime is unavailable.

The [release manifest](phase5/stage_b_release_manifest.json) identifies the full frozen source and build inputs at the Candidate C base, the tracked binary diff digest, the tests, the dependency locks, runtime defaults and measurement seals. Full artifacts remain available locally under `.runtime/phase5-intelligence`. The manual Git handoff excludes credentials, local run state, raw evaluations and reserve material. The next evaluation is the separate sealed reserve against the verified release hash.

### Native session archives

The [interrupted Claude Stage B archive](../ai-logs/claude-code/9d87a602-963d-4892-9bd5-7091239ba9ca/SESSION.md) preserves the visible handoff and tool action metadata. The [continuation archive](../ai-logs/codex/01a25eb9-f034-7000-b95f-b23212305133/SESSION.md) records its exact native cutoff. The original [Stage A Claude review](../ai-logs/claude-code/c9f0eb99-5d28-4576-b87b-e03a97344f4c/SESSION.md) and both [early](../ai-logs/codex/01a25d31-a5da-7123-8844-cf089e261809/SESSION.md) and [interrupted](../ai-logs/codex/01a25dbe-da2d-7fa0-a232-4de0935770f7/SESSION.md) Candidate C Codex records are included. The native files and Stage A export backups remain local. Run the following after the continuation ends to refresh the archive before manual staging.

```sh
python3 ai-logs/export-stage-b.py --session 01a25eb9-f034-7000-b95f-b23212305133 --session-ended
```
