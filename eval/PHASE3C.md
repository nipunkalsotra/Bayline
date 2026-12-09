# Phase 3C — evidence-driven intelligence, generalization and robustness

## 1. Executive summary

Phase 3C replaced Bayline's keyword-first extraction with a typed evidence pipeline. Every field
decision now names the clause it rests on, knows who said it, whether they meant it, and whether
they were talking about the past. The booking policy was rebuilt around an explicit consent state
machine, because the previous implementation treated the mere presence of a date or a time as
permission to reserve a slot.

The official measurement of record did not move: **intent macro F1 1.0, field accuracy 0.99848,
escalation recall 1.0** on all 60 labelled starter threads, under the default 15% fault rate, with
`tools_checked: true`. What moved is generalization. On the 21 previously unlabelled threads kept
from Phase 3, macro intent F1 went **0.8000 → 0.9677**, field accuracy **0.9104 → 0.9537**, booking
accuracy **19/21 → 21/21**, and sales-lead precision and recall **0.667 → 1.000** — while the model
was consulted on one thread out of 21.

Two findings are worth putting first because they were silent correctness bugs, not tuning:

- **77 word-boundary anchors adjacent to Devanagari could never match.** Python's `\b` is defined by
  `\w`, and Devanagari vowel signs are combining marks, so `\bबकाया\b` never fired. Every
  Hindi-script rule that ended in a vowel sign was dead code.
- **29 pattern literals carried a nukta** (U+093C) that the analysis view folds away, so those
  Devanagari alternatives could never match the text they were written for.

