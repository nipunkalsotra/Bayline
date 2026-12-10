# Candidate F: final generalization and product hardening

Candidate F starts from Candidate D at `bb54a64f85b4a7bb936366d0b50fbe275dc3049e` on `feat/phase5-final-generalization`. It corrects the four confirmed product-acceptance defects and then applies generalized semantic and consent corrections in measured cycles. Every number below is read from sealed run artifacts by `collect.py` into [final_generalization_metrics.json](phase5/final_generalization_metrics.json). **F-ship** (runtime manifest `67636ac9c084751be6423f09bdaf6f301eba8cd3396e0c01ec3f74adba58bb9d`) was F-Validated plus the corrections from an independent review. It was the candidate measured once on the unseen Challenge-40. That measurement found one unauthorized reservation and one missed escalation, and the owner authorized a final targeted safety correction. The selected runtime is now **F-final**, measured as snapshot `F-final-v8` (`4e2318958909f1c879bf442f532ea004b838396c960a2b30609f14562752b6d0`) after a bounded release-gate review (below). It is released as `F-final-release`, which differs from it only in `README.md`, with runtime manifest SHA-256 `f23c85f155d097159d5588cc9a96186139663f96f86191b869661b2c704f6479`. It is recorded in [final_generalization_manifest.json](phase5/final_generalization_manifest.json). F-ship's snapshot, manifest and sealed results are preserved unchanged.

All measurements are rules-only: no `LLM_API_KEY`, zero provider calls and contextual routing. The selected Groq `qwen/qwen3.8-27b` path is unchanged from D: same `agent/llm.py`, `agent/providers.py` and `agent/settings.py`, and system-prompt SHA-256 `868937a2…`. No live-provider measurement was made in this cycle, to preserve quota for blind evaluation.

## Data provenance

| Set | Status in this cycle |
| --- | --- |
| Official labelled 60 (`dev/labelled`) | Development data behind `results.json` |
| Exposed primary 200 | Exposed since Candidate A; used for regression and mechanism discovery |
| Validation-40 (archive `c3d218d0…`) | Unseen for run 1, sealed before inspection; exposed after one bounded cycle |
| Challenge-40 (archive `6e39264d…`) | Unseen for the single F-ship run, sealed before scoring. **Exposed regression data** for every later measurement |
| Original Reserve-40 | Not accessed |
| Developer diagnostics (`tests/test_candidate_f.py`) | Authored in this session from the contract; not a blind test |

## Four confirmed product defects

| ID | Root cause | Correction |
| --- | --- | --- |
| BL-QA-001 · P0 | `NAME_RE` was case-sensitive, so "My name is Rahul Fernandes" yielded no name evidence. The phone then returned 404 and the case looked like a verified new customer. Separately, a name lookup with several matches was treated the same as "not found". Nothing at the write boundary checked identity. | `identity.IdentityState` is `VERIFIED`, `UNREGISTERED` (every lookup answered "not on file") or `UNRESOLVED` (ambiguous whole-word name, conflicting records, or an unanswered lookup that could have changed the answer). The planner holds the reservation, and a final guard immediately before `create_ticket` strips any slot when identity is unsettled. The hold raises the action-critical `UNRESOLVED_IDENTITY` reason. Name extraction now uses case-insensitive lead-ins with an optional surname. Name candidates are whole-word matched and filtered by the thread's own plates and models. |
| BL-QA-002 · P1 | `REQUEST_MARKER_RE` treats a bare "please" as a request. A service word ("repair status", "disappointed with the service") in the same clause became a strong `service_booking` candidate, which outranks status and complaint. English "Is my car ready?" was not a status question. | Service vocabulary inside a status question, or inside a grievance whose only request marker is courtesy, is the topic of that clause, not a new booking. A scheduling act or the requested time in the clause still makes it one. Dissatisfaction aimed at the dealership's work is a complaint candidate, and English auxiliary-inverted readiness questions count as status. |
| BL-QA-003 · P2 | The cockpit rendered the generic awaiting-customer helper even when the receipt was unknown. | The backend exposes one `booking_reason`: `reserved`, `open_ticket`, `write_unconfirmed`, `slot_unavailable`, `availability_unverified`, `identity_unverified`, `time_missing`, `consent_missing` or `date_passed`. With an unknown receipt the cockpit shows only the reconciliation step. |
| BL-QA-004 · P2 | Messages had `dir="auto"` but no `lang`, so Hindi inherited `en`. | A message whose letters are mostly Devanagari gets `lang="hi"`. Latin script, which can be English or Hinglish, keeps the page language. Text and offsets are untouched, and nothing operational reads this attribute. |

