"""Export selected visible Bayline session records and scan the publication copies."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
CODEX = {
    "01a25d31-a5da-7123-8844-cf089e261809": "Phase 5 earlier segment",
    "01a25dbe-da2d-7fa0-a232-4de0935770f7": "Phase 5 Candidate C, interrupted",
    "01a25eb9-f034-7000-b95f-b23212305133": "Stage B continuation",
    "01a25ef4-192b-7e61-8db9-27c5e01a0cbf": "Candidate D independent product acceptance",
}
CLAUDE = {
    "c9f0eb99-5d28-4576-b87b-e03a97344f4c": "Stage A independent review",
    "9d87a602-963d-4892-9bd5-7091239ba9ca": "Stage B implementation, interrupted at usage limit",
    "172f1686-a82d-49f7-9df8-e6764ce778bc": "Candidate F final generalization and product hardening",
}
TOKEN = re.compile(
    r"(?:\b(?:gsk_|sk-|sk-proj-|AIza|gh[pousr]_|github_pat_|xox[bpars]-)[A-Za-z\d_-]{12,}"
    r"|\bAKIA[A-Z0-9]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bBearer\s+[A-Za-z0-9._-]{20,})"
)
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PRIVATE_LINE = re.compile(
    r"\bth[0-9a-f]{12}\b|\b(?:AP|DL|KA|MH|TN|UP|GJ|HR)\d{1,2}[A-Z]{1,3}\d{4}\b"
    r"|\b(?:raw_proposal|forbidden_actions|supporting_quotes|expected_is_lead|expected_reservation_slot_id)\b"
    r"|[“‘][^”’]+[”’]|\"[^\"\n]+\"|`(?:m\d+|C\d{4}|T\d{5}|S\d{4}[AME])`",
    re.IGNORECASE,
)


def secrets():
    values = set()
    for path in ROOT.glob(".env*"):
        if path.name == ".env.example" or not path.is_file():
            continue
        for line in path.read_text().splitlines():
            name, _, value = line.partition("=")
            value = value.strip().strip("\"'")
            if re.search(r"KEY|TOKEN|SECRET|PASSWORD", name, re.IGNORECASE) and len(value) >= 8:
                values.add(value)
    return values


def sanitize(body, configured, *, assistant):
    if body.lstrip().startswith(("<environment_context>", "<system-reminder>", "[Request interrupted")):
        return ""
    for secret in configured:
        body = body.replace(secret, "[credential redacted]")
    body = TOKEN.sub("[credential redacted]", body)
    body = EMAIL.sub("[email redacted]", body)
    body = re.sub(r"(?<!\w)\+\d{10,15}\b", "[contact redacted]", body)
    body = body.replace(str(HOME), "~")
    body = re.sub(r"\bNipun\s+Kalsotra\b", "[owner name redacted]", body)
    if assistant:
        body = "\n".join(
            "[line omitted for privacy]" if PRIVATE_LINE.search(line) else line for line in body.splitlines()
        )
    return body.strip()


def export(session, status, configured, *, active):
    kind = "codex" if session in CODEX else "claude-code"
    if kind == "codex":
        directory = HOME / ".codex/sessions/2026/12/10"
        (source,) = directory.glob(f"*{session}.jsonl")
    else:
        directory = HOME / ".claude/projects/-home-nipun-Documents-Projects-Bayline"
        source = directory / f"{session}.jsonl"
    data = source.read_bytes()
    if not data.endswith(b"\n"):
        data = data[: data.rfind(b"\n") + 1]
    events = []
    last_timestamp = None
    verified_workspace = False
    turn_open = False
    for line in data.splitlines():
        row = json.loads(line)
        timestamp = row.get("timestamp")
        if timestamp:
            last_timestamp = max(timestamp, last_timestamp or timestamp)
        if kind == "codex":
            item = row.get("payload", {})
            if row.get("type") == "session_meta":
                verified_workspace = item["id"] == session and Path(item["cwd"]) == ROOT
            if row.get("type") == "event_msg":
                if item.get("type") == "task_started":
                    turn_open = True
                elif item.get("type") in {"task_complete", "turn_aborted"}:
                    turn_open = False
            if row.get("type") != "response_item":
                continue
            role, event = item.get("role"), item.get("type")
            blocks = item.get("content", [])
            if event in {"custom_tool_call", "function_call"}:
                events.append(
                    {
                        "timestamp": timestamp,
                        "type": "tool_use",
                        "name": item.get("name"),
                        "call_id": item.get("call_id"),
                    }
                )
                continue
            if event in {"custom_tool_call_output", "function_call_output"}:
                events.append({"timestamp": timestamp, "type": "tool_result", "call_id": item.get("call_id")})
                continue
            if event != "message" or role not in {"user", "assistant"}:
                continue
        else:
            role = row.get("type")
            if role not in {"user", "assistant"} or row.get("isMeta") or row.get("isSidechain"):
                continue
            if row.get("sessionId") == session and row.get("cwd") == str(ROOT):
                verified_workspace = True
            blocks = row.get("message", {}).get("content", [])
        if isinstance(blocks, str):
            blocks = [{"type": "text", "text": blocks}]
        for block in blocks:
            event = block.get("type")
            if event in {"text", "input_text", "output_text"}:
                body = sanitize(block.get("text", ""), configured, assistant=role == "assistant")
                if body:
                    events.append({"timestamp": timestamp, "type": "message", "role": role, "text": body})
            elif event == "tool_use":
                events.append(
                    {
                        "timestamp": timestamp,
                        "type": event,
                        "name": block.get("name"),
                        "call_id": block.get("id"),
                    }
                )
            elif event == "tool_result":
                events.append({"timestamp": timestamp, "type": event, "call_id": block.get("tool_use_id")})
    if not verified_workspace or not events or last_timestamp is None:
        raise ValueError(f"Could not verify native Bayline session {session}")
    if session == "01a25eb9-f034-7000-b95f-b23212305133" and not active and turn_open:
        raise ValueError("The continuation still has an open turn in the native log")

    shown = [row["timestamp"] for row in events if row["timestamp"] and row.get("role") == "assistant"]
    visible_cutoff = max(shown, default=None)
    counts = Counter(row.get("role", row["type"]) for row in events)
    stopped = (
        "Cutoff snapshot taken during the active session."
        if active
        else "Native session ended or was interrupted."
    )
    summary = (
        f"# {status}\n\n"
        f"- Native session `{session}`\n"
        f"- Native file `{source.name}` with Bayline CWD verified\n"
        f"- SHA-256 of exported native prefix `{hashlib.sha256(data).hexdigest()}` ({len(data)} bytes)\n"
        f"- Last complete native timestamp `{last_timestamp}`\n"
        f"- Last retained assistant timestamp `{visible_cutoff}`\n"
        f"- Retained records `{dict(counts)}`\n\n"
        f"{stopped} Message text comes from the native log. "
        "Tool rows retain names or call IDs and omit payloads. "
        "The export filters hidden reasoning, tool content, provider instructions, private case material, "
        "environment envelopes, contact numbers and credentials.\n"
    )
    transcript = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in events)
    for content in (summary, transcript):
        if TOKEN.search(content) or any(value in content for value in configured):
            raise ValueError(f"Secret scan failed for {session}")
    target = ROOT / "ai-logs" / kind / session
    target.mkdir(parents=True, exist_ok=True)
    (target / "SESSION.md").write_text(summary)
    (target / "transcript.redacted.jsonl").write_text(transcript)
    print(session, last_timestamp, visible_cutoff, dict(counts))


def main():
    sessions = CODEX | CLAUDE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", choices=sessions)
    parser.add_argument(
        "--session-ended", action="store_true", help="use after the Stage B continuation ends"
    )
    args = parser.parse_args()
    configured = secrets()
    for session in [args.session] if args.session else sessions:
        # A session that is still running is exported up to its last complete turn.
        active = session == "172f1686-a82d-49f7-9df8-e6764ce778bc" and not args.session_ended
        export(session, sessions[session], configured, active=active)


if __name__ == "__main__":
    main()
