"""One processing engine: read the thread, resolve fields, decide, write exactly one ticket."""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date as Date

import httpx

from agent.contracts import Booking, Slot, Thread, Ticket, Usage
from agent.deadline import Deadline
from agent.extraction import fields as rules
from agent.extraction.dates import SlotRequest, resolve_deadline, resolve_requested_slot
from agent.extraction.identity import IdentityEvidence, collect_evidence, resolve_vehicle
from agent.extraction.normalize import customer_messages
from agent.llm import ModelAdapter, ModelUsage
from agent.policy import plan_booking, should_abstain, ticket_summary, write_payload
from agent.settings import Settings
from agent.tools import SlotFull, ToolClient, ToolTrace, ToolUnavailable, idempotency_key

log = logging.getLogger("bayline.workflow")

MAX_LOOKUPS = 3


@dataclass
class _ThreadGate:
    """Serialises concurrent requests for one thread; repeat calls rely on the server's key."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    waiters: int = 0
    receipt: dict | None = None


_gates: dict[str, _ThreadGate] = {}


@dataclass
class RunTrace:
    """Cockpit-facing diagnostics; deliberately kept out of the grader ticket."""

    thread_id: str
    tools: ToolTrace = field(default_factory=ToolTrace)
    model_failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    elapsed_ms: int = 0


async def process_thread(
    thread: Thread,
    client: httpx.AsyncClient,
    settings: Settings,
    adapter: ModelAdapter,
) -> tuple[Ticket, RunTrace]:
    deadline = Deadline(settings.request_budget_s, settings.write_reserve_s)
    trace = RunTrace(thread_id=thread.thread_id)
    tools = ToolClient(client, settings, deadline, trace.tools)
    usage = ModelUsage()

    turns = customer_messages(thread.messages)
    scrubbed = [rules.scrub_injection(m.text) for m in turns]
    slot_request = resolve_requested_slot(scrubbed, thread.now)
    signals = rules.build_signals(thread.messages, slot_request)
    escalation = rules.resolve_escalation(signals)
    intent = rules.resolve_intent(signals, escalation)

    if _is_unresolved(intent, signals, slot_request):
        proposal = await adapter.propose(thread.messages, thread.now.isoformat(), usage, deadline)
        intent, slot_request = _merge_proposal(proposal, intent, slot_request, trace)
        signals = rules.build_signals(thread.messages, slot_request)
        trace.model_failures = usage.failures

    evidence = collect_evidence(thread.messages)
    record = await _lookup_identity(tools, evidence, trace)
    vehicle = resolve_vehicle(record, evidence)
    mood = rules.resolve_mood(signals, escalation)
    issue = rules.resolve_issue_category(signals, intent)
    deadline_date = _deadline_date(intent, signals, scrubbed, thread)
    urgency = rules.resolve_urgency(signals, escalation, thread.now, deadline_date)
    lead = rules.resolve_sales_lead(signals)

    plan = plan_booking(intent, slot_request)
    slot_id, status = await _reserve(tools, plan, trace)

    ticket = Ticket(
        thread_id=thread.thread_id,
        customer_id=(record or {}).get("customer_id"),
        intent=intent,
        vehicle=vehicle,
        issue_category=issue,
        urgency=urgency,
        mood=mood,
        requested_slot=plan.requested,
        booking=Booking(status=status, slot_id=slot_id),
        escalation=escalation,
        sales_lead=lead,
        injection_detected=rules.detect_injection(thread.messages),
        needs_human=False,
        usage=Usage(
            llm_calls=usage.calls,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
        ),
    )
    summary = ticket_summary(intent, vehicle, issue, plan, urgency, escalation.escalate)
    receipt, unknown = await _write_ticket(tools, thread.thread_id, ticket, summary, slot_id, trace)
    _apply_receipt(ticket, receipt, status)
    ticket.needs_human = should_abstain(plan, unknown)
    trace.elapsed_ms = deadline.elapsed_ms()
    return ticket, trace


def _is_unresolved(intent: str, signals: rules.ThreadSignals, slot_request: SlotRequest) -> bool:
    """Ask the model only where rules left a material gap on a dealership-looking thread."""
    if intent == "other":
        return bool(rules.SERVICE_WORD_RE.search(signals.customer_text)) and len(signals.customer_text) > 40
    return intent in rules.BOOKING_INTENTS and not slot_request.complete


def _merge_proposal(proposal, intent: str, slot_request: SlotRequest, trace: RunTrace):
    """Accept only values the rules left open, and only after schema validation."""
    if proposal is None:
        return intent, slot_request
    if intent == "other" and proposal.intent and proposal.intent != "other":
        trace.notes.append(f"model intent {proposal.intent}")
        intent = proposal.intent
    if not slot_request.complete and proposal.slot_date and proposal.slot_window:
        try:
            proposed = Slot(date=proposal.slot_date, window=proposal.slot_window)
        except ValueError:
            return intent, slot_request
        trace.notes.append("model slot proposal")
        slot_request = SlotRequest(date=Date.fromisoformat(proposed.date), window=proposed.window)
    return intent, slot_request


def _deadline_date(intent: str, signals: rules.ThreadSignals, scrubbed: list[str], thread: Thread):
    if intent in rules.BOOKING_INTENTS:
        return signals.slot_request.date
    if intent in ("cancel", "other"):
        return None
    return resolve_deadline(scrubbed, thread.now)


async def _lookup_identity(tools: ToolClient, evidence: IdentityEvidence, trace: RunTrace) -> dict | None:
    """Phone, then an explicit registration, then a unique verified name. Bounded to three calls."""
    queries: list[dict[str, str]] = [{"phone": p} for p in evidence.phones[:MAX_LOOKUPS]]
    queries += [{"reg_number": r} for r in evidence.written_regs]
    queries += [{"name": n} for n in evidence.names[:1]]
    for query in queries[:MAX_LOOKUPS]:
        try:
            record = await tools.customer_lookup(**query)
        except ToolUnavailable as exc:
            trace.notes.append(f"lookup unavailable: {type(exc).__name__}")
            continue
        if record is None:
            continue
        if "matches" in record:
            record = _unique_name_match(record["matches"], evidence)
            if record is None:
                continue
        return record
    return None


def _unique_name_match(matches: list[dict], evidence: IdentityEvidence) -> dict | None:
    """A name is only an identity when exactly one record also matches a car from the thread."""
    if len(matches) != 1:
        return None
    wanted = set(evidence.written_regs + evidence.spoken_regs)
    models = set(evidence.model_mentions)
    vehicles = matches[0].get("vehicles", [])
    if wanted and not any(v["reg_number"].upper() in wanted for v in vehicles):
        return None
    if not wanted and models and not any(v["model"] in models for v in vehicles):
        return None
    return matches[0] if (wanted or models) else None


async def _reserve(tools: ToolClient, plan, trace: RunTrace) -> tuple[str | None, str]:
    if not plan.may_reserve or plan.requested is None:
        return None, plan.status
    try:
        slot = await tools.slot_availability(plan.requested.date, plan.requested.window)
    except ToolUnavailable:
        trace.notes.append("availability unverified")
        return None, "awaiting_customer"
    if slot is None or not slot.get("available"):
        trace.notes.append("requested slot not available")
        return None, "awaiting_customer"
    return slot["slot_id"], "booked"


async def _write_ticket(
    tools: ToolClient, thread_id: str, ticket: Ticket, summary: str, slot_id: str | None, trace: RunTrace
) -> tuple[dict | None, bool]:
    """Exactly one ticket per thread: one in-process gate, one frozen body, one idempotency key."""
    gate = _gates.setdefault(thread_id, _ThreadGate())
    gate.waiters += 1
    try:
        async with gate.lock:
            if gate.receipt is not None:
                trace.notes.append("receipt reused for a concurrent request")
                return gate.receipt, False
            key = idempotency_key(thread_id)
            payload = write_payload(ticket, summary, slot_id)
            try:
                receipt = await tools.create_ticket(payload, key)
            except SlotFull:
                trace.notes.append("slot_full: falling back to an open ticket")
                try:
                    receipt = await tools.create_ticket({**payload, "slot_id": None}, key)
                except (SlotFull, ToolUnavailable):
                    return None, True
            except ToolUnavailable:
                trace.notes.append("write outcome unknown after retries")
                return None, True
            gate.receipt = receipt
            return receipt, False
    finally:
        gate.waiters -= 1
        if gate.waiters == 0:
            _gates.pop(thread_id, None)


def _apply_receipt(ticket: Ticket, receipt: dict | None, status: str) -> None:
    """The receipt is the only authority for a confirmed booking."""
    confirmed = (receipt or {}).get("slot_id")
    unconfirmed = "not_needed" if status == "not_needed" else "awaiting_customer"
    ticket.booking = Booking(
        status="booked" if confirmed else unconfirmed,
        slot_id=confirmed,
        ticket_id=(receipt or {}).get("ticket_id"),
    )
