# Third-party attribution

## IncogRx

| Field | Value |
| --- | --- |
| Repository | <https://github.com/Nikitha1727/IncogRx> |
| Commit inspected | `2a521e6556332d3aec56434d5e987ece054cabb1` |
| Inspected on | 9 December 2026 |
| Licence file present | **No** |
| Stated authors | "Team Knull Void · Yugaantar DevForge · Track 3: Secret Wards — Shivanshu, Nikitha, Radhika, and Abhishek" (README) |
| Git authorship of record | every commit is authored by `shivanshu19 <shivanshushukla2602@gmail.com>` |
| Permission reported to us | Nipun Kalsotra states the repository owner (the `Nikitha1727` account) gave permission to reuse relevant code |

### Redistribution decision: no code was copied

Bayline contains **no copied or adapted IncogRx source**. Every Phase 3C module was written from
scratch for this repository. The reasons are specific, not precautionary:

1. **There is no licence.** Without one, the default position is all rights reserved, so there is
   no public grant to rely on.
2. **The work is attributed to four people, and the commit history names a different author from
   the account that gave permission.** Permission from the account hosting the repository does not
   establish a grant over code authored by Shivanshu, Radhika or Abhishek, or over the team's joint
   work.
3. Bayline is a **public** repository. Publishing unlicensed third-party code under our own history
   would misrepresent its provenance.

Phase 3C's brief is explicit that where redistribution rights for a component are unclear, the
concept should be implemented independently instead. That is what was done. The reuse permission
was therefore not exercised; it was used only as licence to **read and learn from** the repository.

### What was taken: ideas, not expression

Techniques are not copyrightable, and the list below records honestly which IncogRx ideas shaped
Bayline's design so that no reviewer mistakes them for original invention.

| IncogRx source read | Idea borrowed | Bayline implementation | Relationship |
| --- | --- | --- | --- |
| `incog/detect.py` (`norm_digits`) | Fold Indic digits to ASCII with a **length-preserving** translation so match offsets still map 1:1 onto the original string | `agent/extraction/spans.py` — `analyse()` builds an `origin` tuple mapping every analysed character back to its raw index, which is stronger than length preservation because it also survives case folding, nukta removal and whitespace collapse | Independently reimplemented; the mechanism differs |
| `incog/detect.py` (`find_spans`, `_merge`) | Classify identifier-bearing runs of text first, merge them into non-overlapping spans, longest-wins at an equal start | `agent/extraction/spans.py` — `SpanKind`, `protected_spans()`, `_merge()` | Independently reimplemented; same merge policy, different span vocabulary (registration, phone, money, distance, clock, duration, quantity, address, reference) |
| `incog/detect.py` (`redact_tokens` protected-range check, `_is_doctor`) | A weaker detector must not read inside a span a stronger one already explained; a title in front of a name changes what the name is | `agent/extraction/spans.py` — `blocked()`; `agent/extraction/dates.py` — date rules refuse any range a protected span covers, so an address, price, distance, phone or invoice number can never become a scheduling date | Independently reimplemented |
| `incog/link.py` (`Ev`, strong/weak evidence, merge vetoes) | Separate evidence that can stand alone from evidence that needs a second clue; two records that disagree are a conflict, not a vote | `agent/extraction/evidence.py` — `Strength`; `agent/extraction/identity.py` — `DISTINCT_MODELS` vs `FAMILY_MODELS`, `reconcile()` returning an explicit conflict flag; `agent/policy.py` — `CONFLICTING_IDENTITY` withholds the reservation while preserving the ask | Independently reimplemented for dealership identity |
| `incog/link.py` (`skel`, `translit`) | Phonetic skeletons for cross-script name comparison | **Deliberately not built.** IncogRx itself never merges on a phonetic match alone, and Bayline's brief forbids approximate name similarity as proof of identity. The mock `customer_lookup` already does server-side name matching, so a local phonetic matcher would add risk without adding capability | Rejected |
| `incog/dates.py` (`order_hint`) | Decide an ambiguous numeric date order from evidence in the document rather than guessing | `agent/extraction/dates.py` — tiered `DateHit` candidates where an explicit date outranks a day-of-month, a relative day and a weekday, and bare numbers are read only inside calendar-shaped wording | Independently reimplemented |
| `incog/pipeline.py` (two learning passes over the batch) | Learn gazetteers across a whole input batch | **Deliberately not built.** Bayline processes independent service conversations; cross-thread learning is forbidden by the Phase 3C brief and would leak one customer's data into another's ticket | Rejected |
| `tests/test_multilingual.py`, `person_a/phase2_detection_tests/trap_tests.json` | Test every rule with a `remove`/`keep` pair: the case that must fire and the near-identical case that must not | `tests/test_semantics.py`, `tests/test_consent.py` — contrastive pairs over the same vocabulary (lawyer threat vs lawyer recommendation, accessory purchase vs accessory fault, unsafe vs repaired, cancellation vs withdrawal) | Methodology adopted; all cases purpose-built for this domain |
| `person_a/phase5_hardening/`, `docs/TEST_REPORT.md` | Keep an independent synthetic fixture set, and report only figures that came from a real run | `eval/synthetic/pack.json` (115 scenarios), `eval/synthetic_eval.py`, `eval/PHASE3C.md` | Methodology adopted |

