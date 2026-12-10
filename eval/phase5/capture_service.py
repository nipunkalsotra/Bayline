import hashlib
import json
import os
import sys
from contextvars import ContextVar
from dataclasses import asdict
from pathlib import Path

import uvicorn

mode, fd, destination, import_path = sys.argv[1:]
sys.path.insert(0, import_path)
destination = Path(destination)
if mode == "tools":
    import app as tools

    async def snapshot():
        (destination / "slots-final.json").write_text(json.dumps(tools.SLOTS, indent=2) + "\n")
        (destination / "idempotency-final.json").write_text(json.dumps(tools.IDEM, indent=2) + "\n")

    app = tools.app
    app.router.add_event_handler("shutdown", snapshot)
else:
    import agent.main as entry
    from agent import llm

    baseline = entry.process_thread
    config = entry.settings.model_dump(exclude={"llm_api_key"})
    config["llm_enabled"] = entry.settings.llm_enabled
    config["system_prompt_sha256"] = hashlib.sha256(llm.SYSTEM_PROMPT.encode()).hexdigest()
    config["response_schema_sha256"] = hashlib.sha256(
        json.dumps(llm.RESPONSE_SCHEMA, sort_keys=True).encode()
    ).hexdigest()
    (destination / "runtime-config.json").write_text(json.dumps(config, indent=2) + "\n")
    context: ContextVar[dict | None] = ContextVar("eval_request", default=None)
    replay_path = os.getenv("BAYLINE_EVAL_REPLAY")
    if replay_path:
        replay = {row["id"]: row for row in map(json.loads, Path(replay_path).read_text().splitlines())}

        def replay_row():
            state = context.get()
            row = replay[state["thread_id"]]
            raw = row["proposal"]
            proposal = {key: raw[key] for key in llm.RESPONSE_SCHEMA["required"]} if raw else None
            state["raw_proposal"] = proposal
            return row, proposal

        if hasattr(llm.ModelAdapter, "infer"):

            async def replay_infer(self, prompt, usage, deadline):
                row, proposal = replay_row()
                for data in row["attempts"]:
                    attempt = llm.ModelAttempt(**data)
                    usage.attempts.append(attempt)
                    usage.calls += 1
                    usage.prompt_tokens += attempt.prompt_tokens or 0
                    usage.completion_tokens += attempt.completion_tokens or 0
                    usage.reported_calls += int(
                        attempt.prompt_tokens is not None and attempt.completion_tokens is not None
                    )
                    if attempt.outcome != "valid":
                        usage.failures.append(attempt.outcome)
                return llm.Proposal.model_validate(proposal) if proposal is not None else None

            llm.ModelAdapter.infer = replay_infer
        else:

            async def replay_complete(self, prompt):
                row, proposal = replay_row()
                attempt = row["attempts"][-1] if row["attempts"] else {}
                return json.dumps(proposal), (attempt.get("prompt_tokens"), attempt.get("completion_tokens"))

            llm.ModelAdapter._complete = replay_complete
    elif hasattr(llm.ModelAdapter, "infer"):
        infer = llm.ModelAdapter.infer

        async def capture_infer(self, prompt, *args, **kwargs):
            proposal = await infer(self, prompt, *args, **kwargs)
            state = context.get()
            if state is not None:
                state["prompt_sha256"] = hashlib.sha256(f"{llm.SYSTEM_PROMPT}\n{prompt}".encode()).hexdigest()
                state["raw_proposal"] = proposal.model_dump() if proposal is not None else None
            return proposal

        llm.ModelAdapter.infer = capture_infer

    async def measured(thread, *args, **kwargs):
        state = {"thread_id": thread.thread_id}
        token = context.set(state)
        try:
            ticket, trace = await baseline(thread, *args, **kwargs)
        finally:
            context.reset(token)
        telemetry = {
            **state,
            "usage": ticket.usage.model_dump(),
            "usage_available": trace.model_usage_available,
            "provider_failures": trace.model_failures,
            "model_questions": sorted(map(str, trace.model_questions)),
            "model_accepted": [str(q) for q in trace.model_accepted],
            "model_rejected": [str(q) for q in trace.model_rejected],
            "model_attempts": [asdict(attempt) for attempt in getattr(trace, "model_attempts", ())],
            "consent": str(trace.slot.consent) if trace.slot is not None else None,
            "tool_attempts": [asdict(attempt) for attempt in trace.tools.attempts],
            "notes": trace.notes,
        }
        with (destination / "telemetry.jsonl").open("a") as file:
            print(json.dumps(telemetry), file=file)
        return ticket, trace

    entry.process_thread = measured
    app = entry.app

uvicorn.run(app, fd=int(fd), access_log=False)
