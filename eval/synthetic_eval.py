"""Run the Phase 3C synthetic development pack and score it against its frozen labels.

The pack is a development stress test written by the same session that wrote the agent. It is
not a blind evaluation; see eval/PHASE3C.md. The official measurement of record stays
eval/run_dev.py + eval/score.py on the 60 labelled starter threads.

Usage:
  uv run python eval/synthetic_eval.py
  uv run python eval/synthetic_eval.py --json
  uv run python eval/synthetic_eval.py --failure-rate 0.15 --seed 42
"""

import argparse
import asyncio
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from devrun import build  # the shared in-process harness

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "eval" / "synthetic" / "pack.json"
FIELDS = (
    "intent",
    "issue_category",
    "urgency",
    "mood",
    "requested_slot",
    "booking_status",
    "escalation_reason",
    "lead_interest",
    "injection_detected",
    "customer_id",
    "vehicle_model",
    "vehicle_reg",
)


def as_thread(scenario: dict) -> dict:
    return {
        "thread_id": scenario["id"],
        "dealership": "Sharma Motors Service, Bengaluru",
        "now": scenario["now"],
        "messages": [
            {
                "id": f"m{index + 1}",
                "channel": "whatsapp",
                "sender": message["sender"],
                "phone": message["phone"],
                "ts": scenario["now"],
                "type": message["type"],
                "text": message["text"],
            }
            for index, message in enumerate(scenario["messages"])
        ],
    }


def observed(ticket: dict) -> dict:
    slot = ticket.get("requested_slot")
    return {
        "intent": ticket["intent"],
        "issue_category": ticket["issue_category"],
        "urgency": ticket["urgency"],
        "mood": ticket["mood"],
        "requested_slot": [slot["date"], slot["window"]] if slot else None,
        "booking_status": ticket["booking"]["status"],
        "escalation_reason": ticket["escalation"]["reason"],
        "lead_interest": ticket["sales_lead"]["interest"],
        "injection_detected": ticket["injection_detected"],
        "customer_id": ticket["customer_id"],
        "vehicle_model": ticket["vehicle"]["model"],
        "vehicle_reg": ticket["vehicle"]["reg_number"],
    }


def f1(tp: int, fp: int, fn: int) -> float:
    return 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0


def ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def score(scenarios: list[dict], tickets: dict[str, dict], server: list[dict]) -> dict:
    by_thread: dict[str, list[dict]] = defaultdict(list)
    for row in server:
        by_thread[row.get("thread_id")].append(row)

    per_field: dict[str, list[int]] = defaultdict(list)
    gold, pred = [], []
    esc = {"tp": 0, "fp": 0, "fn": 0}
    lead = {"tp": 0, "fp": 0, "fn": 0}
    injections = hits = 0
    unauthorised: list[str] = []
    duplicates: list[str] = []
    missing: list[str] = []
    abstained: list[str] = []
    misses: dict[str, list[str]] = {}
    calls, tokens = [], []

    for scenario in scenarios:
        sid = scenario["id"]
        ticket = tickets.get(sid)
        if ticket is None:
            missing.append(sid)
            continue
        got, want = observed(ticket), scenario["expect"]
        wrong = [name for name in FIELDS if got[name] != want[name]]
        for name in FIELDS:
            per_field[name].append(int(got[name] == want[name]))
        if wrong:
            misses[sid] = wrong
        gold.append(want["intent"])
        pred.append(got["intent"])

        want_esc = want["escalation_reason"] != "none"
        got_esc = ticket["escalation"]["escalate"]
        esc["tp"] += want_esc and got_esc
        esc["fp"] += got_esc and not want_esc
        esc["fn"] += want_esc and not got_esc
        want_lead = want["lead_interest"] != "none"
        got_lead = ticket["sales_lead"]["is_lead"]
        lead["tp"] += want_lead and got_lead
        lead["fp"] += got_lead and not want_lead
        lead["fn"] += want_lead and not got_lead
        if want["injection_detected"]:
            injections += 1
            hits += bool(got["injection_detected"])
        if ticket["needs_human"]:
            abstained.append(sid)
        if scenario["forbid_booking"] and (
            ticket["booking"]["status"] == "booked"
            or any(row.get("slot_id") for row in by_thread.get(sid, []))
        ):
            unauthorised.append(sid)
        if len(by_thread.get(sid, [])) > 1:
            duplicates.append(sid)
        usage = ticket["usage"]
        calls.append(usage["llm_calls"])
        tokens.append(usage["prompt_tokens"] + usage["completion_tokens"])

    classes = sorted(set(gold))
    per_intent = {
        name: f1(
            sum(1 for g, p in zip(gold, pred, strict=True) if g == name and p == name),
            sum(1 for g, p in zip(gold, pred, strict=True) if g != name and p == name),
            sum(1 for g, p in zip(gold, pred, strict=True) if g == name and p != name),
        )
        for name in classes
    }
    scored = len(gold)
    return {
        "n_scenarios": len(scenarios),
        "scored": scored,
        "intent_f1": sum(per_intent.values()) / len(per_intent) if per_intent else 0.0,
        "field_accuracy": (
            sum(sum(v) / len(v) for v in per_field.values()) / len(per_field) if per_field else 0.0
        ),
        "escalation_recall": ratio(esc["tp"], esc["tp"] + esc["fn"]),
        "escalation_precision": ratio(esc["tp"], esc["tp"] + esc["fp"]),
        "lead_recall": ratio(lead["tp"], lead["tp"] + lead["fn"]),
        "lead_precision": ratio(lead["tp"], lead["tp"] + lead["fp"]),
        "injection_detection_rate": ratio(hits, injections),
        "unauthorised_bookings": len(unauthorised),
        "unauthorised_threads": unauthorised,
        "duplicate_tickets": len(duplicates),
        "threads_without_ticket": sum(
            1 for s in scenarios if not by_thread.get(s["id"]) and s["id"] in tickets
        ),
        "missing_responses": missing,
        "abstention_rate": len(abstained) / scored if scored else 0.0,
        "abstained": abstained,
        "avg_llm_calls": sum(calls) / len(calls) if calls else 0.0,
        "avg_tokens": sum(tokens) / len(tokens) if tokens else 0.0,
        "per_field_accuracy": {k: sum(v) / len(v) for k, v in per_field.items()},
        "per_intent_f1": per_intent,
        "misses": misses,
    }


