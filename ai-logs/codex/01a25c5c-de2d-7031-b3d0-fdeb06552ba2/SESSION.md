# Codex audit session

| Item | Value |
| --- | --- |
| Native session ID | `01a25c5c-de2d-7031-b3d0-fdeb06552ba2` |
| Client and provider | `codex-tui` 0.175.0, openai |
| Model recorded in native context | `gpt-6.2-sol` |
| Repository and branch | Bayline, `feat/phase3c-intelligence` |
| Baseline | `c6d76cb3633fffc819301be8b3fecc357b2ad665` |
| Export started at (UTC) | 2026-12-09T20:38:47.788070+00:00 |
| Latest included native event | 2026-12-09T20:38:47.682Z |

The export parses the native Codex JSONL identified by the active session ID. It starts at the
user's matching Phase 3C audit message. It preserves public assistant messages, the audit user
message, and selected tool events. It omits hidden reasoning, system and developer instructions,
private metadata, unrelated conversation, and most raw tool output. Command excerpts are selected
from genuine recorded calls, so some dynamic commands and outputs are abbreviated. Messages after
the export cutoff and the final chat response are outside this archive.

Included event counts are {'user': 1, 'assistant': 7, 'tool_call': 125, 'tool_output': 124}. The tool names encountered include exec, wait.
Privacy filtering replaced local paths, personal contact data, connection strings, and detected
credential patterns. Matches by rule were {'project-path': 8, 'private-path': 5}.
No configured credential literal was found in the export files.

The audit reproduced unsupported writes, corrected request-local consent and calendar parsing,
and checked structured output, evidence offsets, tool failures and deployment packaging.
The baseline passed 249 locked Python tests. The final backend passed 296 and the mock tools
passed 19. The audit's 104 exposed cases and 29 variants produced no wrong stored reservation.
Seeds 42 and 7 each produced 60 valid tickets and 20 reservations with zero duplicate writes, forbidden writes or receipt mismatches. The official intent macro F1 was 1.0 and field accuracy was 0.9984848 in both rules-only runs. Full verification commands are in the independent audit report.

Initial dependency and tool calls hit sandbox/network restrictions. A Docker bind-mount attempt
failed because the local Docker VM excludes temporary directories. The audit used built images and
isolated Compose stacks. The first live Groq smoke produced no accepted fields. A synthetic
diagnostic reproduced terminal punctuation rejection, and the final smoke grounded the positive
status query with one call and 829 reported tokens.

There is no sealed independent result or general live accuracy estimate. Gitleaks v8.30.1 and a local configured-credential literal check scanned the intended commit files and this archive. The only eight matches were pre-existing scorer metric names in the Claude archive. No credential was detected.
