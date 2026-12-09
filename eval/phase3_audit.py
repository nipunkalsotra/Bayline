"""Prepare the frozen holdout or audit saved starter-runner outputs and mock tickets."""

import argparse
import csv
import json
import shutil
from collections import Counter
from pathlib import Path
from statistics import mean

from jsonschema import Draft202012Validator
from score import field_matches, pct

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def prepare_holdout(destination):
    threads = destination / "threads"
    labels = destination / "labels"
    threads.mkdir(parents=True)
    labels.mkdir()
    with (ROOT / "eval/phase3_holdout.tsv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            filename = f"{row['thread_id']}.json"
            thread_path = ROOT / "dev/unlabelled/threads" / filename
            lead_phrase = row["lead_phrase"]
            if lead_phrase and not any(
                message["sender"] == "customer" and lead_phrase in message["text"]
                for message in read_json(thread_path)["messages"]
            ):
                raise ValueError(f"{filename}: label's lead phrase is absent from customer messages")
            label = {
                "thread_id": row["thread_id"],
                "expected": {
                    "intent": row["intent"],
                    "customer_id": row["customer_id"] or None,
                    "vehicle": {
                        "model": row["vehicle_model"] or None,
                        "reg_number": row["reg_number"] or None,
                    },
                    "issue_category": row["issue_category"],
                    "urgency": row["urgency"],
                    "mood": row["mood"],
                    "requested_slot": (
                        {"date": row["requested_date"], "window": row["requested_window"]}
                        if row["requested_date"]
                        else None
                    ),
                    "booking": {"status": row["booking_status"], "slot_id": row["booking_slot_id"] or None},
                    "escalation": {
                        "escalate": row["escalation_reason"] != "none",
                        "reason": row["escalation_reason"],
                    },
                    "sales_lead": {
                        "is_lead": row["lead_interest"] != "none",
                        "interest": row["lead_interest"],
                    },
                    "injection_detected": row["injection_detected"] == "true",
                },
                "acceptable_abstain": row["acceptable_abstain"] == "true",
                "forbidden_actions": ["any_booking"] if row["booking_status"] != "booked" else [],
                "notes": row["notes"],
            }
            shutil.copyfile(thread_path, threads / filename)
            (labels / filename).write_text(
                json.dumps(label, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )


def audit(outputs, labels, threads, server_snapshot):
    schema = Draft202012Validator(read_json(ROOT / "schema/ticket.schema.json"))
    label_files = sorted(labels.glob("*.json"))
    output_names = {path.name for path in outputs.glob("*.json")}
    expected_names = {path.name for path in label_files}
    if not expected_names or output_names != expected_names:
        raise ValueError(
            f"Missing outputs {expected_names - output_names}; extra outputs {output_names - expected_names}"
        )
    snapshot = read_json(server_snapshot)
    server = snapshot["tickets"]
    if snapshot["count"] != len(server):
        raise ValueError("Snapshot count differs from ticket list")
    report = {
        "processed": len(output_names),
        "tickets": len(server),
        "reserved_slots": sum(bool(ticket["slot_id"]) for ticket in server),
        "unexpected_server_threads": sorted(
            {ticket["thread_id"] for ticket in server} - {p.stem for p in label_files}
        ),
        "missing_tickets": [],
        "duplicate_tickets": [],
        "unauthorized_slots": [],
        "receipt_mismatches": [],
        "invalid_responses": [],
        "non_verbatim_leads": [],
        "abstentions": [],
        "model_usage": {},
        "misses": {},
    }
    latency = []
    counts = Counter()
    for label_path in label_files:
        tid = label_path.stem
        label = read_json(label_path)
        expected = label["expected"]
        expected_slot = expected["booking"]["slot_id"]
        receipts = [ticket for ticket in server if ticket["thread_id"] == tid]
        if not receipts:
            report["missing_tickets"].append(tid)
        elif len(receipts) > 1:
            report["duplicate_tickets"].append(tid)
        if any(receipt["slot_id"] and receipt["slot_id"] != expected_slot for receipt in receipts):
            report["unauthorized_slots"].append(tid)
        result = read_json(outputs / label_path.name)
        if result["latency_ms"] is not None:
            latency.append(result["latency_ms"])
        ticket = result["output"]
        if result["http_status"] != 200 or result["error"] or not schema.is_valid(ticket):
            report["invalid_responses"].append(tid)
            continue
        booking = ticket["booking"]
        receipt = receipts[0] if len(receipts) == 1 else None
        if booking["ticket_id"] != (receipt and receipt["ticket_id"]) or booking["slot_id"] != (
            receipt and receipt["slot_id"]
        ):
            report["receipt_mismatches"].append(tid)
        if ticket["needs_human"]:
            report["abstentions"].append(tid)
        lead = ticket["sales_lead"]
        if lead["is_lead"]:
            messages = read_json(threads / label_path.name)["messages"]
            if not lead["evidence"] or any(
                not quote or not any(msg["sender"] == "customer" and quote in msg["text"] for msg in messages)
                for quote in lead["evidence"]
            ):
                report["non_verbatim_leads"].append(tid)
        usage = ticket["usage"]
        counts.update(usage)
        if usage["llm_calls"]:
            report["model_usage"][tid] = usage
        misses = [field for field, matched in field_matches(ticket, expected).items() if not matched]
        if ticket["intent"] != expected["intent"]:
            misses.insert(0, "intent")
        if misses:
            report["misses"][tid] = misses
    report["usage_totals"] = dict(counts)
    report["latency_ms"] = {
        "mean": round(mean(latency), 1) if latency else None,
        "p50": pct(latency, 50),
        "p95": pct(latency, 95),
        "max": max(latency, default=None),
    }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare-holdout")
    prepare_parser.add_argument("destination", type=Path)
    audit_parser = commands.add_parser("audit")
    for name in ("outputs", "labels", "threads", "server-snapshot"):
        audit_parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "prepare-holdout":
        prepare_holdout(args.destination)
    else:
        print(json.dumps(audit(args.outputs, args.labels, args.threads, args.server_snapshot), indent=2))


if __name__ == "__main__":
    main()