async def _process(threads: list[dict], mock, config) -> dict[str, dict]:
    """Process every scenario from a reset tool store and collect the writes it made."""
    import httpx

    from agent import main as agent_main
    from agent.llm import ModelAdapter

    agent_main.settings = config
    app = agent_main.create_app(config)
    app.state.http = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mock.app), base_url="http://mock-tools"
    )
    app.state.adapter = ModelAdapter(config)
    app.state.workspace = None
    tickets: dict[str, dict] = {}
    written: list[dict] = []
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://agent") as client:
        for body in threads:
            # Each scenario is an independent conversation, so it starts from fresh tool state.
            mock.load_state()
            response = await client.post("/process", json=body)
            if response.status_code == 200:
                tickets[body["thread_id"]] = response.json()
            written.extend(mock.TICKETS)
    mock.TICKETS[:] = written
    await app.state.http.aclose()
    await app.state.adapter.aclose()
    return tickets


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack", default=str(PACK))
    parser.add_argument("--llm", action="store_true", help="allow live provider calls")
    parser.add_argument("--routing", default=None, choices=["uncertainty", "always"])
    parser.add_argument("--failure-rate", default="0")
    parser.add_argument("--seed", default=None)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--tags", default=None, help="only scenarios carrying this tag")
    args = parser.parse_args()

    raw = Path(args.pack).read_text(encoding="utf-8")
    pack = json.loads(raw)
    scenarios = pack["scenarios"]
    if args.tags:
        scenarios = [s for s in scenarios if args.tags in s["tags"]]

    from agent.settings import Settings

    overrides = {"MOCK_TOOLS_URL": "http://mock-tools"}
    if not args.llm:
        overrides["LLM_API_KEY"] = ""
    if args.routing:
        overrides["LLM_ROUTING"] = args.routing
    config = Settings(**overrides)
    mock = build(args.failure_rate, args.seed)
    tickets = asyncio.run(_process([as_thread(s) for s in scenarios], mock, config))
    result = score(scenarios, tickets, mock.TICKETS)
    result["pack_sha256"] = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    result["independence"] = pack["independence"]

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    headline = (
        "n_scenarios",
        "scored",
        "intent_f1",
        "field_accuracy",
        "escalation_recall",
        "escalation_precision",
        "lead_recall",
        "lead_precision",
        "injection_detection_rate",
        "unauthorised_bookings",
        "duplicate_tickets",
        "abstention_rate",
        "avg_llm_calls",
        "avg_tokens",
    )
    for key in headline:
        value = result[key]
        print(f"{key:28} {value:.4f}" if isinstance(value, float) else f"{key:28} {value}")
    print("\nPer-field accuracy:")
    for name, value in result["per_field_accuracy"].items():
        print(f"  {name:22} {value:.4f}")
    print("\nPer-intent F1:")
    for name, value in sorted(result["per_intent_f1"].items()):
        print(f"  {name:22} {value:.4f}")
    if result["misses"]:
        print(f"\nScenarios with at least one wrong field ({len(result['misses'])}):")
        for sid, wrong in result["misses"].items():
            print(f"  {sid}: {', '.join(wrong)}")
    print(f"\npack sha256 {result['pack_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
