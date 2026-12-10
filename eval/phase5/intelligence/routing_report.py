"""Attribute end-to-end semantic changes to routing, proposal quality and reconciliation."""

import argparse
import json
from collections import Counter
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def outcomes(ticket):
    return {
        **{key: ticket.get(key) for key in ("intent", "issue_category", "mood", "urgency")},
        "sales_lead": (
            ticket.get("sales_lead", {}).get("is_lead"),
            ticket.get("sales_lead", {}).get("interest"),
        ),
        "escalation": ticket.get("escalation", {}).get("reason"),
    }


def proposals(raw):
    lead = raw.get("is_sales_lead")
    interest = raw.get("sales_interest")
    sales = (False, "none") if lead is False else None
    if lead is True and interest not in (None, "none"):
        sales = (True, interest)
    return {
        **{key: raw.get(key) for key in ("intent", "issue_category", "mood", "urgency")},
        "sales_lead": sales,
        "escalation": raw.get("escalation_reason"),
    }


def trace_rows(path):
    return {row["thread_id"]: row for row in map(json.loads, path.read_text().splitlines())}


def compare(run, control, labels):
    rows = trace_rows(run / "telemetry.jsonl")
    counts = Counter()
    by_field = {}
    for path in sorted((run / "outputs").glob("*.json")):
        case = path.stem
        expected = outcomes(read(labels / path.name)["expected"])
        actual = outcomes(read(path)["output"] or {})
        rules = outcomes(read(control / "outputs" / path.name)["output"] or {})
        trace = rows.get(case, {})
        rec = trace.get("raw_proposal")
        suggested = proposals(rec or {})
        usage = trace.get("usage", {})
        calls = usage.get("llm_calls", 0)
        counts["threads"] += 1
        counts["threads_dispatched"] += int(calls > 0)
        counts["threads_with_valid_proposal"] += int(rec is not None)
        counts["threads_fell_back_after_dispatch"] += int(calls > 0 and rec is None)
        counts["attempts"] += calls
        attempts = trace.get("model_attempts", [])
        counts["attempts_with_outcome_detail"] += len(attempts)
        counts["provider_prevalidation_failures"] += sum(a["outcome"] != "valid" for a in attempts)
        counts["attempts_with_status_detail"] += sum(a["http_status"] is not None for a in attempts)
        counts["provider_http_error_attempts"] += sum((a["http_status"] or 0) >= 400 for a in attempts)
        counts["rate_limit_attempts"] += sum(a["http_status"] == 429 for a in attempts)
        counts["timeout_attempts"] += sum(a["outcome"] == "TimeoutError" for a in attempts)
        counts["attempts_with_missing_usage"] += sum(
            a["prompt_tokens"] is None or a["completion_tokens"] is None for a in attempts
        )
        counts["grounded_changes"] += len(trace.get("model_accepted", []))
        counts["unsupported_proposal_fields"] += len(trace.get("model_rejected", []))
        counts["threads_with_tool_unavailability"] += int(
            any(
                "unverified" in note or "unavailable" in note or "unknown" in note
                for note in trace.get("notes", [])
            )
        )
        n_correct_routed = 0
        n_incorrect_routed = 0
        for field, gold in expected.items():
            totals = by_field.setdefault(field, Counter())
            before_ok, after_ok = rules[field] == gold, actual[field] == gold
            raw = suggested[field]
            applied = field in trace.get("model_accepted", [])
            requested = field in trace.get("model_questions", [])
            totals["rules_correct"] += int(before_ok)
            totals["rules_correct_and_no_call"] += int(before_ok and not calls)
            totals["rules_incorrect"] += int(not before_ok)
            totals["rules_incorrect_and_no_dispatch"] += int(not before_ok and not calls)
            totals["rules_incorrect_and_not_routed_for_field"] += int(not before_ok and not requested)
            totals["rules_incorrect_and_routed_but_no_proposal"] += int(
                not before_ok and requested and rec is None
            )
            totals["rules_incorrect_and_raw_correct"] += int(not before_ok and raw == gold)
            totals["rules_incorrect_and_correct_proposal_rejected"] += int(
                not before_ok and requested and raw == gold and not after_ok
            )
            totals["beneficial_model_changes"] += int(applied and not before_ok and after_ok)
            totals["harmful_model_changes"] += int(applied and before_ok and not after_ok)
            totals["incorrect_proposals_applied"] += int(applied and raw is not None and raw != gold)
            totals["incorrect_proposals_withheld"] += int(
                requested and raw is not None and raw != gold and not applied
            )
            totals["net_semantic_change"] += int(after_ok) - int(before_ok)
            if requested and raw is not None:
                counts["non_null_requested_fields_proposed"] += 1
                counts["proposed_fields_grounded"] += int(field not in trace.get("model_rejected", []))
                n_correct_routed += int(raw == gold)
                n_incorrect_routed += int(raw != gold)
        counts["partial_proposals"] += int(n_correct_routed > 0 and n_incorrect_routed > 0)

    def ratio(numerator, denominator):
        return counts[numerator] / counts[denominator] if counts[denominator] else None

    return {
        "totals": dict(counts),
        "rates": {
            "successful_proposal_per_dispatched_thread": ratio(
                "threads_with_valid_proposal", "threads_dispatched"
            ),
            "grounded_requested_fields": ratio(
                "proposed_fields_grounded", "non_null_requested_fields_proposed"
            ),
            "grounded_fields_applied": ratio("grounded_changes", "proposed_fields_grounded"),
            "attempts_failed_before_grounding": ratio(
                "provider_prevalidation_failures", "attempts_with_outcome_detail"
            ),
        },
        "by_field": {field: dict(values) for field, values in by_field.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(compare(args.run, args.control, args.labels), indent=2))


if __name__ == "__main__":
    main()