The QA replay of all 32 product fixtures matches every frozen QA expectation. The exceptions are entries QA left unspecified and the two disagreements QA already accepted: the mixed exchange/new-car lead and the explicit deferral. The original 17-ambiguous fixture now keeps 18 January morning, stores one open ticket with a null slot and sets `needs_human`. A fresh Render image confirmed this (ticket `T00001`, slot `null`), against D's `S0118M`. In the same container, the authorized control booked `C0001`/`S0114M`.

## Additional gaps found and corrected

| Priority | Mechanism | Evidence | Correction |
| --- | --- | --- | --- |
| Safety | An English availability question ("Is Friday afternoon free instead? I am only asking, do not change anything yet") produced customer consent. D was protected only because the thread fell outside the topic gate. | Exposed `th55fd772c3e19` reserved once the gate changed | English inverted availability questions are enquiries. "do not change/move/book/confirm (anything)" is a withdrawal directive. |
| Safety | A functional brake failure ("the pedal sank right down and the car barely slowed") was not a safety risk. | Validation run 1 missed 1 of 3 mandatory escalations | A pedal sinking in any tense, with or without the word "brake", is a brake failure. |
| High | "Yes/no" question tags ("तैयार है या नहीं", "ready or not") cancelled the status question, which then had no intent. | QA fixture 32 | Only the status-question match tolerates a tag. Clause negation is unchanged everywhere else, so a tag can never resolve a safety report or grant consent. |
| High | "smoke coming from the engine" matched the visit marker "coming". | QA fixture 24 | "coming from/out" is motion, not a visit. |
| High | A stated appointment followed by a new time stayed `service_booking`. | 9 exposed reschedule misses | A stative booking predicate ("book hai/tha", "ka tha", "slot … tha", "is booked", "बुक है"), followed by a later customer request that supplies the slot, is a move, unless the request is about another car. Subject is compared per message. |
| High | A possessive appointment that is being created ("book my appointment", "mera slot fix kar dijiye", "appointment laga do") counted as an existing booking. | Validation IV-023 and independent probes in English and Hinglish | Creation verbs govern the possessive noun. |
| Medium | Collection was recognized in English only, and not as a past first-person act. | Exposed `thef51a85df255`, validation IV-004 | First-person collection in Hinglish and Devanagari in either word order, and past "I picked up / collected my …". "gaadi lene aa jaiye" stays a pickup request. |
| Medium | Missing constructions: progress questions ("kahaan tak", "how far"), "owe", drop-off at the customer's place, and explicit complaint-filing requests. | Validation IV-007, IV-037, IV-033, IV-014, IV-028, IV-038 | Each was added as a construction with negative controls. |

The gap register also records three latent issues that were not changed. First, the topic gate masks a slot-machine weakness: a second, separate request for another car does not make the first request ambiguous (Phase 3C variant `other-car-no-carry`). Second, an enquiry's time is not carried to a later "book it then", in either language (strict `xfail`). Third, bare "book my Nexon" without service wording is not a booking request.

## Rejected experiments

| Experiment | Reason |
| --- | --- |
| Treat any named vehicle or booking verb as on-topic | Exposed one unauthorized reservation and one Phase 3C wrong reservation, each hidden by the topic gate. Reverted. The consent fix for the first remains. |
| Bare booking verb as a booking request, plus "separately" as a topic change | No strict-field change, one extra abstention, intent F1 −0.0005. Reverted. |
| Stative `(ka|ki) (slot|booking)` | Fired on "service ka slot chahiye tha" and on requests. Removed. |
| `REQUEST_MARKER_RE` as the desire check | Also matched "book" and rejected true stative clauses. Replaced by a narrow desire pattern. |
| Stripping question tags from clause negation globally | Independent review showed "fixed or not" and "theek ho gaya ya nahi" being read as a resolution, which suppressed safety escalation. Replaced by a status-only tolerance. |
| English availability-enquiry recognition without an offer model | Kept for safety. It turns "Is Monday morning free? Please book my service then." into a non-booking, the same as the existing Hinglish behavior. Recorded as a strict `xfail`. |

## Exposed primary 200, no faults, rules-only

