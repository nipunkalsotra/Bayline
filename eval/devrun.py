"""In-process development harness: run threads through the real app and score them offline.

Faults and delays are off by default so the loop is fast and deterministic; the official
Docker + runner + scorer path in eval/run_dev.py stays the measurement of record.

Usage:
  uv run python eval/devrun.py --labels dev/labelled/labels --threads dev/labelled/threads
  uv run python eval/devrun.py --diff        # per-thread field mismatches
"""

import argparse
import asyncio
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(failure_rate: str = "0", seed: str | None = None):
    os.environ.update(FAILURE_RATE=failure_rate, MIN_DELAY_MS="0", MAX_DELAY_MS="0")
    if seed:
        os.environ["SEED"] = seed
    return _load("trackaroo_mock", ROOT / "mock-tools" / "app.py")


SCORE = _load("trackaroo_score", ROOT / "eval" / "score.py")


async def run(threads_dir: Path, mock, config) -> dict[str, dict]:
    import httpx

    from agent import main as agent_main
    from agent.llm import ModelAdapter

    agent_main.settings = config
    app = agent_main.create_app(config)
    # ASGITransport does not run lifespan, so wire the shared client and adapter here.
    app.state.http = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mock.app), base_url="http://mock-tools"
    )
    app.state.adapter = ModelAdapter(config)
    app.state.workspace = None
    records: dict[str, dict] = {}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://agent") as client:
        for path in sorted(threads_dir.glob("*.json")):
            body = json.loads(path.read_text(encoding="utf-8"))
            response = await client.post("/process", json=body)
            records[body["thread_id"]] = {
                "output": response.json() if response.status_code == 200 else None,
                "http_status": response.status_code,
                "latency_ms": 1,
                "error": None if response.status_code == 200 else f"HTTP {response.status_code}",
            }
    await app.state.http.aclose()
    await app.state.adapter.aclose()
    return records


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--threads", default="dev/labelled/threads")
    parser.add_argument("--labels", default="dev/labelled/labels")
    parser.add_argument("--out", default=None, help="also write starter-runner style records here")
    parser.add_argument("--diff", action="store_true", help="print per-thread field mismatches")
    parser.add_argument("--llm", action="store_true", help="allow live provider calls")
    parser.add_argument("--routing", default=None, choices=["uncertainty", "always"])
    parser.add_argument("--failure-rate", default="0")
    parser.add_argument("--seed", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    from agent.settings import Settings

    overrides = {"MOCK_TOOLS_URL": "http://mock-tools"}
    if not args.llm:
        overrides["LLM_API_KEY"] = ""
    if args.routing:
        overrides["LLM_ROUTING"] = args.routing
    config = Settings(**overrides)
    mock = build(args.failure_rate, args.seed)
    records = asyncio.run(run(ROOT / args.threads, mock, config))

    staging = Path(args.out) if args.out else ROOT / ".runtime" / "devrun"
    staging.mkdir(parents=True, exist_ok=True)
    for name in staging.glob("*.json"):
        name.unlink()
    for thread_id, record in records.items():
        (staging / f"{thread_id}.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    result = SCORE.score(staging, ROOT / args.labels)
    result["server_tickets"] = len(mock.TICKETS)
    result["server_reservations"] = sum(bool(t["slot_id"]) for t in mock.TICKETS)
    result["abstentions"] = sum(bool((r["output"] or {}).get("needs_human")) for r in records.values())
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(SCORE.report(result))
        print(
            f"\nserver tickets={result['server_tickets']} "
            f"reservations={result['server_reservations']} abstentions={result['abstentions']}"
        )

    if args.diff:
        labels = {
            json.loads(p.read_text(encoding="utf-8"))["thread_id"]: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((ROOT / args.labels).glob("*.json"))
        }
        print("\n--- mismatches ---")
        for thread_id, label in labels.items():
            record = records.get(thread_id)
            out = (record or {}).get("output")
            if out is None:
                print(f"{thread_id}: NO OUTPUT {record}")
                continue
            expected = label["expected"]
            bad = [k for k, v in SCORE.field_matches(out, expected).items() if not v]
            if out["intent"] != expected["intent"]:
                bad.insert(0, f"intent({out['intent']}!={expected['intent']})")
            if out["needs_human"]:
                bad.append(f"ABSTAIN(acceptable={label.get('acceptable_abstain')})")
            if bad:
                print(f"{thread_id}: {', '.join(bad)}  | tags={','.join(label.get('tags', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
