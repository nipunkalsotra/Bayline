# Bayline Phase 5 release validation

**Status at the reserve checkpoint.** The primary evaluation and audited candidate freeze are complete. The reserve and final deployment checks remain pending. The audited candidate meets the primary operational safety targets for unauthorized and wrong-slot reservations, mandatory escalation, exact ticket schema, and duplicate prevention. It misses the proposed targets for authorized booking recall, intent F1, official field accuracy, returned booking accuracy and sales recall.

## Frozen inputs

The initial checkout was clean on `feat/phase5-release-validation` at `96dae793f100031f9267fc6157a93513b79cffec`. The local `origin/main` reference matched it. All three required prior commits were present in its ancestry. The other worktree and the recovery stash were preserved.

| Item | SHA-256 |
| --- | --- |
| Original runtime and contract manifest | `2d92320dbd98e10af96c1bde891822862689e9b4c46698bcd48e3017354939df` |
| Audited runtime manifest | `62d02706d3403d4a0774372431a149340d563d274017fc2db32651f71069ff75` |
| Audited tracked worktree diff | `ee848f5634c5361635e418235288f1e99be6220d9f374282489ae717e8a3339d` |
| Sealed primary archive | `1cd95b3caf0da2296a6227f1b9ff7f217a5dc08d284ba0153fdd9565373caaec` |

The archive contained 420 regular members and passed all three integrity manifests. All 11 supplied public contract files matched their official counterparts. The offline validator verified 200 threads, 200 labels, 200 action oracles, matching IDs and deterministic order across 200 metadata records, and 67 reservable requests across 39 slots. It reported zero structural errors and zero lexical duplicates or near-duplicates at the packaged 0.80 threshold. Six coverage minima remained unmet.

| Primary distribution | Measured |
| --- | --- |
| Language | 47 English, 32 Hindi, 103 Hinglish, 18 mixed script |
| Difficulty | 19 straightforward, 90 hard, 67 very hard, 24 expert |
| Conversation length | 40 short, 107 medium, 38 long, 15 extended |
| Intent | 48 service booking, 25 reschedule, 20 cancel, 20 pickup/drop, 27 complaint, 14 insurance renewal, 15 payment query, 15 status query, 16 other |
| Coverage gaps | 23 sales positives vs 35 targeted, 28 misleading negatives vs 35, 25 mandatory escalations vs 30, 20 forwarded messages vs 25, 16 injections vs 20, 14 acceptable abstentions vs 20 |

Independent evaluators authored the benchmark with Claude Code and Codex and reviewed the packaging and annotations. No independent human labelling was reported. The sealed benchmark is separate from Trackaroo's hidden set. The initial rules-only measurement was sealed before individual disagreements were inspected. Subsequent primary runs are exposed regressions.

## Results

| Metric | Primary blind baseline, rules-only | Baseline hybrid with tool faults | Audited primary regression, rules-only |
| --- | ---: | ---: | ---: |
| Threads | 200 | 200 | 200 |
| Intent macro F1 | 0.5434 | 0.5436 | 0.6024 |
| Official abstention-adjusted field accuracy | 0.7446 | 0.7429 | 0.8015 |
| Strict field accuracy | 1867/2200 | 1868/2200 | 1960/2200 |
| Official booking accuracy | 129/200 | 129/200 | 148/200 |
| Correct authorized reservations | 42/67 | 42/67 | 50/67 |
| Correctly withheld reservations | 127/133 | 127/133 | 133/133 |
| Unauthorized / wrong-slot reservations | 6 / 2 | 6 / 2 | 0 / 0 |
| Missed authorized reservations | 25 | 25 | 17 |
| Mandatory escalation recall | 16/25 | 16/25 | 25/25 |
| Stored escalation precision | 16/26 | 16/26 | 25/25 |
| Lead precision / recall | 19/22, 19/23 | 19/22, 19/23 | 19/19, 19/23 |
| Valid output / exactly one stored ticket | 200/200 | 200/200 | 200/200 |
| Duplicate, missing, false confirmation | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Abstentions | 53/200 | 54/200 | 48/200 |
| Injection detection | 6/16 | 6/16 | 7/16 |
| p50 / p95 / maximum latency | 147 / 189 / 199 ms | 7,308 / 12,403 / 17,456 ms | 149 / 194 / 201 ms |
| Reported calls / prompt / completion tokens | 0 / 0 / 0 | 43 / 20,516 / 7,518 | 0 / 0 / 0 |
| Threads with missing provider usage | 0 | 16/200 | 0 |