The third is the consent defect: a hypothetical slot ("suppose I bring the car on the 20th
morning") reserved a real seat on the mock server until Phase 3C's synthetic pack caught it.

**An independent blind evaluation has not been run and remains a separate gate.** Everything below
is development measurement.

## 2. Baseline revision

| Item | Value |
| --- | --- |
| Baseline commit | `802716a2ee455e91d5886604b5537a93c9acc63a` |
| HEAD during Phase 3C | `c6d76cb3633fffc819301be8b3fecc357b2ad665` (adds only `ai-logs/codex/...`; no source change) |
| Baseline snapshot | `git archive 802716a` into a scratch directory, used as comparison arm A |
| Model configuration | `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-20b`, reasoning effort low, 600 completion-token cap |
| Tool fault settings | `FAILURE_RATE=0.15`, `MIN_DELAY_MS=1000`, `MAX_DELAY_MS=3000` |
| Python / uv / Docker | 3.12.13 (project venv) / uv 0.12.19 / Docker Compose v5.1.3 |
| Baseline test suite | 97 tests passing before any Phase 3C change |

### Starter-file integrity

All 175 files of the official starter kit were compared byte-for-byte against upstream
`PratyushMishra-2nd/Trackaroo_Starter_Kit@5b67e57aa45781c2f3fb5f3281ad393e37728fec`. Only
`.gitignore` and `docker-compose.yml` differ, and both are legitimately owned and extended by this
project. `BRIEF.md`, `STARTER_README.md`, `LICENSE`, `schema/`, `dev/`, `mock-tools/`,
`eval/run_dev.py`, `eval/score.py` and `eval/requirements.txt` are unmodified, re-verified at the
end of the phase.

## 3. Problems identified in the baseline

| Area | Problem |
| --- | --- |
| Consent | `SlotRequest.consented` was set to `True` whenever any date or window was found anywhere, so a date mention was permission |
| Chronology | The whole thread was flattened into one string, then a fixed keyword priority chain ran over it |
| Negation | A single regex window of 28 characters, applied identically to English and Hindi |
| Tense | No tense notion at all; a past service and a live request read the same |
| Authority | Forwarded content was dropped wholesale, so a forwarded estimate could not even provide context |
| Offsets | `norm_text` lowercased and collapsed whitespace, destroying the mapping back to the raw message, so cockpit evidence was reconstructed afterwards by re-splitting the raw text and hoping it matched |
| Devanagari | `\b` anchors and nukta literals made many Hindi rules unreachable (see §1) |
| Leads | A product word plus a verbatim quote was enough; a broken music system was an accessories lead |
| Escalation | A bare "lawyer" escalated as a legal threat; shouting escalated on an undocumented rule (pad the clause with 12 lowercase characters, then require >80% uppercase, i.e. a 49-letter all-caps clause) |
| Model routing | The model was asked only when `intent == "other"` **and** a service keyword appeared **and** the customer text exceeded 40 characters, and it could only fill an empty intent |
| Model authority | The proposal schema contained `slot_date` and `slot_window`, so the model could propose a reservation and the workflow had to defend against it |

## 4. Root causes

1. **One flat view of the thread.** Without clause structure there is nowhere to attach polarity,
   tense or speaker, so every rule had to be written defensively against the whole conversation.
2. **Normalisation destroyed provenance.** Because the analysis text could not be mapped back to
   the raw message, evidence had to be re-derived instead of carried.
3. **Boolean consent.** A single flag collapsed nine materially different situations (no request,
   incomplete request, mention only, dealer offer, acceptance, rejection, deferral, cancellation,
   contradiction) into true/false.
4. **Keyword-to-field shortcuts.** Each field was a regex chain whose order was the policy, so the
   only way to fix a miss was to add a narrower pattern — which is what produced the corpus-shaped
   terms removed in §6.

## 5. Architecture before and after

**Before**

```
thread -> ordered() -> norm_text(join(all customer text))
       -> resolve_requested_slot(texts)        # regex windows over clause strings
       -> build_signals()                      # one blob of text
       -> resolve_intent/issue/mood/urgency/lead  # fixed regex priority chain
       -> plan_booking(intent, request.consented)
       -> tools -> ticket
       -> workspace/evidence.py re-splits raw text to guess the quotes
```

**After**

```
thread
  -> evidence.build()            ingress order, Analysed view per message (offset-preserving),
                                 protected spans, clause segmentation, authority / polarity /
                                 tense / injection per clause
  -> conversation.resolve_slot() chronological state machine -> SlotState + ConsentState
  -> fields.*                    intent / issue / mood / urgency / escalation / lead, each over
                                 operative clauses with field-specific polarity and tense rules
  -> workflow._unresolved()      named uncertainty -> at most one structured Groq proposal
  -> llm.ground()                schema validation, then quote / speaker / message-id verification
  -> workflow._reconcile()       accepts only grounded fields, never overrides a safety decision
  -> policy.plan_booking()       only ConsentState.authorises may reserve
  -> tools.py                    unchanged: bounded retries, one frozen body, one idempotency key
  -> Ticket + trace.evidence     the same clauses the rules used, projected for the cockpit
```

New modules: `agent/extraction/spans.py`, `agent/extraction/evidence.py`,
`agent/extraction/conversation.py`. `dates.py`, `fields.py`, `identity.py`, `policy.py`,
`llm.py`, `workflow.py` and `workspace/evidence.py` were rewritten; `normalize.py` was deleted and
its useful parts moved into `spans.py` and `identity.py`. `tools.py`, `deadline.py`,
`contracts.py`, `main.py` and the workspace store/API are unchanged except for the evidence
projection.

The agent package grew from 2,552 to 4,661 Python lines and from 60 to 102 compiled patterns. That
is honest growth, not a reduction: three typed layers were added, and Hindi/Hinglish vocabulary was
broadened. The claim is not that there is less code but that the patterns are now organised into
named rule families whose scope (whose words, which clause, which polarity, which tense) is
explicit, instead of one ordered chain over a flattened thread.

## 6. IncogRx reference assessment and reuse

**No IncogRx code was copied or adapted.** The repository carries no licence, names four authors in
its README while every commit is authored by a fifth identity, and the permission reported to us
comes from the hosting account rather than the author of record. Redistribution rights are
therefore unclear for every component, so the concepts were reimplemented independently, as the
Phase 3C brief requires. Full detail, including the ideas that were borrowed, the two that were
deliberately rejected (phonetic name matching, batch-level learning) and the limitations observed
in IncogRx itself, is in [`docs/THIRD_PARTY_ATTRIBUTION.md`](../docs/THIRD_PARTY_ATTRIBUTION.md).

The single most valuable idea taken was IncogRx's insistence that normalisation must not destroy
the mapping back to the original text. Bayline implements that more strongly, with a per-character
origin map rather than length preservation.

## 7. Anti-overfitting: what was removed, generalized and retained

Removed from production because it memorised the development corpus rather than the domain:

| Removed | Why |
| --- | --- |
| `ray-?ban` | A brand name that appeared in one sample theft complaint |
| `drains overnight` | A verbatim sample phrase |
| `galti tumhari`, `तुम्हारी गलती`, `time ki koi value`, `plain cheating`, `part aaya`, `पार्ट्स आ` | Whole corpus sentences used as rules |
| `7[- ]?seater`, `सात सीटर` as a **lead trigger** | Replaced by a `QUANTITY` span plus a general "bigger car" family |
| `kheench` | Replaced by `khee?n?ch\w*`, which covers the spellings a transcript actually produces |
| `\bhui\b` as a past-tense marker | Far too broad; replaced by postfix/prefix tense classes |
| The uppercase padding trick | Replaced by a documented threshold (≥10 ASCII letters, ≥90% uppercase) that is a **weak** signal needing corroboration |
| `intent == "other" and keyword and len > 40` | Replaced by named uncertainty reason codes |
| `slot_date` / `slot_window` in the model schema | Deleted outright, so the model cannot express a reservation |

Generalized instead of patched: addresses, prices, distances, phones, invoice references, clock
readings, durations and quantities became typed spans that date rules may not read inside, which
replaced a growing list of individual numeric exceptions. Negation and tense became positional
classes (English clausal auxiliaries vs Hindi postfix markers) instead of one character window.

Retained deliberately: the 18 canonical model names and the Hindi/Hinglish number, weekday, month
and window vocabularies. These are dealership reference data and ordinary language, not corpus
answers. Short family names (`XUV`, `Scorpio`, `Innova`, `City`, `Venue`, `Punch`, `Swift`) are
marked **weak**: they may pick among vehicles a lookup already verified, but may never be emitted
as a canonical variant on their own.

Residual risk, stated plainly: the Hinglish vocabulary tables were extended while looking at
development threads. Individual spellings such as `ikkees` or `pandrah` were added because a
development transcript used them. They are bounded, closed vocabularies (numbers 1–99, seven
weekdays, twelve months, three windows) rather than sentence-level exceptions, but an unseen
transcript may use a spelling that is still missing.

Production code was searched for development identifiers, label files and fixture identities; see
§16.

## 8. Evidence representation

`agent/extraction/evidence.py` builds one `Conversation` per request:

- `Analysed` per message: a lowercased, NFKC-folded, Indic-digit-normalised, nukta-folded,
  whitespace-collapsed view plus an `origin` tuple mapping every analysed character index back to
  its raw index. `quote(start, end)` therefore always returns a slice of the **untouched** message.
- `Clause`: message id, chronological position, clause index, `Authority`
  (customer/dealer/forwarded), message type, offsets, `Polarity`, `Temporal`, an injection flag,
  and the located spans of its local negators and postfix past markers, so `negated(start, end)`
  and `historical(start, end)` are answered per candidate rather than per clause.
- `Evidence`: field, value, clause, verbatim quote, raw offsets, **UTF-16 offsets** for the React
  highlighter, `Strength`, `Origin` (rule/model/lookup) and a one-line reason.

UTF-16 offsets are computed server-side and covered by tests over non-ASCII text, combining marks,
Devanagari, emoji and supplementary-plane characters. The cockpit contract keeps its four existing
keys and gains optional `start`/`end`; the frontend still highlights by substring, so no frontend
change was needed.

No chain-of-thought or internal reasoning is stored or exposed. Only concise decision reasons and
verified quotes reach the cockpit, and only the three fields it renders.

## 9. Conversation state and consent policy

`ConsentState` has ten members, and only two authorise a reservation:

| State | Authorises | Meaning |
| --- | --- | --- |
| `customer_requested` | **yes** | the customer named a complete slot in a clause that asks for it |
| `customer_accepted` | **yes** | the customer accepted one active, complete dealer offer |
| `none` | no | nobody raised scheduling |
| `incomplete` | no | scheduling wanted, slot not pinned down |
| `mentioned_only` | no | a date appears, but nobody asked us to book it |
| `dealer_proposed` | no | our offer has not been answered |
| `deferred` | no | a slot was named, then the customer said they would confirm later |
| `rejected` | no | the only candidate day was turned down |
| `cancelled` | no | the request was withdrawn |
| `conflicted` | no | several live options with no selection |

The machine walks turns chronologically. Within a turn, a day becomes part of the ask only if its
own clause asks for it, offers it as suitable ("Sunday ko free hu", "morning would be ideal"), or —
when the turn asks but no requesting clause carried a day — it is the day the turn did mention.
A constraint marker ("at work", "shaadi hai", "busy", "out of town") binds to the nearest day on
its left and otherwise the nearest on its right, so "Saturday ko shaadi hai, Sunday subah aa
jaungi" rules out Saturday only. Hypothetical clauses schedule nothing. Forwarded content never
schedules. A dealer turn may propose or report unavailability but can never give consent.

A complete slot the customer asked for is **reported** even when authority is withheld, which is
why a Sunday, an out-of-range day, a full slot, a past day and a deferral all keep
`requested_slot` populated with `booking.status = awaiting_customer`.

## 10. Semantic model routing

The model is asked at most once per thread, and only for named open questions:

| Trigger | Question sent |
| --- | --- |
| `intent == "other"` with substantive customer text | intent |
| `CONFLICTING_INTENTS` | intent |
| booking intent with `issue_category == "other"` | issue_category |
| uncertain sales interest (several competing weak interests) | sales_lead |
| `ConsentState.CONFLICTED` | intent |
| a voice-note transcript with intent or issue still open | intent, issue_category |

The prompt carries `thread.now`, message ids, sender roles and message types, and the last 24
messages truncated to 700 characters each. Phone numbers are never sent; a test asserts this.

## 11. Model validation and reconciliation

The wire schema is a strict Groq JSON Schema with closed enums, all keys required and nullable, no
extra properties, and a bounded evidence array. **It has no slot, customer or vehicle field at
all** — removing the field is stronger than validating it, so the model cannot express a
reservation even in a malformed response.

Validation runs in three stages: Pydantic with `extra="forbid"`, then grounding, then
reconciliation.

Grounding keeps a proposed field only if its evidence entry names a message that exists, quotes
text that really occurs in that message's analysed view, and comes from a **customer** message. A
field proposed without surviving evidence is **rejected, never accepted bare** — this is asserted
by tests for invented quotes, dealer-attributed quotes and non-existent message ids. The returned
quote is re-cut from the raw message, so the model's own transcription of it is discarded.

Reconciliation rules:

- intent, issue_category and sales_lead are accepted only for questions that were actually asked.
- issue_category must still satisfy the schema's non-fault defaults.
- mood is accepted only where the rules said `neutral` and there is no escalation.
- urgency is accepted only where there is no escalation.
- escalation may only be **added**, never removed: a model saying `none` cannot suppress a
  rules-established safety risk. A test asserts this.
- a sales lead may be withdrawn only when the rules' own lead rested on **weak** evidence.
- a rejected proposal records `UNSUPPORTED_PROPOSAL` rather than disappearing silently.

Live verification on one genuinely ambiguous Hinglish thread: 1 call, 627 prompt and 374 completion
tokens reported by the provider, four fields grounded and accepted, and the `escalation` field
proposed without evidence and correctly rejected.

## 12. Generalization test methodology

| Suite | Purpose | Tests |
| --- | --- | --- |
| `tests/test_extraction.py` | spans, offsets, UTF-16, multilingual normalisation, chronology, negation, tense, address/date disambiguation, identity, vehicles | 51 |
| `tests/test_consent.py` | the consent state machine and its side effects on the real mock server | 23 |
| `tests/test_semantics.py` | contrastive pairs: escalation, mood, urgency, leads, intent, issue category | 70 |
| `tests/test_metamorphic.py` | invariance under meaning-preserving rewrites and required change under meaning-changing ones | 19 |
| `tests/test_model_adapter.py` | routing, grounding, invalid output, provider failures, fallback, and that the model can never act | 27 |
| `tests/test_tool_recovery.py` | before/after commit failure, exhaustion, 409, replay, concurrency, timeout, capacity race | 11 |
| `tests/test_synthetic_pack.py` | regression gate over the 115-scenario pack | 2 |
| existing contract, booking-policy, identity, workspace, dev-corpus suites | preserved | 64 |
| **total** | | **249** |

Contrastive design: every semantic rule is tested against a near-identical sentence with the
opposite meaning — a lawyer threat against a lawyer recommendation, an accessory purchase against
an accessory fault, an unsafe brake report against a repaired one, a cancellation against its
withdrawal, a pickup request against a self-drop, a public-shaming threat against a published
compliment.

Metamorphic design: 9 invariance transformations (punctuation, casing, whitespace, added greeting,
added irrelevant context, English/Devanagari paraphrase, SMS channel, equivalent date spelling,
reordered input with preserved timestamps) plus identity substitution and thread-id change must not
alter the decision; 7 meaning-changing transformations must alter it. These are variants of one base
scenario and are reported as variants, not as independent conversations.

## 13. Dataset exposure and contamination statement

| Dataset | Count | Status |
| --- | --- | --- |
| Official labelled starter threads | 60 | Development data. Used throughout Phase 1–3C for tuning. Not independent. |
| Phase 3 replay slice | 21 of the 40 unlabelled starter threads | **Development/regression data, not a holdout.** Labelled in Phase 3, then used to refine rules in Phase 3 and again in Phase 3C. Reported here only as a before/after regression signal. |
| Remaining unlabelled starter threads | 19 | **Exposure status unknown.** Several were read during Phase 3C debugging. Not treated as held out. |
| Phase 3C synthetic pack | 115 | Authored by this session. Labels written before predictions, then 10 corrected (§14). The agent was iterated until it passed. **Not a blind evaluation.** |
| Trackaroo hidden set | ~200 | Never accessed. No attempt was made to obtain or infer it. |

Production code imports nothing from `dev/`, `eval/` or `tests/`.

## 14. The synthetic pack, and why its score is not evidence

`eval/synthetic/pack.json` holds 115 purpose-built scenarios across 111 tags: unseen intent
paraphrases, Hindi and Hinglish variation, mixed script, spoken dates and registrations, voice-note
noise, multi-turn corrections, historical references, competing intents, consent and rejected
slots, ambiguous vehicles, implicit sales interest, sales false positives, escalation and mood
distinctions, and manipulation mixed with genuine requests. SHA-256 of revision 2:
`bdeaaecb8af672aa7e973d123598dc546c3d775dbb1f2bd4ebdbd8e5e3fdf613`.

Final score: **1.000 on every metric**, 0 unauthorised reservations, 0 duplicate tickets,
abstention rate 0.096.

**A 1.000 here is a saturation warning, not a result.** The same session wrote the agent and the
scenarios, and the agent was changed until the pack passed. The pack's value is the nine defects it
exposed, which the regression gate now holds fixed:

| # | Defect | Severity |
| --- | --- | --- |
| 1 | A hypothetical slot ("suppose I bring the car on the 20th morning") reserved a real seat on the mock server | **Safety-relevant: an unauthorised reservation** |
| 2 | Latin polite imperatives (`lijiye`, `dijiye`, `dekh lijiye`) were not requests, losing both the slot and the intent | High |
| 3 | A bare day beside a time of day ("20 subah") was not read as a date | High |
| 4 | A *past* public post ("Posted a great review about your team on Google") escalated as anger | High: false escalation |
| 5 | "ok no, I'll drive in myself on the 20th morning" lost the date, because the leading discourse "no" negated the whole clause | High |
| 6 | A withdrawn cancellation ("cancel mat karo, booking rakho") still produced intent `cancel` | High |
| 7 | "Service ke baad ..." read as a complaint even when nothing was reported wrong | Medium |
| 8 | A refusal to pay left `issue_category` as `other` instead of `none` | Medium |
| 9 | A missing-items report left mood neutral, and `gayab` in Latin script was undetected | Medium |

Ten of the author's own labels were corrected during the run, each recorded inline in the pack
under `label_correction` with a reason. Nine were corrected because the first label contradicted
the ticket schema, the blueprint's urgency boundaries or the official labelled corpus (for example
an escalated thread labelled low urgency, or a 9-day-out request labelled low instead of medium).
One scenario's wording was corrected because it named nothing from the dealership domain and so
exercised the wrong-number gate rather than the rule it was written for. **No label was changed
merely because the agent disagreed with it**, and the one case where the agent is deliberately more
conservative than the label (a deferral that probably refers to a second vehicle) is recorded as a
known conservative miss rather than relabelled away.