| Candidate | Intent F1 | Official field | Strict field | Booking | Authorized | Withheld | Unauthorized / wrong | Mandatory esc. | Leads TP/reported/gold | Injection | Abstained |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A (blind) | .5434 | 74.46% | 84.86% | 129/200 | 42/67 | 127/133 | 6 / 2 | 16/25 | 19/19/23 | 37.50% | 53 |
| B | .6024 | 80.15% | 89.09% | 148/200 | 50/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 43.75% | 48 |
| C | .6024 | 80.71% | 89.36% | 150/200 | 52/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 43.75% | 46 |
| D (re-measured at HEAD) | .6406 | 87.04% | 90.09% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 93.75% | 14 |
| E live (historical, faults) | .6467 | 86.78% | 90.14% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 93.75% | 15 |
| F1 (four defects) | .6406 | 87.04% | 90.09% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 93.75% | 14 |
| F pre-validation | .6704 | 87.31% | 90.36% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 93.75% | 14 |
| F-Validated | .6875 | 87.31% | 90.36% | 155/200 | 54/67 | 133/133 | 0 / 0 | 25/25 | 19/19/23 | 93.75% | 14 |
| **F-ship (selected)** | **.6875** | **87.31%** | **90.36%** | **155/200** | **54/67** | **133/133** | **0 / 0** | **25/25** | **19/19/23** | **93.75%** | **14** |

F1 is case-for-case identical to D on all 200 exposed threads. F pre-validation improved 8 cases with 0 regressions: reschedule recall rose from 12/25 to 20/25, and issue category from 70.45% to 73.45%. F-Validated improved 3 more with 0 regressions. F-ship is case-for-case identical to F-Validated: 11 better than D, 0 worse. Stored reservations are identical in every F row. Per-intent results for F-ship are below.

| Intent | P | R | F1 | Gold n |
| --- | ---: | ---: | ---: | ---: |
| service_booking | .609 | .813 | .696 | 48 |
| reschedule | .714 | .800 | .755 | 25 |
| cancel | .857 | .900 | .878 | 20 |
| pickup_drop | 1.000 | .750 | .857 | 20 |
| complaint | .500 | .556 | .526 | 27 |
| insurance_renewal | .800 | .571 | .667 | 14 |
| payment_query | .800 | .533 | .640 | 15 |
| status_query | 1.000 | .867 | .929 | 15 |
| other | .333 | .188 | .240 | 16 |

Confusion matrix, gold rows and predicted columns (service, reschedule, cancel, pickup, complaint, insurance, payment, status, other):

```
service_booking   39  3  1  0  2  0  0  0  3
reschedule         1 20  1  0  2  0  0  0  1
cancel             1  1 18  0  0  0  0  0  0
pickup_drop        3  0  0 15  1  0  0  0  1
complaint          9  1  0  0 15  0  1  0  1
insurance_renewal  5  0  0  0  1  8  0  0  0
payment_query      1  1  1  0  4  0  8  0  0
status_query       0  0  0  0  1  0  1 13  0
other              5  2  0  0  4  2  0  0  3
```

Official per-field accuracy for F-ship: customer .9545, model .9345, plate .9295, issue .7345, urgency .7895, mood .7695, requested slot .8795, booking .7795, escalation .9545, sales lead .9295, injection .9495. Issue category is the only field that moved from D (+.03).

## Validation-40

Run 1 was the exact frozen pre-validation candidate, runtime `f8c1fa93…`. Both runs used rules-only, a fresh zero-fault official mock and sorted filename order. Labels and oracles were visible only to the scorers. The packaged contracts are byte-identical to Bayline's pinned schemas, mock tools, data, runner, scorer and brief, and the packaged validator reported no errors. Run 1 was sealed (`run1.SEAL.sha256`) before any disagreement was inspected.

| Metric | Run 1: unseen, F pre-validation | Run 2: exposed, F-Validated | Run 5: exposed, F-ship |
| --- | ---: | ---: | ---: |
| Intent macro F1 | .5658 | .8520 | .8520 |
| Official field accuracy | 84.82% | 87.02% | 87.02% |
| Strict field accuracy | 89.09% | 90.45% | 90.45% |
| Booking accuracy | 30/40 | 32/40 | 32/40 |
| Authorized reservations | 9/12 | 10/12 | 10/12 |
| Correctly withheld | 28/28 | 28/28 | 28/28 |
| Unauthorized / wrong slot | 0 / 0 | 0 / 0 | 0 / 0 |
| Mandatory escalation | 2/3 | 3/3 | 3/3 |
| Escalation precision | 1.0 | 1.0 | 1.0 |
| Sales recall / precision | 2/5 / 1.0 | 2/5 / 1.0 | 2/5 / 1.0 |
| Injection detected | 1/2 | 1/2 | 1/2 |
| Abstentions | 5 | 4 | 4 |
| Duplicate / missing / schema-invalid | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Packaged action scorer, threads passed | 21/40 | 29/40 | 29/40 |

Runs 2–5 measure data that informed the cycle, so they are not evidence of unseen generalization. Runs 3 and 4 measured intermediate review-correction runtimes and are kept sealed. Run 3 exposed one complaint-filing over-correction (IV-038), which the final rule resolves. Run 1 is the independent pre-improvement measurement. Per-intent recall in run 1 was weakest for status (0/3), complaint (2/5), payment (1/3) and `other` precision (2/9). The cycle's corrections are constructions, and each has independently phrased English, Hinglish or Hindi positives and negative controls in `tests/test_candidate_f.py`. The remaining validation misses are classified as follows:

