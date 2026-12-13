# Booking accuracy: final-turn agreement and transport logistics

Booking was the weakest field in both the rules-only agent and the `semantic_e` layer. On the sealed 40-thread holdout, E scored 0.825, and booking accounted for 7 of its 12 remaining field errors. This change keeps the rule that the model alone can never authorize a write. It also adds one narrow policy case.

## What changed

**Final-turn agreement** (`agent/semantic_fusion.py`). The rules miss real bookings in three situations:

- the date and window sit in separate clauses ("kal subah main workshop launga, slot book karna");
- the customer re-affirms after an earlier deferral;
- the customer picks one of several offered slots ("20 ko office hai. 21 Jan evening final kar do").

E's model reading usually gets these right, but D and E recorded the slot as informational only. A recovered slot is now promoted to booking authority only when two independent readings agree:

1. The model reads consent as `confirmed` for a specific date and window.
2. The rules find, in the customer's final message alone, a live booking instruction and exactly one date and one window, written by the customer, matching the model's.

Anything in that final message that defers, sets a condition, withdraws, halts, cancels, asks a question, or says the customer will decide or confirm later vetoes the promotion. A day the customer rules out ("20 ko office hai") does not count as a second date. Availability, identity and the write boundary are unchanged downstream.

**Transport logistics** (`agent/policy.py`). A pickup or drop request where the customer's words contain no day or window at all, in any tense, condition or polarity, has no workshop slot to hold. It is now `not_needed` instead of `awaiting_customer`. Across seven cohorts from four independent authors, every such case is labelled `not_needed`. Every pickup labelled `awaiting_customer` names a time or carries an explicit deferral. Service visits are not affected.

## How it was measured

All cohorts below are exposed (none is blind). They were run with the unchanged official scorer and a fresh mock inventory per cohort, with tool faults off, so that only the decision logic differs between arms.

- **E mode.** Each thread's Groq `qwen/qwen3.8-27b` reading was recorded live once. The baseline and the candidate then replay the same readings, keyed by the exact prompt hash; a changed prompt fails the run. Replaying the unchanged baseline reproduced its live run exactly, with 0 of 40 outputs differing.
- **Design set.** Development-40, Intermediate-20 and Validation-40 informed the change.
- **Untouched check.** The first 22 Challenge-40 threads were not inspected in E mode before the check. Groq's free daily token limit stopped recording at 22.

| E mode (replayed live readings) | Booking | Field accuracy | Authorized stored | Required withholdings | Unauthorized / wrong slot |
| --- | ---: | ---: | ---: | ---: | ---: |
| Design set, 100 threads | 0.850 → **0.940** | 93.8% → **95.3%** | 17/22 → **21/22** | 78/78 → 78/78 | 0 / 0 |
| Untouched Challenge subset, 22 threads | 0.864 → **0.955** | 93.4% → **94.6%** | 6/7 → **7/7** | 15/15 → 15/15 | 0 / 0 |

| Rules-only, 640 threads, 8 cohorts | Before | After |
| --- | ---: | ---: |
| Booking accuracy (pooled) | 0.809 | **0.816** |
| Field accuracy (pooled) | 89.32% | **89.42%** |
| Cohorts with any metric lower | — | **none** |
| Unauthorized or wrong-slot reservations | 0 | 0 |

The cohorts are Official-60, Development-40, Intermediate-20, Primary-200, Validation-40, Challenge-40, Reserve-40 and Munshi-200.

## Not yet measured

- E mode on Reserve-40, the full Challenge-40, Official-60 under official faults, Munshi-200 and Primary-200. The free tier allows about 95 E-mode threads per key per day.
- A fresh unseen cohort. That is the next test.
- `results.json` still reports the rules-only Official-60 run.

## Known gaps

- Pickups tied to an existing appointment ("service date wahi rehne dena") are labelled `not_needed` in some cohorts and `awaiting_customer` in others, so they were left unchanged.
- A booking whose window appears only in the dealer's offer still relies on the rules' own acceptance detection.
