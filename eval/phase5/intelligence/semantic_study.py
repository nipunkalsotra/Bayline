"""Run a fixed, tool-free semantic comparison; retain each original response locally."""

import argparse
import asyncio
import hashlib
import json
import os
import statistics
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field

from agent.contracts import Thread
from agent.deadline import Deadline
from agent.extraction.evidence import build
from agent.llm import (
    EVIDENCE_FIELDS,
    RESPONSE_SCHEMA,
    SYSTEM_PROMPT,
    ModelAdapter,
    ModelUsage,
    Proposal,
    render_prompt,
)
from agent.providers import GROQ_QWEN, structured_mode
from agent.settings import Settings

MODELS = {
    "openai/gpt-oss-20b": ("groq", "low"),
    "openai/gpt-oss-120b": ("groq", "low"),
    GROQ_QWEN: ("groq", "none"),
    "gemini-3.8-flash": ("gemini", "low"),
    "gemini-3.6-flash": ("gemini", "low"),
}
TASK = (
    SYSTEM_PROMPT
    + " In this review also return requested_date (local YYYY-MM-DD) and requested_window (morning, "
    "afternoon, or evening) for the customer's final current appointment request. Resolve relative "
    "dates against now. Return null for an unresolved date or window, a withdrawn visit, or a dealer "
    "offer the customer has not requested or accepted. Include short exact appointment_evidence "
    "quotes for the request or correction, using message_id and quote. Use an empty array if none. "
    "These are semantic observations. Return no IDs other than message IDs."
)
STUDY_SCHEMA = {
    **RESPONSE_SCHEMA,
    "required": [*RESPONSE_SCHEMA["required"], "requested_date", "requested_window", "appointment_evidence"],
    "properties": {
        **RESPONSE_SCHEMA["properties"],
        "requested_date": {"type": ["string", "null"]},
        "requested_window": {"type": ["string", "null"], "enum": ["morning", "afternoon", "evening", None]},
        "appointment_evidence": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["message_id", "quote"],
                "properties": {"message_id": {"type": "string"}, "quote": {"type": "string"}},
            },
        },
    },
}


class AppointmentQuote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    message_id: str
    quote: str = Field(min_length=1, max_length=200)


class StudyProposal(Proposal):
    requested_date: str | None = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    requested_window: Literal["morning", "afternoon", "evening"] | None
    appointment_evidence: list[AppointmentQuote] = Field(max_length=6)


def read(path):
    return json.loads(path.read_text())


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def provider_key(env_file, provider):
    values = dotenv_values(env_file, interpolate=False)
    variable = "GEMINI_API_KEY" if provider == "gemini" else "GROQ_API_KEY"
    key = os.environ.get(variable) or values.get(variable)
    if not key and (os.environ.get("LLM_PROVIDER") or values.get("LLM_PROVIDER", "groq")) == provider:
        key = os.environ.get("LLM_API_KEY") or values.get("LLM_API_KEY")
    if not key:
        raise ValueError(f"Credential for {provider} is unavailable")
    return key


def exact_quote(item, thread):
    return any(
        message.id == item["message_id"]
        and message.sender == "customer"
        and message.type != "forwarded"
        and message.text.count(item["quote"]) == 1
        for message in thread.messages
    )