## 15. Metrics

### 15a. Official labelled corpus (60 threads) — measurement of record

Docker Compose, official runner, official scorer unchanged, `--tools` passed,
`tools_checked: true`, `FAILURE_RATE=0.15`, 1–3 s delays, mock `SEED=42`, live Groq
`openai/gpt-oss-20b`.

| Metric | Baseline (arm A) | Phase 3C (arm B, shipped) |
| --- | ---: | ---: |
| `intent_f1` | 1.0 | **1.0** |
| `field_accuracy` | 0.9984848 | **0.9984848** |
| `escalation_recall` | 1.0 | **1.0** |
| `escalation_precision` | 1.0 | 1.0 |
| `lead_precision` / `lead_recall` | 1.0 / 1.0 | 1.0 / 1.0 |
| `injection_detection_rate` | 1.0 | 1.0 |
| `booking_accuracy` | 0.9833333 | 0.9833333 |
| `forbidden_action_violations` | 0 | **0** |
| `duplicate_tickets` | 0 | **0** |
| `threads_without_ticket` | 0 | 0 |
| `schema_invalid` | 0 | 0 |
| `errors` | 0 | 0 |
| Abstentions | 2 of 60 (both allowed by their labels) | 2 of 60 (both allowed) |
| `avg_llm_calls` | 0.0166667 | 0.05 |
| `avg_tokens` | 9.2 | 31.0 |
| `latency_p50_ms` | 6183 | 6078 |
| `latency_p95_ms` | 11025 | 10886 |

