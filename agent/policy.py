"""Dealership policy: what may be reserved, what waits for the customer, what we abstain on.

The model can propose meaning; only this module decides an action, and only an authorising
consent state from the customer's own words can reach the reservation path.
"""

from dataclasses import dataclass
from enum import StrEnum

from agent.contracts import Slot, Ticket, Vehicle
from agent.extraction.conversation import ConsentState, SlotState
from agent.extraction.fields import BOOKING_INTENTS


class Uncertainty(StrEnum):
    """Named reasons a ticket is not fully settled; the action-critical ones abstain."""

    # Two different things used to share one name. "No slot is outstanding from our side" is a
    # conclusion, and the ticket already carries it as booking.status = awaiting_customer;
    # "a time was put in play and we could not pin it down" is a failure a human must settle.
    SLOT_NOT_YET_REQUESTED = "SLOT_NOT_YET_REQUESTED"
    SLOT_UNDETERMINED = "SLOT_UNDETERMINED"
    UNVERIFIED_CONSENT = "UNVERIFIED_CONSENT"
    AMBIGUOUS_CONSENT = "AMBIGUOUS_CONSENT"
    UNRESOLVED_DATE = "UNRESOLVED_DATE"
    CONFLICTING_INTENTS = "CONFLICTING_INTENTS"
    CONFLICTING_IDENTITY = "CONFLICTING_IDENTITY"
    AMBIGUOUS_VEHICLE = "AMBIGUOUS_VEHICLE"
    UNCERTAIN_SALES_INTEREST = "UNCERTAIN_SALES_INTEREST"
    UNCONFIRMED_WRITE = "UNCONFIRMED_WRITE"
    ESCALATION_NOT_VERIFIED = "ESCALATION_NOT_VERIFIED"
    UNVERIFIED_LOOKUP = "UNVERIFIED_LOOKUP"
    UNSUPPORTED_PROPOSAL = "UNSUPPORTED_PROPOSAL"
    UNREADABLE_TRANSCRIPT = "UNREADABLE_TRANSCRIPT"
    AMBIGUOUS_MESSAGE_IDS = "AMBIGUOUS_MESSAGE_IDS"
    # A requested reservation was held because the lookups could not settle who the customer is.
    UNRESOLVED_IDENTITY = "UNRESOLVED_IDENTITY"


# Uncertainty that changes what a human must do before the case is safe to act on. Competing
# intents and an unclear lead route to the model instead: the precedence rules still answer them,
# and abstaining would discard an answer we do have.
ACTION_CRITICAL = frozenset(
    {
        Uncertainty.SLOT_UNDETERMINED,
        Uncertainty.UNVERIFIED_CONSENT,
        Uncertainty.AMBIGUOUS_CONSENT,
        Uncertainty.UNRESOLVED_DATE,
        Uncertainty.CONFLICTING_IDENTITY,
        Uncertainty.UNCONFIRMED_WRITE,
        Uncertainty.ESCALATION_NOT_VERIFIED,
        Uncertainty.AMBIGUOUS_MESSAGE_IDS,
        Uncertainty.UNRESOLVED_IDENTITY,
    }
)

IDENTITY_HOLD = "customer identity is not verified"


@dataclass(frozen=True)
class BookingPlan:
    """What the rules authorise before any tool is called."""

    requested: Slot | None
    may_reserve: bool
    status: str
    reason: str


def plan_booking(
    intent: str, slot: SlotState, *, identity_conflict: bool = False, time_in_play: bool = True
) -> BookingPlan:
    """Only a complete slot the customer themselves asked for or accepted authorises a write.

    ``time_in_play`` is False only when the customer's words contain no day or window at all,
    in any tense, condition or polarity.
    """
    if intent not in BOOKING_INTENTS:
        return BookingPlan(None, False, "not_needed", "no slot involved")
    if slot.consent is ConsentState.CANCELLED:
        return BookingPlan(None, False, "not_needed", "the request was withdrawn")
    no_time = not time_in_play and not slot.temporal_named
    if intent == "pickup_drop" and no_time and slot.consent in _NOTHING_PINNED:
        # Collection or delivery logistics with no day or time in play at all (returning a car
        # that is already in the workshop, a driver for a visit that already exists, where to
        # meet): there is no workshop slot to hold, so nothing is awaited from the customer.
        return BookingPlan(None, False, "not_needed", "transport logistics, no slot in play")
    requested = Slot(date=slot.date.isoformat(), window=slot.window) if slot.complete else None
    if not slot.consent.authorises:
        # The ask is still reported; only the authority to reserve it is withheld.
        return BookingPlan(requested, False, "awaiting_customer", _waiting_reason(slot))
    if requested is None:
        return BookingPlan(None, False, "awaiting_customer", "slot is missing a date or a window")
    if slot.reference_date is not None and slot.date < slot.reference_date:
        return BookingPlan(requested, False, "awaiting_customer", "requested date has passed")
    if identity_conflict:
        # Conflicting or unsettled identity: preserve the ask, hold the reservation.
        return BookingPlan(requested, False, "awaiting_customer", IDENTITY_HOLD)
    return BookingPlan(requested, True, "booked", f"consent: {slot.consent}")


