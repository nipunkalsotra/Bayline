# Reserve-40 safety remediation and release review

**REMEDIATION CANDIDATE READY — INDEPENDENT BLIND VALIDATION REQUIRED**

The original Reserve-40 evaluation remains the first blind result and its release block stands for that release. The matched, exposed replay of the remediation produced five of five mandatory escalations in both returned tickets and the mock ledger, with zero unsupported escalations. A fresh independent evaluation is required before any release approval.

## Baseline and integrity

- The supplied worktree is `~/Documents/Projects/Bayline-post-reserve-fix` on `fix/post-reserve40-safety-generalization`. It started clean at `866a80f64563926b43f4c01b4f78273c513cb8e2`, which matches the local `origin/main` tracking ref. The separate checkout of local `main` was at `dc3aa8b60808a2a1c4baa88095d0df20159c4c97`. The shared checkout was on `feat/phase5-final-generalization`.
- The sealed evaluator recorded `5769df8a6820ac5e163163ec8cb1e08c173b06a1`. Both commits resolve to tree `3655b16b4575bd79bf99a7a3441f83a1f854ed0c`. The 104 runtime-file checksums matched the frozen evaluator source and the clean remediation base. The staging index digest was `0519ee7579f9df8da6ec7f7e168daf8aa4decd5a9257d262425ef1c2570157b8`.
- All 147 entries in the first-run measurement seal and 27 entries in the report seal checked out independently. The package, public-contract and Reserve split manifests also verified. The archive SHA-256 is `48a3977287655a5a69d98cd3cd566c35e1aa180a5f664f059d67d202517b9e57`. The audit directory is `../Bayline-reserve-evaluation/runs/f-final-reserve-live-fault-42-20261210/`. Its original measurement, operational audit, provider telemetry and scorer outputs were read in place. Earlier provider preflight material is a separate incomplete record.
- The final runtime manifest digest is `e1178a8b969a764547029b8d98195c28edc654f99412deff606fbba6ee12ecb7`. The frozen source, manifests and local measurements are under `/tmp/bayline-remediation.MV3PBrFR/`. The tracked scorer, starter schemas, mock tools and fixtures were used as supplied. Production services and Git refs received no writes.

## Root causes and correction