### Limitations observed in IncogRx

Read critically rather than copied, so the following were **not** carried over:

- Its detectors carry many very specific negative lookbehinds (for example suppressing a phone
  match after `SpO2 98`). This is the same brittleness Phase 3C set out to remove from Bayline, so
  Bayline uses typed spans and composable context rules instead of growing an exception list.
- `incog/link.py::add_value` wraps its quasi-identifier accounting in a bare
  `except Exception: pass`. Bayline does not swallow exceptions in extraction.
- Batch-level gazetteer learning is sound for one hospital release but would be a correctness and
  privacy hazard for independent dealership threads.
- Its own test report records 15/16 on linkage edge cases, so its identity policy is not treated
  as a reference answer.

### Nothing else was taken

IncogRx's medical privacy engine, patient pseudonymisation, date-shifting cryptography, document
and OCR processing, FHIR readers and hospital-specific rules are outside Bayline's problem and were
not read for reuse.

## Supplied Trackaroo material

`BRIEF.md`, `STARTER_README.md`, `LICENSE`, `schema/`, `dev/`, `mock-tools/`, `eval/run_dev.py`,
`eval/score.py` and `eval/requirements.txt` are the official starter kit
(<https://github.com/PratyushMishra-2nd/Trackaroo_Starter_Kit>, commit
`5b67e57aa45781c2f3fb5f3281ad393e37728fec`) and are byte-for-byte unmodified. Phase 3C verified
all 175 starter files against that upstream commit; only `.gitignore` and `docker-compose.yml`
differ, both of which this project legitimately owns and extends.

## Runtime dependencies

FastAPI, Uvicorn, Pydantic, HTTPX, Tenacity, the Groq SDK, jsonschema, React, Vite, React Router,
TanStack Query and Lucide are used through their public interfaces under their own licences. Phase
3C added no new runtime dependency.

## Earlier web prototype

Bayline's blueprint pages 16–17 guided the original landing and cockpit layouts. Landing patterns drew on Trackaroo and Toyotron. Queue and handoff patterns drew on Chatwoot and SupportFlow. [Trackaroo](https://www.trackaroo.in/) · [Toyotron](https://github.com/anbguye/hackutd-Toyota-Toyotron) · [Chatwoot](https://github.com/chatwoot/chatwoot) · [SupportFlow](https://github.com/Support-Flow/supportflow-agent)

The earlier workshop photograph was generated for Bayline with OpenAI ImageGen and exported as [workshop.webp](../web/public/workshop.webp) and [workshop-768.webp](../web/public/workshop-768.webp). The [current landing asset notes](PHASE4A_LANDING.md#branding-and-assets) describe the artwork in use today.

<details>
<summary>Original workshop photograph prompt</summary>

> Use case: photorealistic-natural. Original automotive editorial photograph for Bayline’s dealership landing page, wide landscape 3:2. A clean, working independent Bengaluru dealership service bay, photographed at eye level from behind a graphite unbranded compact SUV at rear three-quarter angle, parked slightly left of center. Side light and warm sunlight through big rectangular industrial windows, concrete floor with restrained amber markings, dark tool cabinets and overhead workshop tubes, one mechanic small in the far-right background. Rich graphite and warm neutral color, realistic texture, moody but readable. Keep lower right clear for HTML that will be added later. Show only the photograph, no overlay, lettering, readable plates, brand marks, or watermark.

</details>