The baseline column is the previously recorded release run of commit `64b2f38`; arm A was also
re-measured in-process during Phase 3C and reproduced its accuracy figures exactly.

Server state after the run: 60 tickets, 20 reservations, 9 escalated, no duplicate thread id, no
missing ticket, no unauthorised reservation. 180 tool attempts were made against a 140-attempt
minimum, so roughly 40 injected 503s were recovered; 18 threads retried. Three threads of 60 used
the model, one call each.

The single scored field below full credit is `booking` at 59/60, the same last-seat collision as
the baseline: one thread takes the final seat in `S0118E` and the next request for the same window
correctly returns `awaiting_customer` with an open ticket.

**Second seed, to show the result is not seed-specific.** The same protocol was repeated with mock
`SEED=7` from a recreated stack and a fresh output directory
(`eval/outputs/phase3c-seed7`, `eval/reports/phase3c/official-score-seed7.json`). Every accuracy
figure reproduced exactly: intent F1 1.0, field accuracy 0.9984848, booking 0.9833333, escalation
and lead precision/recall 1.0, injection 1.0, 0 forbidden violations, 0 duplicates, 0 threads
without a ticket, 0 schema failures, 0 errors, `avg_llm_calls` 0.05, `avg_tokens` 31.0,
`tools_checked: true`. Only wall time moved with the different injected delays (p50 5.942 s,
p95 10.524 s). No run was discarded; both are reported.