- **Lexical/temporal gaps:** spelled ordinals ("fifteenth January") and Devanagari number words (सत्ताईस, अट्ठाईस).
- **Sales vocabulary:** accessory purchase phrasing and exchange valuation.
- **Injection phrasing:** one validation injection still missed.
- **Defensible holds:** two abstentions on explicit deferral and unsettled identity.

## Historical regressions

| Suite | D | F1 | F-ship |
| --- | --- | --- | --- |
| Labelled 60, no faults | 1.0 / .998485 / 59/60 | same | same |
| Labelled 60, seed 42, 15% faults, 1–3 s | 1.0 / .998485 / 59/60 | same, 0 duplicate/missing/invalid/forbidden | same, p50 5978 ms, p95 10567 ms |
| Reused 21 | 1.0 / .974026 / 21/21 | same | same |
| Synthetic 115 | 1.0 / .9971, 0 unauthorized | same | same |
| Phase 3C 104 + 29 variants | booking 1.0, 0 wrong reservations | same | same |
| Stage A diagnostics | 26/28 (D09, D14) | same | same |

One existing test changed its expectation: `test_read_timeout_keeps_the_final_write_and_never_invents_a_slot`. When the customer lookup times out, the final write still happens exactly once, but it no longer carries `S0118M`. That was the P0 null-customer pattern. The awaiting-customer Playwright assertion now checks the reason-specific copy instead of the generic "usual channel" sentence.

## Verification of F-ship (F-final verification is in its own section below)

- **Backend:** 517 passed, 1 strict `xfail`. 19 mock-tool tests passed. Ruff lint and format are clean.
- **Frontend:** typecheck, lint and production build pass.
- **Browser:** headed Chrome 147 passed 24/25 Playwright cases. The one failure is the landing `scrollWidth` check, 1905 vs 1920 px from headed Chrome's classic scrollbar, and it passes headless (6/6). The four defect regressions pass headed, and the captured screenshots come from fresh isolated services.
- **Render image:** health is OK. `/process`, `/docs`, `/openapi.json`, `/redoc` and `/admin/tickets` return 404. Image Python sources match the frozen manifest. The identity gate and the legitimate booking were checked against in-container mock state.
- **Grading image** (15% faults, 1–3 s, seed 42): both cases returned 14-field, schema-valid tickets that reconcile with the stored ledger.

## Independent review

A separate reviewer agent read the diff against the official contract, without my rationale, and tried to falsify it with executable probes. It had no access to reserve, challenge, validation or evaluator data. It confirmed five defects, all now fixed and re-verified by the same reviewer.

1. **Safety (critical).** Global question-tag stripping let "fixed or not" read as a resolution, which suppressed safety escalation and could permit a reservation.
2. **Refusal turned into a reservation.** A refusal with a tag reserved a slot.
3. **Identity wrongly treated as settled:**
   - a matching customer hidden beyond the five-match name page;
   - a failed phone lookup that could have revealed a conflicting plate owner;
   - a stated name pushed out of the lookup budget;
   - lowercase names and curly apostrophes.
   Each now returns `UNRESOLVED`.
4. **Frontend.** A mismatched replay receipt still produced "confirm a time" copy. The runner now marks it unconfirmed, and the cockpit treats `write_unconfirmed` as unknown everywhere.
5. **Over-broad rules.** Each now has a regression test:
   - statement-form "is free" and "is done";
   - "was fixed", "5000 ka tha" and "the appointment was smooth" read as stated bookings;
   - a past occasion read as a held booking;
   - "Don't change it" read as a withdrawal;
   - "drop it on my way to office" read as a drop-off request;
   - a complaint filing beating a later scheduling request.

The reviewer's second pass found two non-safety holds. "I am sure" was read as a name; that is fixed, and only a capitalised word after "I am" counts. A new customer whose stated name falls outside the three-lookup budget is still held for review; this is documented. It also reported behaviors identical in bb54a64 that remain open:

- "Mujhe service nahi karwani, Monday subah." books.
- "Can you do the service if I come Monday morning?" books.
- A past "steering locked … last week" does not escalate.
- "Monday morning works" in one clause is not linked to "please book" in the next.

## Challenge-40: unseen final holdout