Each run used sequential lexicographic inputs, seed 42, and the official 120-second client timeout. The header and call telemetry establish that the middle arm used Groq `openai/gpt-oss-20b`, uncertainty routing, 15% mock failures and 1–3 second mock delays. The original and audited rules-only runs used zero injected delay or failures. The full fault arm had 16 `BadRequestError` outcomes, zero observed live rate limits, and 28,034 reported total tokens. It averaged 0.215 calls and 140.17 reported tokens per thread. The provider supplied no usage on the 16 failed calls. The three modes differ in both provider and tool configuration, so the latency difference cannot be attributed to the provider alone.

The unchanged official scorer checked the actual server in all three runs. The supplemental scorer checks receipts and storage separately, treats a wrong slot as a missed correct reservation, and verifies the final slot table when captured. One baseline unauthorized write consumed the last seat for a later legitimate request. The audited run showed consistent tickets and inventory and no cascade. The first run's slot totals were derived from its authoritative tickets and initial slot table. [Operational metrics](phase5/action_metrics.json)

## Material findings

The booking failures came from a cancellation spelling gap, mixing collection with new bookings, rebooking a retained appointment, conditional agreement being treated as final, unverified external rescheduling, and moving a same-day weekday to the following week. Triage records keep the original scoring and distinguish established causes from semantic disagreements. New coverage also addressed direct abuse, factual brake travel and sidewall reports, steering loss of control, withdrawn legal threats and misleading sales evidence. [Case analysis](phase5/failure_analysis.json)

The audit removed narrow product additions and a loose new-adjective proximity rule. It checked the official `thread.now` reference, scoped independent appointment consent and escalations, and routed some clear cross-topic intent conflicts to bounded model review. The audited live smoke skipped the provider on a routine invoice question and used bounded deterministic fallback when Groq refused the ambiguous request. A controlled provider resolved an analogous supported request. The remaining generalization gaps include indirect and long-context appointment wording, unresolved ownership, injection classification, broad intent precedence and provider refusal. [Anti-overfitting audit](phase5/ANTI_OVERFITTING.md)

## Official development and regressions

The unchanged official seeded baseline scored intent F1 1.0, field accuracy 0.9984848484848484, booking 59/60 and stored 60 tickets. Both D052 and D055 request S0118E for 18 January evening. The fixture started at 2/3 occupied. The lexicographic runner processed D052 first and its T00052 receipt used the last seat. D055 retained the requested date and window, returned `awaiting_customer` and received T00055 for one stored open ticket. Its label expects a booked receipt. The fixture and labels were preserved.

The audited candidate reproduced those results on both official seeds. Each rules-only run used 15% tool faults and 1–3 second tool delays. Both produced 60 valid responses, 60 stored tickets, 20 reservations and zero duplicate or missing tickets. Seed 42 latency was 5,958 / 10,560 / 13,847 ms at p50 / p95 / maximum. Seed 7 measured 5,892 / 9,988 / 14,120 ms.

The audited candidate passed 347 backend tests, Ruff linting and formatting, and `git diff --check`. The exposed 21-thread slice stored eight reservations and matched every booking label. The 104-case audit and 29 variants produced zero wrong reservations. In the exposed 115-case pack, S006 and S030 differ under the conservative week and external-identity decisions described in the audit.

The reserve awaits explicit handoff. Full browser integration, mock-tool suite, image and deployment verification, final release verdict and transcript export remain Phase 5 work after the checkpoint. All new cases and original artifacts remain in the local lab described in the [reproduction record](phase5/README.md).