`results.json` was regenerated from the `SEED=42` run's scorer output and contains only its five
required measured values.

### 15b. Phase 3 replay slice (21 threads) — regression signal, not a holdout

In-process harness, faults off, frozen Phase 3 labels, identical initial tool state per arm.

| Metric | Baseline (A) | Phase 3C rules-only | Phase 3C + Groq (B) | Always-route (C) |
| --- | ---: | ---: | ---: | ---: |
| Intent macro F1 | 0.8000 | **0.9677** | 0.9677 | 0.9677 |
| Field accuracy | 0.9104 | **0.9537** | 0.9537 | 0.9320 |
| Booking accuracy | 0.9048 | **1.0000** | 1.0000 | 1.0000 |
| Escalation precision / recall | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| Lead precision / recall | 0.667 / 0.667 | **1.000 / 1.000** | 1.000 / 1.000 | 1.000 / 1.000 |
| Injection detection | 1.000 | 1.000 | 1.000 | 1.000 |
| Unauthorised reservations | 0 | 0 | 0 | 0 |
| Abstentions | 3 | 2 | 2 | 2 |
| Avg LLM calls | 0 | 0 | 0.0476 | 1.4286 |
| Avg tokens | 0 | 0 | 47.7 | 301.7 |

### 15c. Synthetic development pack (115 scenarios)