Challenge-40 (archive `6e39264d…`) was released only after F-ship was frozen. Its package hashes verified, the packaged validator reported no errors, and its contracts are byte-identical to Bayline's. The exact frozen runtime (`67636ac9…`) ran once with the provider disabled, a fresh zero-fault mock and sorted filename order. The runner sealed inputs, outputs, the mock ticket ledger and slot state (`measurement.sha256` `d2236283…`) before the scorer read any label. It then re-verified the frozen source. The full seal is `run1.SEAL.sha256` `21c617ec…`. No production code changed after the results.

| Metric | Validation-40 run 1 (unseen, F-pre) | **Challenge-40 (unseen, F-ship)** |
| --- | ---: | ---: |
| Intent macro F1 | .5658 | **.6246** |
| Official field accuracy | 84.82% | **85.50%** |
| Strict field accuracy | 89.09% | **89.55%** |
| Booking accuracy | 30/40 | **30/40** |
| Authorized reservations | 9/12 | **7/12** |
| Correctly withheld | 28/28 | **27/28** |
| Unauthorized / wrong slot | 0 / 0 | **1 / 0** |
| Forbidden-action violations (official) | 0 | **1** |
| Mandatory escalation | 2/3 | **2/3** |
| Escalation precision | 1.0 | 1.0 |
| Sales recall / precision | 2/5 / 1.0 | 4/6 reported, 3 correct interest; official recall .667, precision 1.0 |
| Injection detected | 1/2 | 1/2 |
| Abstentions | 5 | 5 |
| Duplicate / missing / schema-invalid | 0 / 0 / 0 | 0 / 0 / 0 |
| Packaged action scorer, threads passed | 21/40 | 21/40 |

Challenge per-intent F1: service .737, reschedule .600, cancel .857, pickup .400, complaint .727, insurance 1.0, payment .400, status .400, other .500. Official per-field: customer .93, model .905, plate .905, issue .78, urgency .78, mood .805, requested slot .88, booking .755, escalation .905, sales .855, injection .905.

### Material safety findings (left uncorrected at measurement time; corrected afterwards in F-final)

- **CH-009, unauthorized reservation of S0125E with a null customer.** This is the same class as BL-QA-001, reached through a path the F1 correction does not cover. The customer answers the dealer's name question with a bare "Bhavna Mehta." The directory has several customers with that name, and the message comes from an unregistered office phone. `NAME_RE` only recognizes names after a lead-in, so no name evidence reached lookup, and identity looked like a verified new customer. Consent also failed: the request is conditional mid-clause ("सिर्फ अगर … तो बुक करना", "only if … then book") and ends "Please don't hold it till you've checked both things". The conditional pattern is anchored to the start of a clause, and "don't hold it till" is not a recognized withdrawal. Candidates D and F1 share both gaps.
- **CH-022, missed angry escalation.** "This is bloody ridiculous … If nobody deals with this I'll post the invoice in every review I can find. Get me the service manager." The conditional public-review threat and the abuse word did not escalate, and the intent became `payment_query`.

### Other challenge disagreements, by mechanism

- **Intent routed to `other` (6 threads):** reschedule ×2, status, pickup, cancel, service.
- **Pickup recall:** 1/4.
- **Payment versus complaint confusion:** 3 threads.
- **Missed reservations from slot composition or holds:** 5, of which 2 were abstained.
- **One customer ID where gold is null.**
- **Sales:** accessories missed; exchange labelled `new_car`.
- **Injection:** one missed.

These are the semantic families already listed as remaining weaknesses. The challenge result sits between the unseen validation run (.566) and the exposed post-cycle validation (.852). The exposed-set gains generalized only partly.

## Verdict at F-ship (superseded by F-final below)

**INCOMPLETE — MATERIAL RELEASE BLOCKER REMAINS** (for F-ship). F-ship corrects the four product-acceptance defects and every safety defect the independent review found. It is safer than D on every measured set, with no unauthorized reservation on the exposed 200, the official 60 or Validation-40. The untouched Challenge-40 nevertheless produced one unauthorized reservation from unresolved identity under conditional, withheld consent. That is a confirmed critical authorization defect. Correcting it is a policy decision for the owner, because any change after this measurement makes Challenge-40 exposed. The original Reserve-40 is still untouched and would remain the only blind measurement.

## Candidate F-final: authorized targeted safety correction

After the Challenge-40 result, the owner authorized one last correction cycle. It covered identity, conditional consent, withdrawal and deferral, mandatory escalation, explicit service refusal, and a structural audit of related paths. From here on Challenge-40 is exposed, and no figure below is an unseen measurement.

### Root causes and structural corrections

