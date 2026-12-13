<h1 align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/readme/banner.png">
    <img src="docs/assets/readme/banner.gif" width="1120" alt="Bayline. Every service conversation. Accounted for.">
  </picture>
</h1>

<p align="center">
  Bayline turns WhatsApp and SMS service conversations into dealership tickets, consented bookings, and evidence-backed follow-ups.
</p>

<p align="center">
  <a href="https://bayline-alpha.vercel.app/">Live site ↗</a> ·
  <a href="https://bayline-alpha.vercel.app/app">Advisor cockpit ↗</a> ·
  <a href="#see-it-in-action">Watch the workflow</a> ·
  <a href="#run-locally">Run locally</a> ·
  <a href="#evaluation">Evaluation</a>
</p>

## See it in action

### From an empty inbox to a recorded handoff

<a href="docs/assets/readme/cockpit.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/readme/cockpit.webp">
    <img src="docs/assets/readme/cockpit-preview.webp" width="1120" alt="Bayline imports three sample conversations, confirms a Thursday service slot, records a trade-in handoff, leaves an unavailable appointment open, and highlights a brake-safety report for manager review.">
  </picture>
</a>

The first customer changes a Tuesday offer to Thursday afternoon and asks about a trade-in. The advisor jumps to the original wording and records the sales handoff. A Sunday request stays open when the dealership offers no slot. A brake-failure report goes to manager review, with the exact message and saved handoff visible in the case history. [Watch the full cockpit recording](docs/assets/readme/cockpit.mp4) · [Inspect the safety case](docs/assets/readme/safety-review.webp)

Playwright drove the real local React app and FastAPI workspace with SQLite and the supplied mock dealership service. The capture checked three unique receipts against the tool ledger and confirmed that both handoffs survived a reload. All conversations use synthetic demo data. [Capture details and reproduction](docs/README_MEDIA.md)

<details>
<summary><strong>Tour the landing page and its interactive examples</strong></summary>

<a href="docs/assets/readme/landing.mp4">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/readme/landing.webp">
    <img src="docs/assets/readme/landing-preview.webp" width="1120" alt="Bayline’s landing page shows its automotive hero, booking and escalation examples, Hindi and Hinglish language controls, and the advisor cockpit preview.">
  </picture>
</a>