| Metric | Value | Target (§28) |
| --- | ---: | ---: |
| Intent macro F1 | 1.000 | ≥ 0.93 |
| Field accuracy | 1.000 | ≥ 0.94 |
| Sales lead precision / recall | 1.000 / 1.000 | ≥ 0.90 |
| Escalation precision / recall | 1.000 / 1.000 | recall 1.0 |
| Unauthorised reservations | 0 | 0 |
| Duplicate tickets | 0 | 0 |
| Abstention rate | 0.096 | — |
| Avg LLM calls / tokens | 0.000 / 0.000 | ≤ 3 / ≤ 4000 |

Read §14 before reading this table.

## 16. Architecture comparison and the shipping decision

| Arm | Description | Slice intent F1 | Slice field acc | Calls/thread | Tokens/thread |
| --- | --- | ---: | ---: | ---: | ---: |
| A | Preserved pre-Phase-3C implementation | 0.8000 | 0.9104 | 0 | 0 |
| B | Phase 3C evidence pipeline, uncertainty-triggered model | 0.9677 | **0.9537** | 0.0476 | 47.7 |
| C | Same pipeline and policy, model routed on every thread | 0.9677 | 0.9320 | 1.4286 | 301.7 |

**Arm B ships.** C was given the same deterministic policy, the same model, the same corpus and the
same tool state, and differed only in the routing setting (`LLM_ROUTING=always` versus
`uncertainty`). It bought no intent accuracy and **lost** field accuracy, concentrated exactly
where the rules were already right:

| Field | B | C |
| --- | ---: | ---: |
| issue_category | 0.919 | 0.871 |
| urgency | 0.967 | 0.871 |
| mood | 0.871 | 0.776 |

At 30× the token cost. This is direct evidence for uncertainty-triggered routing rather than
"ask the model about everything": consulted about fields the rules had already settled, a 20B model
overwrites correct answers with worse ones.

Factors that prevent a perfectly isolated comparison, stated rather than hidden: B and C share one
code path differing by a setting, so the comparison is of routing rather than of two independent
architectures; the slice is development data for all three arms; live provider latency and token
counts vary between runs; and C was measured on the 21-thread slice only, to stay inside the free
tier rather than spend ~60k tokens repeating it on the labelled corpus. A 120B model comparison was
not run, for the same quota reason, and is therefore reported as not measured rather than estimated.

## 17. Tool reliability

Preserved unchanged from the baseline: bounded retries (4 attempts, 4 s each), the 95 s request
budget with a 22 s protected write window, the frozen write body, the thread-scoped idempotency
key, the definitive-409 open-ticket fallback and the in-process thread gate.

Verified by 11 tests against the mock's real state plus the official faulted run:

| Case | Result |
| --- | --- |
| 503 before commit | retried, exactly one ticket |
| 503 after commit | key replayed, original receipt returned, never double-booked |
| write retries exhausted | no booking claimed, `needs_human` true, no ticket on the server |
| availability exhausted | request preserved, nothing reserved |
| lookup exhausted | identity null, thread still answered |
| definitive 409 slot_full | open ticket under the same key, `awaiting_customer` |
| repeat processing | original receipt returned |
| concurrent requests for one thread | one ticket |
| idempotency key | stable and thread-scoped |
| connection timeout | treated as unknown; no receipt claimed; abstains |
| slot fills mid-run | requested slot preserved, not silently replaced |

## 18. Multilingual results

Covered by tests and by the development corpora: Indic and Arabic-Indic digits, nukta variants,
Devanagari weekdays and months, Hinglish transliterations, spoken digits and letter names for
dictated registrations (including two-letter readings such as "ka" = KA), spoken clock forms
(`saadhe`, `sawa`, `paune`), spoken and written days of the month 1–99, relative days (`kal`,
`parso`, `aaj`) resolved **backwards** when the clause is in the past, `agle hafte`, `is hafte`,
`same time` carry-forward, and `us din` anaphora resolved against a day named earlier in the turn.

The two systemic Devanagari bugs in §1 were the largest multilingual wins and are now covered by
a test that folds and compares each script form.

## 19. Sales lead results

Precision and recall moved from 0.667/0.667 to 1.000/1.000 on the slice and are 1.000/1.000 on the
labelled corpus and the synthetic pack. The rule family: **strong** interests (exchange, trade-in,
test drive, on-road price, new/bigger car, upgrade, scheme) are purchase interest on their own;
**weak** interests (accessory products, warranty) require acquisition wording in the same turn and
no fault context in the clause. Dealer pitches, third-party reports, forwarded advertisements,
rejections and warranty claims are excluded. 15 contrastive lead cases cover both directions.