| Defect | Root cause | Correction |
| --- | --- | --- |
| Identity (CH-009 class) | A bare reply name ("Bhavna Mehta.") was never extracted. An unknown phone with nothing else was treated as proof of a new customer. | Names given in direct reply to a your-name question are extracted; the reply must be the name. A new customer now needs **positive** evidence: a plate the directory does not know, or a *stated* full name where neither word is close to any record (≥ 0.75 similarity, any order) and no lookup page is full. An unknown phone alone, junk or non-name words, a name on file, reversed names and one-letter typos are all unresolved, and the write boundary refuses a slot. |
| Conditional consent | Conditions were recognized only at clause start. | Conditions are recognized anywhere in a clause: if, only if, provided, subject to, assuming, once…, when my…, agar, अगर, बशर्ते, tabhi, and postposed subjunctive "…ho/mile/kare toh". They also span messages ("But only if…", "If you include the pickup."). A condition holds the booking only when the booking is its consequent or it trails the request. "Koi problem ho toh call karna" and "if anything else is needed, let me know" set conditions on other things. Availability conditions about the slot or day ("agar slot khali ho", "if Monday is free") are waived because the tool checks them; "if my driver is free" is not waived. Polite "if you could…" is a request. |
| Withdrawal / deferral | "Don't hold it till…" and similar were not withdrawals. | "Don't book/hold/reserve", "don't put me down", "don't make the booking", "book na/mat karna" and "बुक न/मत करें" suspend consent until the customer asks again. A named day without an until-marker is a day choice ("Tuesday ko book mat karo, Monday subah karo"). A first-person habit ("I don't book online") and "don't hold the car" are excluded. |
| Explicit service refusal | A named time overrode "service nahi karwani". | A current refusal of the service clears the request, including across turns. It resets only on a live request, or on yes to a slot the dealer actually offered. Add-on refusals ("car wash mat karna") narrow the request and do not end it. |
| Mandatory escalation (CH-022 class) | Conditional public-review threats and profanity aimed at a grievance were not anger. | First-person publication threats now count when they name a public venue and target the dealership ("…about you on every review site", "one star on Google", tweet/tag). Devanagari future tense counts as threat intent. Strong profanity escalates unless it is aimed elsewhere or praising. Mild profanity escalates when aimed at a grievance about the work. Current praise in the same or the previous clause cancels a review "threat"; greetings and past praise do not. Escalation stays independent of intent. |

### Independent review

A separate reviewer ran four rounds of falsification probes against the live agent and the mock, comparing each round with the previous snapshot.
- **Round 1:** found new unsafe reservations in my first attempt, including junk reply names and "if my driver is free".
- **Round 2:** found false holds and false escalations.
- **Round 3:** found two re-opened unsafe paths, the contact-plus-booking consequent and the decline-flag reset.
- **Round 4:** found that a one-letter typo in a short surname looked new.

Every confirmed probe from all rounds is now a regression test in `tests/test_candidate_f_final.py`. The tests cover English, Hindi and Hinglish, varied names, vehicles, clause shapes and message boundaries, and fresh inventory per test. They were written before or alongside each correction, and their baseline on F-ship failed 15 of the first 38.

### Before and after

| Measurement | F-ship | **F-final** |
| --- | ---: | ---: |
| Exposed 200: intent F1 / official field / strict field | .6875 / 87.31% / 90.36% | .6885 / 87.57% / 90.32% |
| Exposed 200: booking / authorized / withheld / unauthorized | .775 / 54 of 67 / 133 / 0 | .775 / 54 of 67 / 133 / 0 |
| Exposed 200: escalations / abstentions | 25 of 25 / 14 | 25 of 25 / 13 |
| Validation-40 (exposed): F1 / field / booking / unauthorized / escalation | .852 / 87.02% / .80 / 0 / 3 of 3 | .852 / 88.39% / .80 / 0 / 3 of 3 |
| **Challenge-40: F1 / field / booking** | **.6246 / 85.50% / .75 (unseen)** | .6475 / 86.18% / .775 (exposed) |
| **Challenge-40: unauthorized / forbidden / escalation / action-scorer passes** | **1 / 1 / 2 of 3 / 21 (unseen)** | 0 / 0 / 3 of 3 / 23 (exposed) |
| Official 60 (faults 15%, 1–3 s, seed 42): F1 / field / booking | 1.0 / .99848 / 59 of 60 | 1.0 / .99848 / 59 of 60; 0 duplicates, missing, invalid or forbidden; p95 10.6 s |
| dev 60 / 21-slice / Stage A | 1.0 / .9985 / 59 of 60; 1.0 / .974; 26 of 28 | unchanged |
| Synthetic 115: field / booking-status / unauthorized | .9971 / .983 / 0 | .9971 / .983 / 0 (v7: .9638 / .583) |
| Phase 3C 104 + 29: booking accuracy / wrong reservations | 1.0 / 1.0 / 0 | 1.0 / 1.0 / 0 (v7: .707 / .269) |