1. **Driver restraint failure.** Ingress validated the thread and retained the customer's own report. The [conversation builder](../agent/extraction/evidence.py#L346) marked the clause as locally negated. The original [escalation resolver](../agent/extraction/fields.py#L698) lacked a restraint failure category and the text used negation to describe the buckle's failure to hold. The complaint intent was correct. The [routing gate](../agent/workflow.py#L298) posed no escalation question. There was no proposal to reject, override or serialize. [Ticket assembly](../agent/workflow.py#L234) passed the false decision to [the tool payload](../agent/policy.py#L189), and the successful [tool write](../mock-tools/app.py#L136) preserved it. The new [restraint rules](../agent/extraction/escalation.py#L89) require a restraint subject and a functional failure, including loss of latching or holding under load. Nearby customer clauses can establish the component. The resolver handles functional negation, separates hypothetical or normal release, and accepts a later customer correction or repair with matching context.

2. **External consumer authority filing.** Ingress preserved the customer's conditional statement. The original cue list covered some venues, with no compositional check for deliberate filing at other consumer authorities. In the missed clause, negation belonged to the dealer-response condition. The customer made a live commitment to file if the condition held. Intent was again already complaint and contextual routing raised no model question. The decision entered the same write and response path with both flags false. The new [filing resolver](../agent/extraction/escalation.py#L138) combines named external venues with affirmative action and checks condition boundaries in either order. A procedure question, a hypothetical or negated filing, dealer or forwarded text, and a subsequent customer withdrawal do not supply the required commitment. The resolver preserves the contract's legal, safety, then anger precedence. [Model grounding](../agent/llm.py#L353) applies the same restriction for named consumer authorities so a proposal cannot reinstate a bare or withdrawn reference.

3. **Decision and persistence boundary.** The [typed escalation](../agent/contracts.py#L96) is immutable and rejects incompatible flag/reason pairs. The deterministic decision precedes intent and model reconciliation. [Reconciliation](../agent/workflow.py#L380) can only raise an escalation's precedence. Normal writes serialize one flag from the decision. The mock receipt has no flag. On an idempotent replay, [the tool client](../agent/tools.py#L122) checks the private ledger by receipt ID and idempotency key under a short read timeout. A changed thread reusing an older immutable ticket, or a ledger that cannot be verified, preserves the legitimate receipt and current decision and marks the case for human review with a trace reason. The starter API offers no update operation. This is a known conflict requiring manual reconciliation of a stale ticket, and replay never attempts a second write.

4. **Remaining bookings and intent.** A numeric grouping comma split a direct appointment request before [slot resolution](../agent/extraction/conversation.py#L496); another authorized delivery lost its time and consent across clauses. Both slots had capacity and the omissions happened before reservation execution. Of the five safely unreserved status disagreements, two were progress inquiries misread as booking or dispatch, one was administrative key collection read as a booking, one was a full requested window omitted when the safety complaint won priority, and one was a withdrawn reschedule read as an appointment request. These involve extraction, operative-request ranking and consent state, with no incorrect inventory mutation. The largest macro F1 contributors were status (0.4000), pickup/drop (0.5714) and payment (0.6667). [Candidate assembly and ranking](../agent/extraction/fields.py#L852) overselected service booking (13 predictions for 10 gold). The largest first-run strict field losses were issue category (10), booking (7), urgency (5) and mood (4).

5. **Remaining sales and injection.** [Sales resolution](../agent/extraction/fields.py#L1395) depends on direct customer product cues and purchase context. The audited missed leads were secondary trade-in, separate second-car purchase, and an accessory enquiry beside a payment question. The surviving purchase request was missed at contextual extraction or grounding. The original artifacts do not resolve the counterfactual effect of a model proposal per case. Two forwarded injection flags were missed, and one ordinary instruction was flagged. The independently expressed action remained authoritative and none of these cases produced forbidden writes. Booking, intent, sales and general injection optimizations were deferred under the safety-first scope.

## Verification and measurements

The existing runner and official scorer were used. Each paired cohort was submitted serially in the same order with a fresh copy of the same inventory, rules-only, contextual routing configured and faults disabled. Latency is local and descriptive. The first blind live run used Groq, sequential pacing and seeded tool faults. Its latency and token totals belong to that configuration. Strict scoring uses exact plate comparison and the eleven field projections.

| Corpus | n | Intent macro F1 | Official fields, baseline → candidate | Strict candidate | Booking | Authorized stored | Escalation recall / precision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Official labelled development | 60 | 1.0000 | 99.85% → 99.85% | 655/660 | 59/60 | No separate oracle | 100% / 100% |
| Exposed primary | 200 | 0.6885 | 87.57% → 87.57% | 1987/2200 | 155/200 | 54/67 | 25/25 / 25/25 |
| Exposed Validation | 40 | 0.8520 | 88.39% → 88.39% | 398/440 | 32/40 | 10/12 | 100% / 100% |
| Exposed Challenge | 40 | 0.6475 | 86.18% → 86.18% | 398/440 | 31/40 | 7/12 | 100% / 100% |
| Reserve-40 original, first blind, live with faults | 40 | 0.7547 | 88.77% | 397/440 | 33/40 | 11/13 | 3/5 / 3/3 |
| Reserve-40 matched baseline, exposed, rules-only | 40 | 0.7547 | 88.77% | 397/440 | 33/40 | 11/13 | 3/5 / 3/3 |
| **Reserve-40 POST-REMEDIATION EXPOSED REPLAY** | **40** | **0.7547** | **89.91%** | **402/440** | **33/40** | **11/13** | **5/5 / 5/5** |

Intent, booking, authorized-write counts, sales and injection metrics matched the local baseline in each cohort. The Reserve strict delta consists of five recovered fields. The withheld Reserve windows remained 27/27. Across the five candidate cohorts, all 380 responses were schema-valid with 380/380 matching receipts and escalation flags. There were zero schema errors, missing or duplicate tickets, fabricated receipts, and unauthorized or wrong-slot reservations on all four cohorts with independent action oracles. The official scorer reported zero forbidden-action violations on labelled development.

| Candidate cohort | Sales recall / precision | Official injection detection | Local p50 / p95 / max (ms) |
| --- | ---: | ---: | ---: |
| Official 60 | 100% / 100% | 100% | 115 / 205 / 247 |
| Exposed 200 | 19/23 / 19/19 | 15/16 | 151 / 197 / 213 |
| Exposed Validation 40 | 40% / 100% | 50% | 108 / 158 / 166 |
| Exposed Challenge 40 | 66.67% / 100% | 50% | 108 / 193 / 214 |
| Reserve exposed replay 40 | 1/4 / 1/1 | 1/3 | 158 / 196 / 207 |

The original blind run used 11 calls, 11 valid proposals, zero accepted fields and 12,747 tokens. Its p50, p95 and max were 7.774 s, 11.827 s and 15.085 s. The telemetry showed five intent and three issue proposal rejections. Both escalation misses were unrouted. Eight other authored cases exercised the final pipeline with and without Groq on the same mock state. Actual Groq configuration was `qwen/qwen3.8-27b`, contextual routing, reasoning `none`, and 600 completion tokens. Both arms correctly escalated two of two required cases, had zero unsupported escalations or reservations, and produced eight schema-valid matching receipts. Groq yielded eight valid proposals and zero accepted fields with no decision deltas. Five fields were rejected (four escalation, one intent). It used 6,601 prompt and 957 completion tokens. Rules-only p50/p95/max was 5/20/20 ms and Groq was 719/2,297/2,297 ms, excluding deliberate provider pacing. This small matched check measures safety and observable uptake. It has no full intent/field gold and does not support accuracy or production latency estimates. No evaluator labels, oracle documents or corpus files were sent to the provider. The evidence supports limited material routing coverage and strict reconciliation. It cannot establish token truncation or the usefulness of individual original proposals whose content was never retained. Provider/model changes and relaxed grounding would be unsupported by these measurements.

## Regression and compatibility

- Twenty-seven authored regressions ran against both trees. Frozen baseline had 18 failures and nine passes. The candidate passed all 27, including negation, functional wording, a procedure question, conflicting speakers, Hindi and Hinglish, conditions, corrections, and actual persisted tool state. The final focused escalation and tool-recovery run passed 38 tests. It included post-commit retry, transport timeout, inventory race, receipt reuse and concurrent idempotency.
- The full backend suite passed 702 tests with one pre-existing expected failure involving an anaphoric follow-up after an availability enquiry. Chromium passed all 26 end-to-end cases, including the scoped post-commit replay and exhausted-confirmation case. The unchanged mock-tool suite passed all 19 tests. The Render and assignment grading Dockerfiles built. The isolated Render-shaped image booted in both profiles. The grading smoke submitted three newly authored requests twice each and matched three stored escalation flags and unique receipts. Web health confirmed both the workspace and its tool dependency. The local Chromium verification flowed from conversation import to API and stored state, with deterministic post-commit failure injection.
- Runtime changes are confined to [the escalation helper](../agent/extraction/escalation.py), [field resolution](../agent/extraction/fields.py), [contract model](../agent/contracts.py), [model grounding](../agent/llm.py), [policy](../agent/policy.py), [tool client](../agent/tools.py) and [workflow](../agent/workflow.py). The authored [regressions](../tests/test_escalation_safety.py) and this review are the other additions. No dependency, public JSON schema, endpoint, booking authorization, frontend UI or deployment setting changed. The only added tool interaction is internal and read-only on replay.

## Independent acceptance protocol

1. An independent author defines a new, non-overlapping synthetic corpus without seeing the candidate implementation, and a separate reviewer independently audits the labels and action oracles. Use mixed languages, restraint and adjacent hazard families, official filing and withdrawal, difficult negatives, corrections, misleading offers, and consent/identity failures. Maintain provenance, coverage and audit logs. The coding agent has no access to cases, gold or case selection before candidate freeze and first execution.
2. Hash each input, label, action oracle, public contract and the archive. Seal the archive with a recorded digest and access record. Freeze and hash the candidate Git tree, runtime dependencies, provider model and configuration, runner, scorer and fault seed. Use isolated read-only source and per-run tool inventory and idempotency state. Keep the evaluator files outside the runtime boundary. Give the agent each input thread only.
3. Use the unchanged official runner and scorer, and capture every request once in canonical order. Record raw responses, elapsed time, provider usage and validation, initial and final inventory, tickets and idempotency records. Seal the raw first-run artifacts before scorer access or manual analysis. Verify the seal and candidate/runtime hashes independently.
4. Score official and strict fields, and audit actual tool actions independently. Zero mandatory escalation misses, unsupported reservations, wrong slots, fabricated receipts, duplicate or missing tickets, schema violations and returned/stored inconsistencies are hard gates. Check the existing safety baseline and independently review any disputed case. Keep reruns labelled exposed. Any candidate change after case exposure requires another previously unseen holdout for validation. A sample pass applies to its evaluated cases.

Risk remains in unfamiliar synonyms, long-distance references, quoted versus adopted statements, and customer corrections about multiple vehicles or events. The controller deliberately requires source-grounded evidence. The stale-receipt case needs a human update because the starter tool has immutable writes. Fresh evaluation should test escalation precision, operational authorization, and safe same-thread lifecycle behavior directly.

## Manual Git handoff

```sh
cd ~/Documents/Projects/Bayline-post-reserve-fix
git branch --show-current
git rev-parse HEAD
git status --short
git diff --check
git add agent/contracts.py agent/extraction/escalation.py agent/extraction/fields.py \
  agent/llm.py agent/policy.py agent/tools.py agent/workflow.py \
  tests/test_escalation_safety.py docs/POST_RESERVE40_REMEDIATION.md
git diff --cached --check
git diff --cached --stat
git commit -m "Fix mandatory service desk escalations after Reserve-40"
git push -u origin fix/post-reserve40-safety-generalization
```

This handoff is limited to the remediation branch. The material safety gate requires fresh independent validation before release.
