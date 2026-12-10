# README media

The cockpit recording uses Bayline source `0f5bd364ff9c013c438cb0756f8a787a7a51240a` with a fresh SQLite workspace and the supplied mock service. Playwright recorded 1440 × 900 Chromium sessions. FFmpeg encodes the silent H.264 recordings and the smaller animated WebP previews. Each preview opens with a still, which also serves as the reduced-motion fallback. The gold pointer ring indicates Playwright interactions.

| Asset | What it shows | Source |
| --- | --- | --- |
| [Bayline banner](assets/readme/banner.gif) | The existing monogram and wordmark, the product's tagline, and a brief gold and cyan light pass | [Bayline brand assets](../web/public/brand/) |
| [Advisor cockpit](assets/readme/cockpit.mp4) | An empty workspace, three imports, exact evidence, confirmed and open outcomes, sales and manager activity, and a reload | Local rules-only FastAPI and React workspace |
| [Landing tour](assets/readme/landing.mp4) | The hero, interactive scenarios, service floor, Hindi and Hinglish controls, review illustration, and cockpit preview | [Published Bayline landing page](https://bayline-alpha.vercel.app/) |

## What the recording verified

| Boundary | Result |
| --- | --- |
| Browser → API | All three file submissions returned HTTP 202. The run and ticket endpoints returned completed cases for the input thread IDs. |
| API → dealership tools | Three unique receipt IDs matched stored tickets. The Thursday case reserved one slot. The unavailable Sunday and brake-safety cases wrote tickets with empty slot IDs. Only the safety case stored an escalation. |
| Response → browser | The Thursday request, trade-in, and brake-risk quotes highlighted the exact original text. Sales and manager handoffs appeared in case activity and were still present after reload. |
| Capture scope | Both recordings completed with zero reported browser errors. The hosted tour performed read-only requests. The local walkthrough used three synthetic cases, zero provider calls, 500 ms mock latency, and zero injected faults. |

The fixture names, phone numbers, registrations, and transcripts are supplied demonstration data, and the interface displays them as it receives them. The booking and urgent cases come from [the repository's Playwright fixtures](../web/e2e/threads/). The Sunday case uses the booking fixture customer with a separate thread ID and an unavailable appointment window. The ledger reads are performed by the capture driver on loopback. The runtime uses only the starter's permitted service endpoints.

## Checks run for this README

- The backend suite passed 703 tests with one expected failure. All 19 starter mock-tool tests passed. Ruff lint passed. Ruff's format check flagged three pre-existing files in the escalation remediation code and tests.
- Frontend lint, TypeScript checking, and the production build passed. Both Compose profiles passed configuration validation.
- Chromium passed 24 of the 26 Playwright cases. The fault-proxy case was skipped because this run used the mock service directly. The existing mocked readiness test timed out waiting for **Check connection** in the full run and in an isolated rerun. The dedicated cockpit capture passed its browser, endpoint, and ledger checks. [Browser recovery test](../web/e2e/phase4b.spec.ts#L383)

## References

The media and evidence layout draws on [MeshDrop](https://github.com/Shreshtha280407/MeshDrop) and [PARAKH](https://github.com/Shreshtha280407/PARAKH). Bayline's media comes from Bayline's own branding and browser sessions.

## Regenerate the recordings

Install the locked backend and frontend dependencies. FFmpeg needs the H.264 and animated WebP encoders.

```bash
uv sync --locked
npm --prefix web ci
npm --prefix web exec -- playwright install chromium
```

For the local cockpit, start these three commands in separate terminals from the repository root. Use a fresh mock process and an isolated workspace database.

```bash
FAILURE_RATE=0 MIN_DELAY_MS=500 MAX_DELAY_MS=500 \
  uv run --locked uvicorn --app-dir mock-tools app:app --host 127.0.0.1 --port 8081
```

```bash
BAYLINE_CAPTURE_DIR="$(mktemp -d)"
APP_PROFILE=web LLM_API_KEY='' MOCK_TOOLS_URL=http://127.0.0.1:8081 \
  WORKSPACE_DB="$BAYLINE_CAPTURE_DIR/workspace.sqlite3" \
  uv run --locked uvicorn agent.main:app --host 127.0.0.1 --port 8000
```

```bash
npm --prefix web run dev -- --host 127.0.0.1
```

Run the capture driver once the cockpit shows **Ready**. The driver checks for an empty mock ledger before importing sample conversations. For another cockpit take, restart the disposable mock to reload inventory.

```bash
node web/scripts/capture-readme.js banner cockpit
BAYLINE_LANDING_URL=https://bayline-alpha.vercel.app node web/scripts/capture-readme.js landing
```

Outputs go to [the README assets directory](assets/readme/). `PLAYWRIGHT_CHROMIUM_PATH` selects an installed browser. `BAYLINE_WEB_URL` and `BAYLINE_MOCK_URL` take loopback origins if you use different local ports. The landing capture uses the local frontend when `BAYLINE_LANDING_URL` is empty or unset. [Capture driver](../web/scripts/capture-readme.js)