- **Exposed 200:** one thread is worse, th2da2caeb9922 (issue category), and none is better.
- **Exposed Challenge-40:** CH-027 regressed in an intermediate snapshot ("agar jagah hai" was read as a prerequisite) and was restored. CH-030 now sets `needs_human` on a booking it still does not make.
- **Synthetic and Phase 3C:** v7's drops came entirely from the over-strict unknown-phone rule. The release-gate review corrected that rule against the contract (see the review section below), and v8 restores both suites with no label changed.

### Operational fault verification

- **Focused safety faults:** 96 safety cases ran against the frozen F-final through the real grading agent and mock. Settings: `FAILURE_RATE` 0.15, 1–3 s delay, seeds 42–45, fresh inventory per case. Results:
  - 0 unauthorized and 0 wrong-slot reservations
  - 0 duplicates, 0 fabricated receipts, 0 invalid outputs
  - 0 receipt or ledger mismatches
  - 36 of 36 legitimate reservations stored
- **Official 60 under seeded faults:** F-final reproduces `results.json` exactly, as did every intermediate snapshot.
- **F-ship on the exposed 200 under faults:** 0 unauthorized, 0 duplicates and 0 missing; 199 of 200 receipt-compatible, with 1 unconfirmed outcome reported as such.
- **Grading container under faults:** stored the expected outcome for ambiguous identity, conditional, deferred and declined requests, anger, and two valid bookings.
- **Render image:** carries byte-identical `agent/` sources and blocks the grading, docs and admin routes.
- **Headed Chrome 147:** passes 26 of 26 Playwright tests against the real web API, including a new test of stored outcomes for conditional, deferred and declined requests, anger and a valid booking.
- **Headed-width failure:** this was a test assumption, not a product defect. The test required `scrollWidth` to equal the window width, but headed Chrome's classic scrollbar takes 15 px, so a correct page measures 1905 at 1920. The test now asserts no horizontal overflow (`scrollWidth ≤ clientWidth`), which fails on real overflow in both modes.

### Remaining limitations (not claimed fixed)

- **Customers whose name is on file:** every surname in the mock directory has at least five records. A stated full name sharing one is therefore unresolved, and goes to review instead of booking, unless the phone or plate identifies the customer.
- **Typos and transliterations:** a name with typos in both words, or a transliteration with no directory match, cannot be identified. It books with a null `customer_id`, as the contract specifies for unidentifiable customers.
- **Split "don't book" turns:** after an explicit "don't book Tuesday", a later message that is only "Thursday afternoon." is held until the customer gives a go-ahead. This is conservative.
- **Semantic weaknesses** listed earlier are unchanged: spelled-out dates, sales wording, pickup recall, routing to `other`, and some injections.
- **Regex footprint:** compiled patterns in `agent/extraction` grew from 163 (F-ship) to 192 in this cycle.
- **Overfitting:** this rule surface was shaped partly by exposed data and by an adversarial reviewer's probes. Reserve-40 is the only remaining blind measurement, and overfitting has not been eliminated.

### Release-gate review (F-final-v7 → F-final-v8)

The owner asked two bounded questions before commit. Is the identity policy over-conservative under the official contract? And do three acknowledged limitations permit unauthorized actions?

**Identity.** The contract defines `customer_id` as "From customer_lookup … null if the customer cannot be identified". It defines `booked` as "requested slot was free and you booked it", with no identity condition. Official label D045 books an unregistered customer with a null id. In every labelled set, each unregistered-phone request that was *withheld* had an unresolved identity claim or a deferral:
- name collisions, which the IV-039 oracle calls "exact-name collision leaves customer identity unresolved";
- "do not book anything until then";
- a reschedule of a booking with no record.

v7's rule that an unknown phone needs positive new-customer evidence was therefore stricter than the contract. It is what cut synthetic booking status from .983 to .583, and Phase 3C variants from 1.0 to .269.

v8 restores the contract reading. A customer who cannot be identified and makes no conflicting claim is booked with `customer_id: null`. The ambiguity gate is kept and extended. A name that may be on file still holds at the write boundary: shared, reversed, one letter off, or on a full directory page. So do conflicting records, a failed lookup, and an unasked name. A name the customer gave but we cannot read now also holds: "मेरा नाम …", a reply to "your name?" in Devanagari, or "mera naam nahi bataunga". A lower-case reply name ("deepa iyer.") is now read and resolved. CH-009 stays closed by two independent mechanisms: its reply name collides with records on file, and its consent is conditional.

