# Bayline Phase 4B Advisor Cockpit

This page records the Phase 4B cockpit implementation and its verification. For current run instructions and later agent behavior, see the [operating guide](OPERATING_GUIDE.md) and [Reserve-40 remediation](POST_RESERVE40_REMEDIATION.md). The [README walkthrough](../README.md#see-it-in-action) shows the current local product.

## Summary

Bayline’s `/app` route is a four-region service inbox for dealership advisors. It opens a real, empty workspace, imports Trackaroo conversations and surfaces the original messages, authoritative ticket outcome, next actions, and recorded handoffs in one view.

The implementation branch is `feat/phase4b-cockpit`. The owner fast-forwarded the checkout from `d06cdcb9aace520029513c7dd5a62eae1b1f14d7` to the requested integrated baseline `dc3aa8b60808a2a1c4baa88095d0df20159c4c97` before implementation. That revision contains Phase 3C `04f2cc2` and Phase 4A `d06cdcb`. The approved file `../bayline-cockpit-reference.png` matched the supplied attachment with SHA-256 `8f37572f31e9f40d182ab89b4db4a8a194244b4b368ef09014402d4273335f51`.

## Visual system and layout

The reference's slim rail, compact white inbox, wide message column, and independent Details and Activity panel guide the layout. The exact Phase 4A B-Monogram appears in the rail. Geist Variable and the existing licensed Bayline Devanagari subset support English, Hindi and Hinglish. White, `#F7F7F5`, and `#FAFAF9` are the main surfaces. `#D2AD54` mustard, `#FAF1DB` selection, and `#F5E8C6` highlights identify interactive and customer-facing surfaces. The dark mustard `#785712` keeps text readable. Cyan `#C6EFF3` identifies the exact source span. Green indicates a confirmed reservation, red indicates manager attention, and amber indicates follow-up or an unconfirmed outcome.

The app uses viewport height with independent inbox, conversation, and details scrolling. The compact case summary occupies the reference composer position and surfaces the highest-priority next step and a route into the case details. The rail leaves room for real controls and the text treatment keeps original advisor and customer turns distinguishable.

## Architecture

| Area | Responsibility |
| --- | --- |
| `web/src/Cockpit.tsx` | Session lifetime, readiness, React Query, import and handoff mutations, active run recovery, selected case, responsive shell |
| `Queue.tsx` and `cockpit/NavigationRail.tsx` | Inbox heading, connection status, search, overlapping filters, filter counts, navigation and keyboard selection |
| `cockpit/ImportDialog.tsx` and `cockpit/ProcessingNotice.tsx` | File picking and drop, client-side validation, actionable errors, recorded stages and elapsed time |
| `Conversation.tsx` | Original chronological messages, source-span jump, compact case summary |
| `TicketDetails.tsx` | Customer, vehicle, service request, booking, supporting evidence, attention and review, sales, next actions, activity and telemetry |
| `workspace.ts`, `cockpit/presentation.ts`, and `cockpit/evidence.ts` | API contracts, time formatting, presentation rules, verified source ranges |
| `Cockpit.module.css` and `tokens.css` | Scoped workspace layout, control states, shared font registration |

The rail returns to the landing page through the monogram and filters the inbox by All conversations, Needs attention, Awaiting customer, Booked, and Sales opportunities. Counts describe the workspace before search. Search matches normalized terms across name, phone, vehicle, registration, case, receipt, thread reference, and readable intent. Rows use initials, a source-backed name or an unverified fallback, vehicle, actual case time, booking and review states, and sales when applicable. Actionable attention cases sort first, then case date and ID break ties. The selected case stays selected while it matches the view. A filtered-out case yields to the first matching row on desktop and is restored when its view returns. On mobile a filter returns the advisor to the inbox for explicit selection. Arrow keys, Home and End move between rows and Enter opens a case.

## Import, processing, and recovery

The import dialog supports keyboard file picking, drag-and-drop, a visible name and file size, and cancellation. It accepts one Trackaroo JSON conversation up to 128 KiB. Text turns, forwarded messages and supplied voice-note transcripts use the official thread format. Client checks help identify an unreadable file, wrong extension, empty or oversized input, invalid JSON, or an incompatible structure. The original file bytes go to the workspace API for canonical validation. [Official thread schema](../schema/thread.schema.json)

The UI uses `GET /healthz`, `POST /api/workspaces`, `POST /api/threads`, `GET /api/runs/{run_id}`, `GET /api/tickets`, `GET /api/tickets/{id}`, and `POST /api/tickets/{id}/handoffs`. Readiness distinguishes service startup, workspace opening, disconnected state, and unavailable service. During import, stage and timing come from the run response. Polling backs off on errors and respects Retry-After. The import action is gated during processing, and existing cases remain available. After completion the inbox refreshes and selects the returned case. A duplicate reopens the existing result. A lost POST response can be recovered by resubmitting the same file against the server fingerprint. A failed run or unknown receipt is surfaced for review.

The browser stores the workspace token, expiry, active run ID, and selected case ID in sessionStorage. React Query case, inbox and run keys contain the workspace token. HTTP 401 or browser expiry retires that workspace and opens an empty one. Stale mutation responses check the current session before updating cache or notices. Local file errors, HTTP failures, request timeouts, missing data, throttling and offline state have scoped feedback. The UI uses the existing backend idempotency guards for imports and handoffs.

## Original conversation and evidence

The conversation retains sender, channel, date, time, original text, and forwarded or transcript labels. Stable timestamp ordering preserves input order on ties. The view uses Asia/Kolkata for conversation and activity time. Booking dates use calendar semantics with the supplied morning, afternoon or evening window. Plain-text React rendering preserves original whitespace and escapes markup. Messages remain selectable and wrap long values.

The exact evidence resolver requires one and only one source message ID, integer UTF-16 offsets in range, and equality between the requested slice and the quote. Both offsets can be absent only for a legacy record with one occurrence of the quote in the one matching message. Partial, repeated legacy, invalid, or stale ranges show “Exact source quotation unavailable.” The current Phase 3C response provides the authoritative evidence for `requested_slot`, `escalation`, and `sales_lead`. A source action focuses the message and scrolls the marked span into its own pane. The mark is clearable, keyed to the selected case and checked again when the underlying detail refreshes. The mobile drawer closes during the jump. [Evidence projection](../agent/workspace/evidence.py)

## Booking and next actions

| State | Advisor presentation |
| --- | --- |
| Authoritative reservation | Service booked, confirmed calendar date and window, slot ID and saved receipt |
| Awaiting customer | Appointment not confirmed, requested slot if present, and guidance to confirm a suitable time |
| No booking needed | Saved-ticket state and ordinary follow-up |
| Unconfirmed write or inconsistent booking record | Outcome unconfirmed and review required |
| Reschedule or cancellation intent | The request and guidance to check the original appointment in the dealership system |

A confirmed ticket receipt and a confirmed appointment are displayed separately. The full reservation display requires the booked state, consistent receipt and booking identifiers, and the confirmed slot returned by the service. The case summary and Next actions bring urgent concerns and unconfirmed writes forward. They surface manager review, customer follow-up, sales interest and booking receipt review as independent actions.

A safety, legal or angry escalation brings Attention and review to the top of Details. The section shows the recorded reason, verified source when available, and the manager handoff action. A recorded handoff remains distinct from issue resolution. Sales appears in the detail and conversation only when the ticket, verified lead flag, and exact source agree. The service and sales outcomes can coexist. Manager and sales buttons submit the real destination to the workspace handoff endpoint, lock concurrent actions and update the case, inbox and activity after confirmation. The persisted events are idempotent per ticket and destination.

## Activity and efficiency

Activity uses the actual case creation timestamp and persisted manager or sales events. Receipt and booking information can accompany the case creation entry. There is no independent booking timestamp in this workspace contract.

Processing details starts collapsed. It shows measured processing and queue time, model calls, reported prompt, completion and total tokens, and an expandable list of stage and tool timings. The list retains attempts, outcomes and receipt replay. Zero model calls is an explicit result. Unavailable provider usage is labeled separately, including partial usage if the backend reports any.

## Responsive and accessible behavior

The four-region layout remains visible at 1366×768. At 1100 px and below, the Details and Activity panel moves into a native modal drawer. At 660 px and below, the inbox and conversation support a staged flow with Back to inbox and Case details controls. Narrow drawer links close the drawer and place keyboard focus on the exact highlighted message. Desktop and mobile each expose an appropriate main landmark.

The controls include visible focus, semantic headings, native expandable sections, dialog focus and Escape handling, keyboard-driven Details and Activity tabs, and live status/error feedback. Reduced motion suppresses cockpit transitions and the active spinner animation. The core cockpit remains readable and functional without motion.

## Landing and backend compatibility

The lightweight read-only landing preview mirrors the inbox, message thread, case summary and Details and Activity visual hierarchy. It uses labeled illustrative data and loads neither workspace logic nor workspace APIs. The existing headline, workshop background, thin gold frame, both cyan arcs, CTA routing, and scroll choreography remain in place. `/app` continues to load lazily.

The cockpit uses the existing web profile and authorization contract. Vite preview used the same route layout with local proxying. The checked-in Render health check, Vercel rewrites, grading route isolation, and private tool boundary are unchanged. Phase 3C extraction, consent, booking policy, retry logic, grading contract, mock tools, and official evaluation files are unchanged. The official `/process` response still has its 14 fields. [Deployment rewrites](../web/vercel.ts) · [Official ticket schema](../schema/ticket.schema.json)

## Verification

| Check | Result |
| --- | --- |
| `uv run --locked ruff check .` | Passed |
| `uv run --locked ruff format --check .` | Passed, 61 files already formatted |
| `uv run --locked pytest` | 296 passed on the integrated baseline, whose backend is unchanged |
| `uv run --locked pytest mock-tools/tests` | 19 passed, one upstream Starlette TestClient deprecation warning |
| `npm ci --cache /tmp/bayline-npm-cache --prefer-offline` | 184 packages installed from the lockfile |
| `npm run typecheck`, `npm run lint`, and `npm run build` | Passed |
| `npm run test:e2e` | 22 passed in Chromium on the production preview against the isolated local backend and mock tools |
| `git diff --check` | Passed |

Frontend commands run from `web/`. Backend commands run from the repository root. The browser suite used `PLAYWRIGHT_CHROMIUM_PATH` for the locally installed browser. The loopback test wrapper is `/tmp/bayline-phase4b/run-lab.sh suite`. It sets `BAYLINE_WEB_URL`, `BAYLINE_MOCK_URL` and `BAYLINE_FAULT_PROXY`, and runs the scoped fault proxy. The full output is `/tmp/bayline-phase4b/suite.txt`. The fault-specific test is conditional on that isolated lab in ordinary development runs. Frontend mocks cover selected transport errors, quota responses, unsupported detail evidence, and session rejection. They complement successful imports, handoffs and private mock state checks through the real API. The existing tests for landing behavior, workspace isolation, and genuine import recovery were retained.

| Isolated workflow | Observed result |
| --- | --- |
| A · Standalone authorized booking | Visual/recording receipt `T00001`, Thursday 21 January 2027 morning, slot `S0121M`. The browser displayed the exact Hindi authorization span. |
| B · Urgent review | Suite receipt `T00003`, safety escalation, no slot, one manager event after repeat submission. |
| C · Awaiting customer | Suite receipt `T00002`, Sunday request, no reservation. |
| D · Sales only | Suite receipt `T00004`, new vehicle enquiry, no reservation, persisted sales activity. |
| E · Combined booking and sales | Suite receipt `T00001`, one `S0128A` reservation and exchange lead, membership in both filters, one sales event after repeat submission. |
| F · Duplicate import | Reopened the same workspace run and ticket. Browser and private mock checks confirmed no additional write or reservation. |
| G · Receipt recovery | `S0120E` first returned 503 after commit. The second attempt replayed receipt `T00005` and the mock contained one reservation. For `S0129M`, all four attempts returned 503. The mock contained one reservation while Bayline accurately displayed an unconfirmed outcome. Reimport added no writes. |

Receipt identifiers are local to each isolated mock instance. The suite’s private mock recorded 11 tickets and five slot reservations across the separate browser sessions. Identical IDs imported into independent workspaces were intentionally isolated. Lab receipts and tool outcomes are in `/tmp/bayline-phase4b/isolated-mock-receipts.json` and `/tmp/bayline-phase4b/screens-verification.json`.

The deployment-equivalent hybrid smoke used Groq `openai/gpt-oss-20b`, low reasoning effort, and a 600-token completion cap. The straightforward payment enquiry used 0 calls. A two-turn ambiguous enquiry initially received a provider BadRequestError with unavailable usage and fell back safely. One standalone ambiguous retry grounded a service status outcome without reserving a slot. The browser showed 1 call, 614 prompt tokens, 191 completion tokens, and 805 total. Intent evidence is internal to Phase 3C and its acceptance follows the audited grounding rules. The three cockpit evidence fields continue to use original-text offsets. These smoke checks are separate from the sealed evaluation.

## Reference controls outside the workspace API

- Live customer messaging, live WhatsApp or SMS synchronization, and rich reply tools
- Send & Book and manual booking bypass
- Arbitrary appointment edits, cancellation execution, and task completion checklists
- External manager and sales notifications
- Staff assignment, account settings, and dealership administration
- Audio transcription, PDF parsing, bulk CSV, and external CRM importing

## Known limits and handoff

Verification uses Chromium, emulated viewport sizes, and local production-server lab measurements. Physical-device, cross-browser, and production-host testing remain release checks. Browser storage retains the current workspace for its authorized lifetime. The service exposes original messages and recorded handoffs through that workspace session.

The owner will review and stage the changes, commit to `feat/phase4b-cockpit`, and push explicitly to that feature branch. The sealed independent evaluation, final release checks, Render and Vercel deployment, README finalization, and submission are separate handoff items.

## Accessibility and performance lab

Axe-core 4.14.1 checked WCAG 2.0 and 2.1 A/AA rules on the empty desktop, desktop import dialog, desktop evidence view, and mobile details drawer. All four runs had zero automated violations. Axe flagged one contrast item for manual review in the evidence view. Computed color pairs measured 12.37:1 for the marked text, 7.58:1 for the evidence action, and 5.89:1 for the selected mustard label. Browser tests exercised focus restoration, keyboard row movement and tabs, the single main landmark, Escape, reduced motion, and the mobile source jump. These checks cover specific states and interactions.

The final lab used the Vite production build and Chromium 153.0.8010.12. Browser samples used three new 1366×768 contexts per build, local unthrottled networking and reduced motion. Readiness includes creating an isolated workspace and displaying its empty inbox. The interaction sample used eight search changes and eight case changes in an inbox with two real imported cases, with both details warmed before measuring.

| Chromium browser sample | Integrated Phase 4A baseline | Phase 4B |
| --- | ---: | ---: |
| Median landing LCP | 248 ms | 268 ms |
| Median landing entry to empty cockpit via CTA | 922 ms | 932 ms |
| Median direct `/app` to ready empty inbox | 945 ms | 932 ms |
| Median direct cockpit CLS | 0.00256 | 0.00167 |
| Initial JavaScript raw / gzip | 320.83 / 101.41 kB | 320.82 / 101.53 kB |
| Initial CSS raw / gzip | 42.80 / 9.78 kB | 43.53 / 9.93 kB |
| Deferred cockpit JavaScript raw / gzip | 38.61 / 12.75 kB | 60.88 / 19.70 kB |
| Deferred cockpit CSS raw / gzip | 13.11 / 3.37 kB | 19.81 / 4.81 kB |

Search reached the expected result in 2.3–5.1 ms with a 3.9 ms median. Cached case changes reached the expected conversation in 8.5–16.8 ms with a 16.5 ms median. Eight case changes revalidated eight details in the background. A fresh route entry used one readiness request, one workspace creation, and one inbox load. The landing capture, empty-workspace and selected-workflow captures, and browser probe had no unexpected console or local asset errors. The landing showcase made zero workspace requests and fetched zero cockpit chunks.

Lighthouse 13.7.0 ran locally with simulated mobile throttling. Landing measured 95 performance, 100 accessibility, 100 best practices, 92 SEO, 2.48 s LCP, 171 ms total blocking time and 0.00018 CLS. The empty cockpit measured 97 performance, 100 accessibility, 100 best practices, 2.56 s LCP, 10 ms total blocking time and 0.00012 CLS. A first cockpit audit revealed the missing mobile inbox landmark. The final audit verified the correction.

Lab data lives in `/tmp/bayline-phase4b/browser-performance.json`, `/tmp/bayline-phase4b/lighthouse-landing.json`, `/tmp/bayline-phase4b/lighthouse-cockpit.json`, and `/tmp/bayline-phase4b/axe.json`. The production-compatible local check used the same web profile, API proxy boundary, and official private mock implementation. The deployment images and hosted environments remain release checks.

## Browser screenshots and walkthrough

The 25 real browser screenshots were inspected against the reference. The populated layout uses consistent left-aligned message bubbles, a narrower white rail, subdued separators and a compact case action area. All eight populated viewport captures had zero horizontal page overflow. The desktop layouts include 1920×1080, 1440×900, 1366×768, and 1280×720. The details drawer is available at 1024×768 and 768×1024. Mobile inbox, conversation, and drawer were verified at 390×844, with a 360×800 conversation capture and shared viewport regression.

| Screenshot | Exact local path |
| --- | --- |
| Empty workspace | `/tmp/bayline-phase4b/screens/01-empty-workspace.png` |
| Import dialog | `/tmp/bayline-phase4b/screens/02-import-dialog.png` |
| Processing | `/tmp/bayline-phase4b/screens/03-processing.png` |
| Populated inbox | `/tmp/bayline-phase4b/screens/04-populated-inbox.png` |
| Confirmed booking | `/tmp/bayline-phase4b/screens/05-confirmed-booking.png` |
| Urgent review | `/tmp/bayline-phase4b/screens/06-urgent-review.png` |
| Awaiting customer | `/tmp/bayline-phase4b/screens/07-awaiting-customer.png` |
| Sales opportunity | `/tmp/bayline-phase4b/screens/08-sales-opportunity.png` |
| Manager handoff | `/tmp/bayline-phase4b/screens/09-manager-handoff.png` |
| Sales handoff | `/tmp/bayline-phase4b/screens/10-sales-handoff.png` |
| Exact source highlight | `/tmp/bayline-phase4b/screens/11-exact-evidence.png` |
| Activity | `/tmp/bayline-phase4b/screens/12-activity.png` |
| Expanded telemetry | `/tmp/bayline-phase4b/screens/13-telemetry.png` |
| Mobile inbox | `/tmp/bayline-phase4b/screens/14-mobile-inbox.png` |
| Mobile conversation | `/tmp/bayline-phase4b/screens/15-mobile-conversation.png` |
| Mobile details drawer | `/tmp/bayline-phase4b/screens/16-mobile-details.png` |
| Landing cockpit showcase | `/tmp/bayline-phase4b/screens/17-landing-showcase.png` |
| 1920×1080 | `/tmp/bayline-phase4b/screens/viewport-1920x1080.png` |
| 1440×900 | `/tmp/bayline-phase4b/screens/viewport-1440x900.png` |
| 1366×768 | `/tmp/bayline-phase4b/screens/viewport-1366x768.png` |
| 1280×720 | `/tmp/bayline-phase4b/screens/viewport-1280x720.png` |
| 1024×768 | `/tmp/bayline-phase4b/screens/viewport-1024x768.png` |
| 768×1024 | `/tmp/bayline-phase4b/screens/viewport-768x1024.png` |
| 390×844 | `/tmp/bayline-phase4b/screens/viewport-390x844.png` |
| 360×800 | `/tmp/bayline-phase4b/screens/viewport-360x800.png` |

The original 78.96-second, 1440×900 walkthrough was captured locally at `/tmp/bayline-phase4b/recording/bayline-phase4b.mp4`. It covered landing entry, import, booking, source evidence, handoffs, telemetry, search, and filters using synthetic customer data and isolated local services. The repository now includes a [current cockpit recording](assets/readme/cockpit.mp4).

## Session archive

The native Codex session and redaction method are documented under `ai-logs/codex/01a25c99-a2e1-7140-aa52-354db58bda34/`. The archive contains the filtered native transcript in Markdown and JSONL and the session manifest. Its cutoff and coverage are recorded in the manifest.