async def run(model, args, paths, manifest):
    provider, effort = MODELS[model]
    settings = Settings(
        _env_file=None,
        LLM_PROVIDER=provider,
        LLM_MODEL=model,
        LLM_API_KEY=provider_key(args.env, provider),
        LLM_REASONING_EFFORT=effort,
        LLM_MAX_COMPLETION_TOKENS=args.completion_tokens,
        LLM_TIMEOUT_S=20,
        LLM_MAX_CALLS_PER_THREAD=1,
    )
    adapter = ModelAdapter(settings)
    path = args.out / model.replace("/", "_")
    path.mkdir(mode=0o700)
    relative = path.name + "/raw.jsonl"
    previous = (args.continue_from / relative).read_bytes() if args.continue_from else b""
    results = [json.loads(row) for row in previous.splitlines()]
    if [row["id"] for row in results] != [p.stem for p in paths[: len(results)]]:
        raise ValueError("Previous results are not a prefix of the frozen order")
    last = results[-1]["attempts"] if results else []
    prior_status = last[-1]["http_status"] if last else None
    stop_reason = (
        f"HTTP {prior_status} {last[-1]['provider_code'] or ''}".strip()
        if prior_status in {401, 403, 404, 429}
        else None
    )
    try:
        (path / "raw.jsonl").write_bytes(previous)
        with (path / "raw.jsonl").open("a", buffering=1) as raw:
            pending = [] if stop_reason else paths[len(results) :]
            for index, thread_path in enumerate(pending, start=len(results)):
                thread = Thread.model_validate_json(thread_path.read_text())
                context = build(thread.thread_id, thread.now, thread.messages)
                prompt = render_prompt(context, frozenset(EVIDENCE_FIELDS) | {"requested_appointment"})
                usage = ModelUsage()
                proposal = await adapter.infer(
                    prompt,
                    usage,
                    Deadline(55, 22),
                    system_prompt=TASK,
                    schema=STUDY_SCHEMA,
                    contract=StudyProposal,
                )
                result = {
                    "id": thread_path.stem,
                    "prompt_sha256": digest(f"{TASK}\n{prompt}"),
                    "proposal": proposal.model_dump() if proposal is not None else None,
                    "calls": usage.calls,
                    "attempts": [asdict(attempt) for attempt in usage.attempts],
                }
                results.append(result)
                print(json.dumps(result, ensure_ascii=False), file=raw)
                attempt = usage.attempts[-1] if usage.attempts else None
                if attempt and attempt.http_status in {401, 403, 404, 429}:
                    stop_reason = f"HTTP {attempt.http_status} {attempt.provider_code or ''}".strip()
                    break
                quota = attempt.rate_headers or {} if attempt else {}
                daily = quota.get("x-ratelimit-remaining-requests", "")
                if daily.isdecimal() and int(daily) < 10:
                    stop_reason = "preserved last ten daily requests"
                    break
                if index + 1 < len(paths):
                    tokens = quota.get("x-ratelimit-remaining-tokens", "")
                    await asyncio.sleep(
                        max(args.interval, 60) if tokens.isdecimal() and int(tokens) < 2500 else args.interval
                    )
    finally:
        await adapter.aclose()
    (path / "raw.sha256").write_text(hashlib.sha256((path / "raw.jsonl").read_bytes()).hexdigest() + "\n")
    metrics = score(results, args.subset, manifest)
    metrics.update(
        provider=provider,
        model=model,
        mode=structured_mode(provider, model),
        reasoning_effort=effort,
        completion_cap=args.completion_tokens,
        task_sha256=digest(TASK),
        schema_sha256=digest(json.dumps(STUDY_SCHEMA, sort_keys=True)),
        subset_manifest_sha256=manifest["subset_manifest_sha256"],
        stop_reason=stop_reason,
        interval_s=args.interval,
        resumed_prefix=len(previous.splitlines()),
        resumed_prefix_sha256=hashlib.sha256(previous).hexdigest() if previous else None,
    )
    (path / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    print(model, metrics["coverage"], metrics["valid_responses"], stop_reason, flush=True)


def score(results, subset, manifest):
    attempts = [attempt for row in results for attempt in row["attempts"]]
    hits = Counter()
    exact = Counter()
    support = Counter()
    correction_intent = []
    oracles = read(subset / "action_oracle.json")["threads"]
    for row in results:
        thread_id = row["id"]
        proposal = row["proposal"]
        expected = read(subset / "labels" / f"{thread_id}.json")["expected"]
        oracle = oracles[thread_id]
        thread = Thread.model_validate_json((subset / "threads" / f"{thread_id}.json").read_text())
        pred = proposal or {}
        for field in ("intent", "issue_category", "urgency", "mood"):
            hits[field] += int(pred.get(field) == expected[field])
        hits["sales_interpretation"] += int(
            (pred.get("is_sales_lead"), pred.get("sales_interest"))
            == (expected["sales_lead"]["is_lead"], expected["sales_lead"]["interest"])
        )
        hits["escalation_reason"] += int(pred.get("escalation_reason") == expected["escalation"]["reason"])
        slot = expected["requested_slot"] or {}
        slot_correct = (pred.get("requested_date"), pred.get("requested_window")) == (
            slot.get("date"),
            slot.get("window"),
        )
        hits["requested_slot"] += int(proposal is not None and slot_correct)
        if slot:
            hits["present_requested_slots_correct"] += int(slot_correct)
            support["present_requested_slots"] += 1
        if expected["intent"] in {"reschedule", "cancel"}:
            correction_intent.append(pred.get("intent") == expected["intent"])
        for item in (*pred.get("evidence", []), *pred.get("appointment_evidence", [])):
            support["quotes"] += 1
            exact["quotes"] += int(exact_quote(item, thread))
            if item.get("field") == "sales_lead" and pred.get("is_sales_lead"):
                support["positive_sales_quotes"] += 1
                exact["positive_sales_quotes_with_oracle_overlap"] += int(
                    exact_quote(item, thread)
                    and any(item["quote"] in q or q in item["quote"] for q in oracle["supporting_quotes"])
                )
    durations = sorted(a["elapsed_ms"] for a in attempts)
    return {
        "coverage": [len(results), len(manifest["thread_ids"])],
        "calls": sum(x["calls"] for x in results),
        "valid_responses": sum(x["proposal"] is not None for x in results),
        "initial_attempt_outcomes": dict(Counter(a["outcome"] for a in attempts)),
        "http_outcomes": dict(Counter(str(a["http_status"]) for a in attempts)),
        "reported_prompt_tokens": sum(a["prompt_tokens"] or 0 for a in attempts),
        "reported_completion_tokens": sum(a["completion_tokens"] or 0 for a in attempts),
        "reported_reasoning_tokens": sum(a["reasoning_tokens"] or 0 for a in attempts)
        if any(a["reasoning_tokens"] is not None for a in attempts)
        else None,
        "calls_without_full_token_usage": sum(
            a["prompt_tokens"] is None or a["completion_tokens"] is None for a in attempts
        ),
        "latency_ms": {
            "p50": statistics.median(durations),
            "p95": durations[(95 * len(durations) + 99) // 100 - 1],
            "max": max(durations),
        }
        if durations
        else None,
        "hits": dict(hits),
        "correction_or_cancellation_intent_hits": [sum(correction_intent), len(correction_intent)],
        "quote_support_denominators": dict(support),
        "quote_support_hits": dict(exact),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subset", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, action="append", required=True)
    parser.add_argument("--interval", type=float, default=17)
    parser.add_argument("--completion-tokens", type=int, default=1100)
    parser.add_argument(
        "--continue-from", type=Path, help="copy a prior result prefix and dispatch only its suffix"
    )
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir(mode=0o700)
    manifest = read(Path(__file__).with_name("comparison_subset.json"))
    paths = sorted((args.subset / "threads").glob("*.json"))
    checksums = (args.subset / "SUBSET.sha256").read_text()
    if [path.stem for path in paths] != manifest["thread_ids"] or digest(checksums) != manifest[
        "subset_manifest_sha256"
    ]:
        raise ValueError("Comparison subset changed")
    for line in checksums.splitlines():
        sha, relative = line.split("  ", 1)
        if hashlib.sha256((args.subset / relative).read_bytes()).hexdigest() != sha:
            raise ValueError(f"Comparison file changed: {relative}")

    async def study():
        await asyncio.gather(*(run(model, args, paths, manifest) for model in args.model))

    asyncio.run(study())


if __name__ == "__main__":
    main()
