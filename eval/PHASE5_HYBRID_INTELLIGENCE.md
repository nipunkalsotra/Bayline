# Bayline Phase 5 hybrid intelligence study

The branch evaluates a targeted, evidence-grounded hybrid with Groq Qwen 3.8 27B. The comparison uses the exposed 200-thread primary package and its frozen 36-thread development subset. The reserve and Trackaroo’s own hidden set remain pending.

## Checkpoints and integrity

- Original Candidate A is `96dae793f100031f9267fc6157a93513b79cffec`. The audited Candidate B is the committed branch head `6d547db4ad6ece768b76b2a4c322cd8fe776d368`. Its freshly generated runtime manifest reproduced `62d02706d3403d4a0774372431a149340d563d274017fc2db32651f71069ff75`. [Candidate B manifest](phase5/intelligence/candidate_b_manifest.json)
- Candidate C uses frozen runtime manifest `327675973e256958121b8095973cd8a6eda0a16c5311b2f5593bef427344b2a4`. Its manifest records the tracked diff hash, source and dependency hashes, prompt and schema hashes, operational policies, and model settings. [Candidate C manifest](phase5/intelligence/runtime_manifest.json)
- The authorized primary archive matched SHA-256 `1cd95b3caf0da2296a6227f1b9ff7f217a5dc08d284ba0153fdd9565373caaec`. The archive, package and primary manifests passed verification, and all archived public contract files matched Candidate B byte-for-byte. The verified extraction and protected private raw runs are under `.runtime/phase5-intelligence/`. Historical runs copied from `/tmp` retain their original outputs and checksums. [Prior release validation](PHASE5_RELEASE_VALIDATION.md)

## Provider failure and correction

The Groq SDK was `1.7.0`. The original request used strict JSON Schema, temperature 0, low reasoning effort, a 600-token completion cap, a 12-second timeout and disabled SDK retries. Two independent synthetic conversations reproduced HTTP 400 `json_validate_failed` at the same evidence field enum with both 600 and 1,400 tokens. A follow-up probe exposed `sales_interest` in `evidence[].field`, where the schema expects `sales_lead`. This is post-generation schema validation. Historical run telemetry retained only `BadRequestError`, so individual historical errors remain unclassified. [Provider diagnostics](phase5/intelligence/provider_diagnostics.json)