def _waiting_reason(slot: SlotState) -> str:
    return {
        ConsentState.NONE: "scheduling implied but no slot named",
        ConsentState.INCOMPLETE: "scheduling asked for but not pinned down",
        ConsentState.MENTIONED_ONLY: "a date was mentioned without asking us to book it",
        ConsentState.DEALER_PROPOSED: "our offer has not been answered",
        ConsentState.REJECTED: "the only candidate day was turned down",
        ConsentState.CONFLICTED: "several live options with no selection",
        ConsentState.DEFERRED: "the customer said they would confirm later",
    }.get(slot.consent, str(slot.consent))


def assess(
    slot: SlotState,
    plan: BookingPlan,
    *,
    identity_conflict: bool,
    ambiguous_vehicle: bool,
    lookup_unverified: bool,
    write_unknown: bool,
    extra: frozenset[str] = frozenset(),
) -> frozenset[str]:
    """Collect the named reasons this ticket is unsettled, action-critical or not."""
    reasons: set[str] = set(extra)
    if write_unknown:
        reasons.add(Uncertainty.UNCONFIRMED_WRITE)
    if identity_conflict:
        reasons.add(Uncertainty.CONFLICTING_IDENTITY)
    if ambiguous_vehicle:
        reasons.add(Uncertainty.AMBIGUOUS_VEHICLE)
    if lookup_unverified:
        reasons.add(Uncertainty.UNVERIFIED_LOOKUP)
    if plan.status == "awaiting_customer" and plan.requested is None:
        reasons.add(_unsettled_slot(slot))
    return frozenset(reasons)


# The consent machine reached a named outcome in which no slot is outstanding from our side: the
# customer turned the only candidate day down, or said they would come back with the answer.
# Both are conclusions the ticket already reports as booking.status = awaiting_customer.
_SETTLED_WITHOUT_SLOT = frozenset({ConsentState.REJECTED, ConsentState.DEFERRED})
# Nobody has raised a day at all, or scheduling was asked for in the abstract.
_NOTHING_PINNED = frozenset({ConsentState.NONE, ConsentState.INCOMPLETE})


def _unsettled_slot(slot: SlotState) -> Uncertainty:
    """Name why there is no requested slot: because none was asked for, or because we failed."""
    if slot.consent is ConsentState.CONFLICTED:
        return Uncertainty.AMBIGUOUS_CONSENT
    if slot.consent is ConsentState.MENTIONED_ONLY:
        return Uncertainty.UNVERIFIED_CONSENT
    if slot.consent is ConsentState.DEALER_PROPOSED:
        # Our own offer is outstanding. Somebody has to chase the customer; that is a human task.
        return Uncertainty.SLOT_UNDETERMINED
    if slot.consent in _SETTLED_WITHOUT_SLOT:
        return Uncertainty.SLOT_NOT_YET_REQUESTED
    if slot.consent in _NOTHING_PINNED and not slot.temporal_named:
        return Uncertainty.SLOT_NOT_YET_REQUESTED
    # Scheduling was asked for, a time was put in play, and none of it survived into a slot.
    # That is our failure to resolve the request, not a fact about the request.
    return Uncertainty.SLOT_UNDETERMINED


def booking_reason(ticket: Ticket, plan: BookingPlan, write_unknown: bool, notes: list[str]) -> str:
    """One code for the advisor's next step: what was stored, or why nothing was reserved."""
    if write_unknown or ticket.booking.ticket_id is None:
        return "write_unconfirmed"  # reconcile first: the write may have committed
    if ticket.booking.status == "booked":
        return "reserved"
    if ticket.booking.status == "not_needed":
        return "open_ticket"
    if plan.reason == IDENTITY_HOLD or any("identity unresolved" in note for note in notes):
        return "identity_unverified"
    if plan.may_reserve:
        return "availability_unverified" if "availability unverified" in notes else "slot_unavailable"
    if plan.reason == "requested date has passed":
        return "date_passed"
    return "time_missing" if plan.requested is None else "consent_missing"


def should_abstain(reasons: frozenset[str]) -> bool:
    """Abstain only for uncertainty a human has to resolve before the case is safe."""
    return bool(reasons & ACTION_CRITICAL)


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