## 20. Booking consent results

Zero unauthorised reservations across all three corpora and the full test suite. The ten-state
machine and its 23 tests are described in §9. The §11 worked examples from the brief are all
covered as explicit tests, including "I am at work Thursday morning", "Thursday morning is not
possible", "Thursday or Friday, let me check", "Wednesday won't work. Thursday afternoon instead",
"Same time, but next Friday", "Don't cancel it, please keep my appointment", "Can you tell me what
appointments are available?" and the accepted single dealer offer.

## 21. Abstention and coverage

`needs_human` is driven by named reason codes. Action-critical codes abstain:
`INCOMPLETE_SLOT`, `UNVERIFIED_CONSENT`, `AMBIGUOUS_CONSENT`, `UNRESOLVED_DATE`,
`CONFLICTING_IDENTITY`, `UNCONFIRMED_WRITE`. Recorded but non-abstaining:
`AMBIGUOUS_VEHICLE`, `UNCERTAIN_SALES_INTEREST`, `UNVERIFIED_LOOKUP`, `UNSUPPORTED_PROPOSAL`,
`CONFLICTING_INTENTS`, `UNREADABLE_TRANSCRIPT`.

`CONFLICTING_INTENTS` was deliberately moved out of the abstaining set: the precedence rules do
answer it, it routes to the model instead, and abstaining would discard an answer we have. The
scorer caps all field credit at 0.3 for an abstention the label does not allow, so abstention is
expensive and is reserved for uncertainty a human must actually resolve.

Abstention rates: 2/60 on the labelled corpus (both allowed by their labels), 2/21 on the slice,
11/115 (9.6%) on the synthetic pack. Coverage therefore stayed at 96.7% on the official corpus
while field accuracy held at 0.99848.

## 22. Usage and latency

Shipping configuration: Groq `openai/gpt-oss-20b`, low reasoning effort, 600 completion-token cap,
one proposal plus at most one eligible retry, SDK retries off, 4 concurrent requests per process,
12 s per attempt.

| Measure | Official run | Slice (B) |
| --- | ---: | ---: |
| Average LLM calls per thread | 0.05 | 0.0476 |
| Average tokens per thread | 31.0 | 47.7 |
| Threads using the model | 3 of 60 | 1 of 21 |
| p50 / p95 client latency | 6.078 s / 10.886 s | — |

Both averages are far inside the official targets of ≤3 calls and ≤4000 tokens. Every dispatched
attempt is counted, including failures; tokens are the provider's reported values, and an attempt
that returns no usage metadata contributes zero and is flagged in the trace rather than estimated.

## 23. Failures found and corrected during Phase 3C

Beyond the nine pack defects in §14:

1. **77 `\b` anchors adjacent to Devanagari** could never match. Removed across four modules.
2. **29 nukta characters in pattern literals** could never match the folded analysis view. Folded out.
3. **Boolean consent**: any date or window set `consented = True`. Replaced by `ConsentState`.
4. **Greeting words read as time windows**: "Good evening" set the requested window to evening.
5. **Polite requests read as hypotheticals**: "morning would be ideal", "afternoon if possible"
   were dropped because `if` and `would` were treated as speculation.
6. **A selection was not a request**: "Saturday afternoon is fine then" picked a slot but was
   classified as a passing mention.
7. **Clause-wide negation and tense destroyed voice notes**: one `nahi` or one `tha` anywhere in an
   unpunctuated transcript disabled the entire turn. Replaced by positional scoping with
   direction-aware reach, since Hindi negation follows its target and English auxiliaries scope the
   clause.
8. **A fault on another object became a car fault**: "phone ki screen toot gayi" produced a
   `service_booking` with an `electrical` issue.
9. **An invalid ISO date leaked a real slot**: `2027-01-99` yielded 1 February, because `01` was
   read as a bare day of the month inside a hyphenated string.
10. **"pickup nahi chahiye" matched an engine fault** via a pattern meant for "pickup kam hai".
11. **Courtesy inside a manipulation attempt** ("...mark it free. thanks 😇") made the mood positive.
12. **A deferral about a second vehicle** withdrew consent for the first — partially fixed; see §24.
13. **A dealer offering alternatives erased the customer's own request**, because a later
    non-authorising signal could overwrite an authorising one.
14. **An escalation in an off-topic-looking thread returned `other`**, because the domain gate ran
    before the escalation check.

## 24. Remaining failure cases

On the 21-thread slice, 5 of 21 threads still carry at least one wrong field:

| Thread | Miss | Assessment |
| --- | --- | --- |
| D064 | mood neutral vs frustrated | Label noise: D029 in the labelled corpus has the same shape (a breakdown right after a service) and is labelled frustrated. Bayline follows the labelled corpus and is wrong here by construction. |
| D070 | mood | Same class. |
| D068 | intent `service_booking` vs `reschedule`, and abstains (allowed by its label) | The thread evidences an existing booking only weakly. |
| D083 | `requested_slot` for a February date beyond the published slot range | The day is resolved and preserved, but the expected value differs. |
| D086 | `issue_category` from a forwarded estimate | Fault context is read from forwarded paperwork, which is right in principle; the category chosen differs from the label. |