The prompt encodes the chronology and speaker roles in JSON and names the governed evidence keys. Explicit names alone failed one strict-mode variant. GPT-OSS 20B and Qwen use JSON-object mode, schema instructions and the same strict Pydantic contract. GPT-OSS 120B uses provider strict mode, and Gemini uses its REST `generateContent` response JSON schema with the same local validation. Unsupported, truncated and invalid completions are recorded as failed proposals. HTTP status, normalized provider code, elapsed time, dispatched calls, and available token usage remain distinct. Provider response bodies and reasoning content stay out of runtime logs. [Groq structured outputs](https://console.groq.com/docs/structured-outputs) · [Gemini generateContent](https://ai.google.dev/api/generate-content)

The three Groq IDs were listed by the authenticated model endpoint and the free plan documentation. Two Gemini Flash versions were discovered. Gemini 3.8 Flash timed out on production-shaped and minimal synthetic probes. Its verified free fallback for the study, Gemini 3.6 Flash, returned HTTP 200 on the minimal native-schema probe. A Gemini 3.1 Flash-Lite access probe also returned 200. Gemini 3.6 Flash stopped the study on HTTP 429 `RESOURCE_EXHAUSTED`, after 21 attempts. Groq’s headers reported 1,000 daily requests for the Qwen model. The pacing used its published 8,000 tokens per minute and 200,000 tokens per day as upper bounds. [Groq free plan limits](https://console.groq.com/docs/rate-limits) · [Gemini standard pricing](https://ai.google.dev/gemini-api/docs/pricing?hl=en)

Production uses the official environment variables and the provider-specific default for reasoning. The isolated semantic runner first checks its matching provider-specific API key, then a matching `LLM_API_KEY`. The operational runner first checks `LLM_API_KEY` from a matching provider configuration, then the provider-specific key in its input env file. Experiments use private process configuration. The local `.env` supplies the owner's existing configuration and can override the defaults during development.

## Stage A · Model understanding

The sample contains four cases per official intent, evenly split between Candidate B’s intent hits and misses. It contains 9 English, 8 Hindi, 11 Hinglish and 8 mixed-script threads. Eight expect a reservation, eight require escalation, and three carry sales leads. It includes five date corrections, five withdrawals, four unknown-customer cases, and six voice transcripts. Its checksum and exact IDs were frozen before alternative model outputs were inspected. The model saw the same chronological turns, `thread.now`, role information, task, expected output shape and redaction rules. Expected labels were loaded by offline scoring. The isolated study had no tool access. [Frozen selection](phase5/intelligence/comparison_subset.json)

| Model and structure | Attempts | Valid JSON | Intent | Issue | Urgency | Mood | Sales interpretation | Escalation reason | Requested slot |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen `qwen/qwen3.8-27b`, JSON object, `none` | 36/36 | 36 | 31 | 31 | 27 | 29 | 35 | 35 | 36 |
| GPT-OSS `openai/gpt-oss-120b`, strict, `low` | 36/36 | 34 | 22 | 20 | 21 | 31 | 26 | 31 | 33 |
| GPT-OSS `openai/gpt-oss-20b`, JSON object, `low` | 36/36 | 33 | 19 | 21 | 22 | 26 | 17 | 26 | 30 |
| Gemini `gemini-3.6-flash`, native, `LOW` | 21/36 | 8 | 8 | 8 | 6 | 7 | 8 | 8 | 8 |

Each correctness column counts label matches over attempted cases, including failures in the denominator. Qwen matched all eight cancellation/reschedule intent labels and all ten non-null requested slots. The sample is small and does not estimate real-world booking recall. Gemini’s attrition prevents a comprehensive comparison. The shared 21-case slice, language and intent breakdowns, exact prompt hashes, reasoning tokens, missing usage, and latency statistics are in the machine-readable study. An offline scorer error initially interrupted two nearly complete Groq arms. The original outputs were preserved and the recovered run submitted the three previously unattempted cases. [Model comparison](phase5/intelligence/model_comparison.json)

## Stage B · Workflow integration

Replay inserted the same Qwen semantic proposals into each snapshot’s normal grounding and reconciliation path. Every arm used fresh local mock state, sequential lexicographic input, seed 42 and zero injected faults. Replay request and token counts describe the source model proposals consumed. Replay wall time measures local workflow handling. The live arm used per-thread pacing outside the official request timer.

| Configuration | Intent macro F1 | Official fields | Authorized writes | Model proposals consumed |
| --- | ---: | ---: | ---: | ---: |
| Candidate B rules control | .5349 | 82.53% | 6/8 | 0 |
| Architecture A · Candidate B reconciliation, Qwen replay | .5349 | 82.53% | 6/8 | 12 |
| Candidate C rules control, including calendar correction | .5349 | 83.96% | 7/8 | 0 |
| Architecture B · Targeted hybrid, Qwen replay | .5905 | 83.96% | 7/8 | 19 |
| Architecture C · Complex semantic-first, Qwen replay | .6353 | 83.96% | 7/8 | 33 |
| Broader follow-up trial, Qwen replay | .6101 | 83.96% | 7/8 | 23 |
| Selected targeted hybrid with scoped follow-up, Qwen replay | .5861 | 83.96% | 7/8 | 21 |
| Architecture B · Targeted hybrid, 120B replay | .5640 | 83.96% | 7/8 | 19 |
| Architecture B · Targeted hybrid, live Qwen | .5905 | 83.96% | 7/8 | 19 |

Every tested hybrid arm withheld all 28 prohibited reservations, had zero wrong-slot reservations, stored all eight mandatory escalations and preserved receipts. The live Qwen arm returned 19 valid proposals, used 23,906 reported tokens and measured 559 / 1,214 / 1,271 ms p50 / p95 / maximum. Its accepted changes fixed two intent judgments. [Architecture and live workflow records](phase5/intelligence/architecture_comparison.json)

Candidate B left intent unreviewed on 63 of its 78 deterministic misses across the exposed primary. In the subset replay, Architecture A routed two of 18 misses for intent and applied zero fixes. Architecture B routed seven of 18 and applied two correct changes. Architecture C allowed more helpful changes and one incorrect intent change on a case already wrong under rules. Much of the gap between raw model ability and final tickets comes from routing, quotation scope and contract-specific reconciliation. In particular, the model’s sales evidence cannot silently bypass deterministic acquisition checks, and its intent cannot rewrite an authorized appointment’s action. [Routing and reconciliation analysis](phase5/intelligence/routing_analysis.json)

Qwen is the measured semantic leader, had the best structured reliability in the study and produced better end-to-end intent results than GPT-OSS 120B in the matched replay. The complex semantic-first route consumed 33 proposals in the 36-case subset and would route about 85% of the primary before calls. The targeted branch keeps a direct path for routine requests and narrows follow-up review to later, unclassified questions. The broader follow-up rule had better subset F1 and would route 104 of 200 cases, beyond the useful quota margin for this experiment. The final scoped variant routed 85 of 200 in its preflight. These estimates are routing opportunities before provider failures. The selection prioritizes deterministic action safety, repeatable free access and useful intent gains within the measured budget.

## Calendar and remaining interpretation gaps

Candidate B’s destination-date parser validated the old weekday against the new explicit numbered date before splitting a directional move. Candidate C filters the existing source/destination boundary first and still checks destination consistency. The no-fault rules control recovered two of the 17 authorized misses, with zero new wrong or unauthorized reservations. New tests cover the corrected destination with independently phrased English, Hinglish and mixed-script requests and a conflicting destination date. [17-case booking investigation](phase5/intelligence/booking_recall_analysis.md)

Remaining gaps include spoken clock times, scope across unpunctuated turns, late reversal of a provisional query, and determining whether a request would create a second appointment. The scorer’s sale evidence screen requires both literal customer attribution and overlap with the oracle’s span. A quote outside that span can still require human adjudication. The cycle did not add accessory vocabulary or weaken first-party purchase checks. Safety escalation remains driven by current customer evidence and retains legal, safety and anger precedence. [Anti-overfitting audit](phase5/intelligence/anti_overfitting_audit.md)

## Reproduce

Use a new private output directory and the locked environment. Run the package verifier and freeze script from the Phase 5 harness. `lab` below denotes `.runtime/phase5-intelligence`; use fresh destination names when replaying.

```sh
lab=.runtime/phase5-intelligence
primary_seal=1cd95b3caf0da2296a6227f1b9ff7f217a5dc08d284ba0153fdd9565373caaec

uv run --locked python eval/phase5/freeze.py --out "$lab/reproduced-freeze"
uv run --locked python eval/phase5/verify_package.py \
  --archive "$HOME/Documents/Projects/Bayline-phase5-input/primary-200.tar.gz" \
  --sha256 "$primary_seal" --split primary \
  --candidate "$lab/reproduced-freeze/source" --out "$lab/reproduced-package"
uv run --locked python -m eval.phase5.intelligence.materialize_subset \
  --primary "$lab/reproduced-package/primary" --out "$lab/reproduced-subset"
uv run --locked python -m eval.phase5.intelligence.semantic_study \
  --subset "$lab/reproduced-subset" --out "$lab/reproduced-qwen-study" --env .env \
  --model qwen/qwen3.8-27b
uv run --locked python eval/phase5/run_batch.py \
  "$lab/reproduced-freeze/source" "$lab/reproduced-package/primary/threads" \
  "$lab/reproduced-package/primary/labels" "$lab/reproduced-primary" \
  --manifest "$lab/reproduced-freeze/runtime.sha256" --dataset-sha256 "$primary_seal" \
  --faults --seed 42 --provider-env .env --provider groq --model qwen/qwen3.8-27b \
  --routing contextual --reasoning-effort none --completion-tokens 600 --pace-s 11
uv run --locked python -m eval.phase5.score_actions \
  --run "$lab/reproduced-primary" --split "$lab/reproduced-package/primary" \
  --details "$lab/reproduced-primary-cases.json"
```

For replay, pass `--replay /path/to/raw.jsonl` in place of `--provider-env .env`. Keep separate records for each experiment, keep tool state fresh per run and compare the applicable seed, pacing, latency and provider settings. `eval/run_dev.py` and `eval/score.py` are the unchanged official runner and scorer. The supplemental action scorer reads stored tickets, final inventory and receipt state. `results.json` contains the five metrics from the official rules-only development measurement.
