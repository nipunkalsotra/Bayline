"""Run the exposed audit development cases against a snapshot with isolated official mock state."""

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
from independent_cases import BOOKING, SEMANTICS, variants
from jsonschema import Draft202012Validator


def thread(name: str, messages: list, modifications: dict) -> dict:
    turns = []
    for order, turn in enumerate(messages):
        role, text = turn if isinstance(turn, tuple) else ("customer", turn)
        turns.append(
            {
                "id": f"audit-message-{order}",
                "channel": modifications.get("channel", "whatsapp"),
                "sender": "dealer" if role == "dealer" else "customer",
                "phone": modifications.get("phone", "+910000000000"),
                "ts": f"2027-01-13T09:{order:02}:00+05:30",
                "type": "forwarded" if role == "forwarded" else modifications.get("type", "text"),
                "text": text,
            }
        )
    if modifications.get("reverse"):
        turns.reverse()
    return {
        "thread_id": name,
        "dealership": "Audit service desk",
        "now": "2027-01-13T10:00:00+05:30",
        "messages": turns,
    }


def get(obj: dict, path: str) -> Any:
    for part in path.split("."):
        obj = obj.get(part) if isinstance(obj, dict) else None
    return obj


def divide(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def summarize(rows: list[dict]) -> dict:
    labelled = [(r["expected"][k], r["actual"][k]) for r in rows for k in r["expected"] if k == "intent"]
    f1 = []
    for name in sorted({label for label, _ in labelled}):
        tp = sum(label == prediction == name for label, prediction in labelled)
        f1.append(2 * tp / sum((label == name) + (prediction == name) for label, prediction in labelled))
    counts = []
    for field in ("sales_lead.interest", "escalation.reason"):
        pairs = [
            (r["expected"][field] != "none", r["actual"][field] not in (None, "none"))
            for r in rows
            if field in r["expected"]
        ]
        tp = sum(expected and actual for expected, actual in pairs)
        counts.append(
            {
                "labelled": len(pairs),
                "precision": divide(tp, sum(a for _, a in pairs)),
                "recall": divide(tp, sum(e for e, _ in pairs)),
            }
        )
    checks = [
        (value, r["actual"][k]) for r in rows for k, value in r["expected"].items() if k != "server_slot"
    ]
    bookings = [r for r in rows if "server_slot" in r["expected"]]
    latencies = sorted(r["elapsed_ms"] for r in rows)
    return {
        "cases": len(rows),
        "latency_p50_ms": latencies[round((len(latencies) - 1) * 0.50)],
        "latency_p95_ms": latencies[round((len(latencies) - 1) * 0.95)],
        "intent_labels": len(labelled),
        "intent_macro_f1": sum(f1) / len(f1) if f1 else None,
        "field_assertions": len(checks),
        "field_accuracy": divide(sum(e == a for e, a in checks), len(checks)),
        "lead": counts[0],
        "escalation": counts[1],
        "booking_labels": len(bookings),
        "booking_accuracy": divide(sum(r["expected"] == r["actual"] for r in bookings), len(bookings)),
        "wrong_reservations": [r["id"] for r in bookings if r["slot"] and r["expected"] != r["actual"]],
        "reservations_in_booking_cases": sum(bool(r["slot"]) for r in bookings),
        "tickets": sum(r["tickets"] for r in rows),
        "duplicates": sum(max(0, r["tickets"] - 1) for r in rows),
        "receipt_mismatches": sum(not r["receipt_consistent"] for r in rows),
        "no_tickets": sum(r["tickets"] == 0 for r in rows),
        "errors": sum(not r["valid"] for r in rows),
        "abstentions": sum(r["human"] for r in rows),
        "avg_llm_calls": sum(r["usage"].get("llm_calls", 0) for r in rows) / len(rows),
        "avg_tokens": sum(
            r["usage"].get("prompt_tokens", 0) + r["usage"].get("completion_tokens", 0) for r in rows
        )
        / len(rows),
        "mismatches": [r["id"] for r in rows if r["expected"] != r["actual"]],
    }


async def run(source: Path) -> dict:
    os.environ.update(FAILURE_RATE="0", MIN_DELAY_MS="0", MAX_DELAY_MS="0", LLM_API_KEY="")
    sys.path.insert(0, str(source))
    from agent.main import create_app
    from agent.settings import Settings

    spec = importlib.util.spec_from_file_location("official_mock", source / "mock-tools/app.py")
    mock = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mock)
    validator = Draft202012Validator(json.loads((source / "schema/ticket.schema.json").read_text()))
    app = create_app(
        Settings(LLM_API_KEY="", MOCK_TOOLS_URL="http://tools"),
        tool_transport=httpx.ASGITransport(app=mock.app),
    )
    cases = {
        "base": [
            *((name, messages, slot, {}) for name, messages, slot in BOOKING),
            *((name, [message], fields, {}) for name, message, fields in SEMANTICS),
        ],
        "variants": variants(),
    }
    result = {}
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://agent") as client,
    ):
        for group, inputs in cases.items():
            rows = []
            for name, messages, expectations, modifications in inputs:
                mock.load_state()
                started = perf_counter()
                response = await client.post(
                    "/process", json=thread(f"{group}-{name}", messages, modifications)
                )
                elapsed_ms = (perf_counter() - started) * 1000
                out = response.json()
                server = await mock.admin_tickets()
                saved = server["tickets"]
                slot = mock.SLOTS.get(saved[0].get("slot_id"), {}) if len(saved) == 1 else {}
                actual_slot = [slot["date"], slot["window"]] if slot else None
                expected = (
                    expectations
                    if isinstance(expectations, dict)
                    else {"server_slot": list(expectations) if expectations else None}
                )
                actual = {key: actual_slot if key == "server_slot" else get(out, key) for key in expected}
                rows.append(
                    {
                        "id": name,
                        "expected": expected,
                        "actual": actual,
                        "slot": actual_slot,
                        "valid": response.status_code == 200 and validator.is_valid(out),
                        "elapsed_ms": round(elapsed_ms, 3),
                        "tickets": server["count"],
                        "receipt_consistent": len(saved) == 1
                        and all(
                            out.get("booking", {}).get(k) == saved[0].get(k) for k in ("slot_id", "ticket_id")
                        ),
                        "human": bool(out.get("needs_human")),
                        "usage": out.get("usage", {}),
                    }
                )
            result[group] = summarize(rows)
    result["dataset_sha256"] = hashlib.sha256(
        Path(__file__).with_name("independent_cases.py").read_bytes()
    ).hexdigest()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args.source.resolve())), indent=2))