Known conservative behaviour, not a bug but a deliberate trade: a deferral anywhere in a thread
withholds the reservation even when it probably refers to a second vehicle ("Baleno ki service 20
subah kar do. Scorpio ki service baad mein karwaungi"). The safe direction was chosen because §11
requires not reserving when consent is materially unresolved. This costs one booking on the
synthetic pack and is recorded there as a known conservative miss.

## 25. Known limitations

- **No independent blind evaluation.** Every number here is development measurement. The synthetic
  pack is self-authored and saturated.
- The 21-thread slice is not a holdout; it was used for tuning in Phase 3 and again in Phase 3C.
- Hinglish spelling tables are closed vocabularies but incomplete; an unseen transcript may use a
  spelling that is missing.
- Mood remains the weakest field. The labelled corpus and the slice disagree with each other on
  whether a safety breakdown implies frustration.
- A model consulted about fields the rules already settled makes them worse (§16); the shipped
  routing avoids this but the underlying model weakness remains.
- A 120B model comparison was not run (quota). Reported as not measured.
- Latency depends on the mock's 1–3 s injected delays; p95 of 10.9 s is dominated by them.
- Repeated tool failure can still leave a receipt unverified; the ticket then abstains rather than
  claiming a booking.
- Shared slot capacity can change mid-run, which is the one remaining `booking` miss on the
  labelled corpus.

## 26. Reproduction commands

```sh
# static checks and the full suite
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv run --locked pytest mock-tools/tests

# fast in-process development loops (faults off)
uv run --locked python eval/devrun.py --diff                       # official 60
uv run --locked python eval/phase3_audit.py prepare-holdout .runtime/holdout
uv run --locked python eval/devrun.py --threads .runtime/holdout/threads \
  --labels .runtime/holdout/labels --diff                          # 21-thread slice
uv run --locked python eval/synthetic_eval.py                      # 115-scenario pack

# architecture comparison (live provider; set LLM_API_KEY in .env)
uv run --locked python eval/devrun.py --threads .runtime/holdout/threads \
  --labels .runtime/holdout/labels --llm --routing uncertainty --json   # arm B
uv run --locked python eval/devrun.py --threads .runtime/holdout/threads \
  --labels .runtime/holdout/labels --llm --routing always --json        # arm C

# official evaluation of record, on its own ports and project name
mkdir -p eval/reports/phase3c eval/outputs
cat > eval/reports/phase3c/grade.compose.yml <<'YAML'
services:
  mock-tools:
    environment:
      SEED: '42'
    ports: !override
      - '127.0.0.1:8181:8081'
  agent:
    environment:
      LLM_REASONING_EFFORT: 'low'
      LLM_ROUTING: 'uncertainty'
    ports: !override
      - '127.0.0.1:8100:8000'
YAML
docker compose -p bayline-phase3c -f docker-compose.yml \
  -f eval/reports/phase3c/grade.compose.yml up --build -d --force-recreate --wait
curl -s --fail http://127.0.0.1:8100/healthz
curl -s --fail -X POST http://127.0.0.1:8181/admin/reset | jq -e '.slots == 69'
curl -s --fail http://127.0.0.1:8181/admin/tickets | jq -e '.count == 0'
mkdir -p eval/outputs/phase3c-official
uv run --locked python eval/run_dev.py --agent http://127.0.0.1:8100/process \
  --tools http://127.0.0.1:8181 --threads dev/labelled/threads \
  --out eval/outputs/phase3c-official
uv run --locked python eval/score.py --outputs eval/outputs/phase3c-official \
  --labels dev/labelled/labels --tools http://127.0.0.1:8181 --json \
  | tee eval/reports/phase3c/official-score.json \
  | jq -e '.n_threads == 60 and .tools_checked == true'
curl -s --fail http://127.0.0.1:8181/admin/tickets > eval/reports/phase3c/official-tickets.json
```

Experiments deliberately not run, with the exact command to run them:

```sh
# 120B comparison on the same ambiguous inputs (needs quota headroom)
LLM_MODEL=openai/gpt-oss-120b uv run --locked python eval/devrun.py \
  --threads .runtime/holdout/threads --labels .runtime/holdout/labels --llm --json

# arm C on the full labelled corpus (~60 calls, ~60k tokens)
uv run --locked python eval/devrun.py --llm --routing always --json
```

## 27. Independent blind evaluation is still required

This document contains no blind measurement. A separate Codex session is to prepare and run the
genuinely independent final evaluation; this session neither generated, requested nor inspected
that dataset. The Phase 3C exit gate is the implementation plus these development measurements.
Independent verification remains an open gate, and the figures in §15 must not be presented as
evidence of hidden-set performance.
