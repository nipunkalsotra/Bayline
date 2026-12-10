import json
import sys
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

    baseline = entry.process_thread
    config = entry.settings.model_dump(exclude={"llm_api_key"})
    config["llm_enabled"] = entry.settings.llm_enabled
    (destination / "runtime-config.json").write_text(json.dumps(config, indent=2) + "\n")

    async def measured(thread, *args, **kwargs):
        ticket, trace = await baseline(thread, *args, **kwargs)
        telemetry = {
            "thread_id": thread.thread_id,
            "usage": ticket.usage.model_dump(),
            "usage_available": trace.model_usage_available,
            "provider_failures": trace.model_failures,
            "model_questions": [str(q) for q in trace.model_questions],
            "model_accepted": [str(q) for q in trace.model_accepted],
            "model_rejected": [str(q) for q in trace.model_rejected],
            "tool_attempts": [asdict(attempt) for attempt in trace.tools.attempts],
            "notes": trace.notes,
        }
        with (destination / "telemetry.jsonl").open("a") as file:
            print(json.dumps(telemetry), file=file)
        return ticket, trace

    entry.process_thread = measured
    app = entry.app

uvicorn.run(app, fd=int(fd), access_log=False)