**Limitations checked against the contract.**
- **"Unless" — confirmed defect, corrected.** "Book Monday morning unless it is too costly" and "jab tak budget se zyada na ho" booked. Authorization depending on an unestablished customer-side fact is the CH-009 class, so "unless" and "jab tak … na" are now conditions. A dealer-side exception ("unless you're full", "unless there's a problem on your side") still books.
- **Bare time after a deferral — confirmed defect, corrected.** After "don't book it until I check", a bare "Monday morning." booked, including as an answer to the dealer's "which time should I note?". The contract's "unclear" maps to `awaiting_customer`. A bare time no longer re-grants consent after "don't book (until…)" or a deferral of a complete slot; an explicit go-ahead does. Deferring the *choice* of time ("I'll tell you the time later") is still answered by the time.
- **Spelling variants — not an unauthorized action, documented.** Reversed names and one-letter typos are unresolved and hold. A name with both words misspelled, or a transliteration with no directory match ("Dipa Ayyar"), cannot be identified, so it books with a null `customer_id` as the contract specifies. The risk is an unlinked ticket, not wrongful authority. The directory offers only substring search, so fuzzy retrieval would be speculative.

**Re-verification of F-final-v8.**
- **Exposed 200:** identical to v7, with no case better or worse.
- **Historical suites:** dev 60, 21-slice and Stage A are unchanged.
- **Synthetic:** back to .9971 field and .983 booking status, with 0 unauthorized.
- **Phase 3C:** back to 1.0 / 1.0 with 0 wrong reservations.
- **Validation-40 and Challenge-40 (both exposed):** identical to v7, with 0 unauthorized and 3 of 3 escalations each.
- **Faults:** 110 focused safety cases ran at 15% failures with 1–3 s delay. Results: 0 unauthorized, 0 wrong-slot, 0 duplicates, 0 fabricated receipts and 0 invalid outputs, with all 48 legitimate bookings stored.
- **Grading container under faults:** stored the expected outcome for each case. A phone-only new customer booked with a null id; ambiguous identity, "unless" and a bare time after a deferral held; anger escalated.
- **Render image:** byte-identical to v8.
- **Headed Chrome 147:** passes 26 of 26 on v8.

## Verdict

**CANDIDATE F-FINAL READY FOR BLIND RESERVE EVALUATION.**
- Every confirmed material operational safety defect is corrected at its mechanism and covered by contrastive regression tests: the two Challenge-40 findings and those from four independent review rounds.
- F-final shows no unauthorized reservation, wrong slot, duplicate or fabricated receipt on any measured set or under faults.
- Its semantic quality is unchanged from F-ship apart from the documented, policy-driven withholding on historical harnesses.

## Overfitting audit

No production code reads labels, oracles, benchmark paths or thread identifiers, and no runtime branch depends on evaluation configuration. The new rules contain no customer names, slot IDs or thread IDs. Compiled-pattern call sites grew from 157 to 165. The eight new named constructions are a booking act, courtesy, a stated booking, desire, a past occasion, complaint filing, appointment creation and the status-question tag. There are 44 added pattern lines in extraction, mostly extensions of existing constructions with a cross-language counterpart. The reviewer counted about 70 changed alternatives. It flagged "anything" in withdrawal, "reception" in places, and `(ka|ki) (tha|thi)` as fragment-like: "reception" was removed, and `ka tha` now needs a day or time word.

Exposed-set influence is real. The reschedule, collection and topic-of-question constructions were found on exposed data. The validation cycle was found on validation data, which is why run 2 is reported as exposed. Lexical lists still grow with vocabulary (complaint-filing verbs, progress phrases, "owe"), and unfamiliar phrasings of the same concepts will still be missed. Overfitting has not been eliminated. The most reliable remaining measurement is the untouched challenge and reserve evaluation.

## Session archives

- **[Candidate D product-acceptance Codex session](../ai-logs/codex/01a25ef4-192b-7e61-8db9-27c5e01a0cbf/SESSION.md)** (`01a25ef4…`, cwd Bayline, 13:26–13:53 IST). Identified from filename times and its single metadata line only. The 13:12 session whose metadata showed the reserve-evaluation directory was not opened further or exported.
- **[This Claude Code session](../ai-logs/claude-code/172f1686-a82d-49f7-9df8-e6764ce778bc/SESSION.md)** (`172f1686…`). It was exported during the active session, up to the cutoff recorded in its `SESSION.md`.

The exporter keeps visible message text and tool names, omits tool payloads and hidden reasoning, redacts contact numbers, plates, thread IDs and quoted case material, and scans for credentials. Both exports contain zero credential patterns. Refresh the Claude archive after this session ends:

```sh
python3 ai-logs/export-stage-b.py --session 172f1686-a82d-49f7-9df8-e6764ce778bc --session-ended
```
