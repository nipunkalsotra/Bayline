"""Dealership policy: what may be reserved, what must wait for the customer, what we abstain on."""

from dataclasses import dataclass

from agent.contracts import Slot, Ticket, Vehicle
from agent.extraction.dates import SlotRequest
from agent.extraction.fields import BOOKING_INTENTS

SLOT_RANGE = ("2027-01-12", "2027-02-06")


@dataclass(frozen=True)
class BookingPlan:
    """What the rules authorise before any tool is called."""

    requested: Slot | None
    may_reserve: bool
    status: str
    reason: str


def plan_booking(intent: str, request: SlotRequest) -> BookingPlan:
    """Only a complete, consented slot from the customer authorises a reservation."""
    if intent not in BOOKING_INTENTS:
        return BookingPlan(None, False, "not_needed", "no slot involved")
    if not request.complete:
        return BookingPlan(None, False, "awaiting_customer", "scheduling asked for but not pinned down")
    if not request.consented:
        return BookingPlan(None, False, "awaiting_customer", "slot not chosen by the customer")
    slot = Slot(date=request.date.isoformat(), window=request.window)
    return BookingPlan(slot, True, "booked", "complete consented slot")


def should_abstain(plan: BookingPlan, outcome_unknown: bool) -> bool:
    """Material uncertainty only: an unpinned scheduling ask, or an unverified tool outcome."""
    return outcome_unknown or (plan.status == "awaiting_customer" and plan.requested is None)


def ticket_summary(
    intent: str, vehicle: Vehicle, issue: str, plan: BookingPlan, urgency: str, escalate: bool
) -> str:
    """Application-generated: never echoes customer text back into the tool payload."""
    parts = [intent, issue, f"urgency {urgency}"]
    if vehicle.model or vehicle.reg_number:
        parts.append(" ".join(p for p in (vehicle.model, vehicle.reg_number) if p))
    if plan.requested:
        parts.append(f"requested {plan.requested.date} {plan.requested.window}")
    if escalate:
        parts.append("ESCALATED")
    return " | ".join(parts)[:300]


def write_payload(ticket: Ticket, summary: str, slot_id: str | None) -> dict:
    """Frozen before the first attempt so every replay carries an identical body."""
    return {
        "thread_id": ticket.thread_id,
        "customer_id": ticket.customer_id,
        "intent": ticket.intent,
        "slot_id": slot_id,
        "summary": summary,
        "escalate": ticket.escalation.escalate,
    }