The published landing page shows interactive examples for bookings, urgent concerns, and sales opportunities. English, Hindi, and Hinglish examples demonstrate the same workflow. [Watch the full landing recording](docs/assets/readme/landing.mp4) · [Open the live site](https://bayline-alpha.vercel.app/)

</details>

## What an advisor can do

- **Import a conversation.** Load one [Trackaroo thread JSON](schema/thread.schema.json) containing WhatsApp or SMS messages, forwarded text, or supplied voice-note transcripts. The inbox keeps the chronological original.
- **Check what happened.** Review the matched customer and vehicle, the requested window, the booking outcome, and the service ticket receipt. An unavailable or ambiguous appointment stays open with guidance for follow-up.
- **Review the evidence.** Jump from a booking request, safety concern, or sales lead to the exact words in the original conversation. Browse or filter by bookings, pending replies, attention, and sales opportunities.
- **Record the next action.** Log a manager or sales handoff in case activity. Reschedule and cancellation requests prompt the advisor to check the existing appointment in the dealership system.

## Architecture

```mermaid
flowchart LR
    A["React advisor cockpit"] -->|"Import, poll, review"| B["FastAPI workspace API"]
    B --> C[("SQLite cases and activity")]
    B --> D["Shared agent workflow"]
    G["Grader /process"] --> D
    D -->|"Resolve identity, check slots, save ticket"| T["Trackaroo mock tools"]
    D -.->|"Optional grounded proposal"| M["Groq or Gemini"]
```

Both profiles use the same agent workflow. Deterministic extraction resolves the operative request, customer, vehicle, and time in Asia/Kolkata. Optional contextual model routing proposes unresolved fields, with local schema validation and source grounding before any proposal can affect a decision. Without a provider key, the entire flow runs rules-only. [Workflow](agent/workflow.py) · [Model adapter](agent/llm.py)

Booking policy requires a complete customer-approved window, settled identity, and available inventory. Tool retries reuse the same idempotency key and write body. When a replay verifies a ticket and slot but lacks an escalation acknowledgement, the agent preserves the receipt and flags the case for human reconciliation. [Policy](agent/policy.py) · [Tool client](agent/tools.py) · [Replay evidence](docs/POST_RESERVE40_REMEDIATION.md#contract-compliance-follow-up)

## Run locally

Clone the repo and start the advisor workspace with Docker and Compose 2.24.4 or later.

```bash
git clone https://github.com/nipunkalsotra/Bayline.git
cd Bayline
docker compose -f docker-compose.yml -f docker-compose.web.yml up --build
```

Open the [local advisor cockpit](http://127.0.0.1:5173/app). Wait for **Ready**, click **Import chat**, and select [the booking and trade-in example](web/e2e/threads/booking.json) or [the brake-safety example](web/e2e/threads/urgent.json). A new workspace starts empty and keeps its queue on refresh for up to two hours.

The public demo uses Vercel and Render, with Groq configured server-side. Use synthetic conversations on that deployment. The demo has shared mock inventory and provider quota. [Live health](https://bayline-alpha.vercel.app/healthz) · [Workspace and deployment guide](docs/OPERATING_GUIDE.md)

<details>
<summary><strong>Run the assignment's grading endpoint</strong></summary>

Start the grading profile from the repository root. Its mock service injects 15% HTTP 503s and 1–3 second delays by default.

```bash
docker compose up --build -d
curl -fsS -X POST http://localhost:8000/process \
  -H 'content-type: application/json' \
  --data-binary @dev/labelled/threads/D004.json | python3 -m json.tool
```

Both profiles work with an empty provider key. Use an optional server-side key and the matching provider/model configuration to enable contextual routing. [Example environment](.env.example) · [No-Docker setup, API reference, and scoring commands](docs/OPERATING_GUIDE.md)

</details>

## Evaluation

Bayline was built for the **Trackaroo AI Engineering Internship Round 2** service desk assignment. These measurements use the supplied labelled development set or separately authored synthetic cohorts. [Assignment brief](BRIEF.md) · [Current results](results.json)

| Run | Intent macro F1 | Official field accuracy | Required escalations | Booking outcome |
| --- | ---: | ---: | ---: | --- |
| **Official Dev-60, current submission** | **1.0000** | **89.35%** | **100% recall** | 59/60 correct booking outcomes |
| Reserve-40, blind frozen candidate | 0.7547 | 88.77% | 3/5 | 11/13 authorized reservations, 27/27 correctly withheld |
| Reserve-40, exposed remediation replay | 0.7547 | 89.91%¹ | 5/5 | 11/13 authorized reservations, 27/27 correctly withheld |
| Sealed Holdout-40, `semantic_e` (Groq) | 1.0000 | 97.27% | 5/5 | 7/9 authorized reservations, 31/31 correctly withheld |

The Dev-60 run used rules-only mode, seed 42, 15% injected tool failures and 1–3 second delays. All 60 tickets were schema-valid and matched the stored receipts and escalation flags, with zero model calls. The official scorer discounts fields when the agent requests human review and the gold label disallows abstention. Nine replay receipts lacked an escalation acknowledgement and took that review path.

The original blind Reserve-40 result blocked the candidate on two mandatory escalation misses. The exposed replay covers the targeted fixes. Fresh independent validation of the corrected candidate remains pending. ¹ The exposed field score is from the initial remediation measurement. The contract-compliant follow-up reconfirmed 5/5 required escalations, 40/40 matching receipts and escalation flags, and the booking counts. [Reserve-40 remediation report](docs/POST_RESERVE40_REMEDIATION.md) · [Earlier generalization results](eval/PHASE5_FINAL_GENERALIZATION.md)

The deployed configuration uses `semantic_e` routing: one Groq reading per thread, cited to the customer's own words, on top of the same rules and booking policy. On the same sealed holdout, rules-only scored intent F1 0.71 and 92.5% fields. A later booking change promotes a model-read slot only when the rules independently find the same date, window and instruction in the customer's final message. It raised E-mode booking accuracy from 0.85 to 0.94 on the exposed design cohorts and from 0.864 to 0.955 on untouched threads, with no unauthorized or wrong-slot reservations. These are synthetic cohorts with no faults. [Booking accuracy evidence](docs/BOOKING_ACCURACY.md)

## Project notes

| Area | Reference |
| --- | --- |
| Workspace API, developer setup, grading and browser checks | [Operating guide](docs/OPERATING_GUIDE.md) |
| Landing page, assets, and motion | [Landing implementation](docs/PHASE4A_LANDING.md) |
| Inbox, evidence, and advisor actions | [Cockpit implementation](docs/PHASE4B_COCKPIT.md) |
| Booking decisions and their measurements | [Booking accuracy](docs/BOOKING_ACCURACY.md) |
| Capture script, fixtures, and verification scope | [README media](docs/README_MEDIA.md) |
| Decisions, starter files, and attribution | [Design decisions](DECISIONS.md) · [Starter kit](STARTER_README.md) · [Attribution](docs/THIRD_PARTY_ATTRIBUTION.md) |

[MIT License](LICENSE)
