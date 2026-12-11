"""Experimental semantic fusion. Source checks are not proof of meaning.
Only the original state machine can authorize a reservation."""
from dataclasses import replace
from datetime import date

from pydantic import Field

from agent.contracts import Slot, Urgency
from agent.extraction.conversation import ConsentState, SlotSource
from agent.extraction.dates import bare_numbers_allowed, date_hits, window_hits
from agent.extraction.evidence import Authority, Origin, Temporal
from agent.llm import Grounded
from agent.semantic_context import FIELDS as C_FIELDS, Refs, SemanticContext, SYSTEM, ground_context, prompt

FIELDS = C_FIELDS | {"urgency", "schedule"}
SYSTEM_D = SYSTEM + """
Also resolve urgency (high: today/tomorrow, stranded, or escalation; medium: 2-6 days or this week; low: no pressure or distant request). Cite actual pressure or deadline. Mood is the customer's current sentiment, not simply the existence of a fault. For issue category, distinguish routine maintenance, active fault, repaired past fault and pure logistics. For requested_slot, return the current customer-selected date and window, including a concrete request with deferred confirmation, not an unaccepted dealer proposal or rejected option. Resolve relative dates using now. Cite actual date, window and customer selection in schedule refs, including later refusal or withdrawal when present. Null if incomplete. Distinguish a direct request or explicit acceptance of a unique offered slot (confirmed) from asking whether a slot exists (unclear), an unmet condition or promise to decide later (conditional), and an actual cancellation (withdrawn). A polite closing, historical hesitation, or uncertainty about an unrelated issue is not a booking deferral. Resolve the final operative decision, not every scheduling phrase equally. Cite the actual acceptance or withdrawal as well as the selected date and window. Consent and dates are interpretations only, not authority to write."""


class FusionRefs(Refs):
    urgency: list[int] = Field(max_length=4)
    schedule: list[int] = Field(max_length=6)


class FusionReading(SemanticContext):
    urgency: Urgency | None
    requested_slot: Slot | None
    refs: FusionRefs


def checked_refs(conversation, ids):
    if conversation.ambiguous_ids or not ids or len(ids) != len(set(ids)):
        return []
    if any(i < 0 or i >= len(conversation.clauses) for i in ids):
        return []
    clauses = [conversation.clauses[i] for i in ids]
    if any(c.injected or c.authority is Authority.FORWARDED for c in clauses):
        return []
    if not any(c.operative and c.temporal is Temporal.CURRENT for c in clauses):
        return []
    return clauses


def verified_slot(reading, conversation, clauses):
    if reading.requested_slot is None or not clauses:
        return None
    try:
        day = date.fromisoformat(reading.requested_slot.date)
    except ValueError:
        return None
    if day < conversation.today:
        return None
    dates, windows = [], []
    for c in clauses:
        if c.temporal is not Temporal.CURRENT:
            continue
        spans = conversation.spans[c.message_id]
        wh = window_hits(c, spans)
        for h in date_hits(c, spans, conversation.today, allow_bare=bare_numbers_allowed(c.text) or bool(wh), include_today_weekday=True):
            if not h.negated and not h.historical:
                dates.append((h.value, SlotSource(c, h.start, h.end)))
        for h in wh:
            if not h.negated:
                windows.append((h.value, SlotSource(c, h.start, h.end)))
    if {v for v, _ in dates} != {day} or {v for v, _ in windows} != {reading.requested_slot.window}:
        return None
    return day, reading.requested_slot.window, dates[-1][1], windows[-1][1]


def ground_fusion(reading, conversation):
    base = ground_context(reading, conversation)
    fields, evidence, rejected = dict(base.fields), dict(base.evidence), list(base.rejected)
    for name, value, refs in (("urgency", reading.urgency, reading.refs.urgency), ("schedule", reading.consent, reading.refs.schedule)):
        clauses = checked_refs(conversation, refs)
        if not clauses:
            if value is not None and (name == "urgency" or reading.requested_slot is not None):
                rejected.append(name)
            continue
        if value is None:
            continue
        c = max((c for c in clauses if c.operative and c.temporal is Temporal.CURRENT), key=lambda c: (c.position, c.index))
        if name == "schedule":
            verified = verified_slot(reading, conversation, clauses)
            if reading.requested_slot is not None and verified is None:
                rejected.append(name)
            fields[name] = (value, verified, tuple(clauses))
        else:
            fields[name] = value
        evidence[name] = conversation.evidence(name, value, c, origin=Origin.MODEL, reason="Semantic interpretation with independently verified source.")
    return Grounded(fields, evidence, tuple(dict.fromkeys(rejected)), context=reading.model_dump(mode="json"))


def reconcile_schedule(slot, grounded, conversation):
    data = grounded.value("schedule")
    if data is None:
        return slot, False
    consent, verified, clauses = data
    source = grounded.evidence["schedule"].clause
    latest = max(conversation.customer_clauses, key=lambda c: (c.position, c.index))
    if consent in ("conditional", "withdrawn") and slot.authorised and slot.consent_source is not None:
        if (source.position, source.index) >= (slot.consent_source.position, slot.consent_source.index) and source.position == latest.position:
            return replace(slot, consent=ConsentState.CANCELLED if consent == "withdrawn" else ConsentState.DEFERRED), True
    if slot.complete or verified is None or consent not in ("confirmed", "conditional"):
        return slot, False
    if slot.consent in (ConsentState.CANCELLED, ConsentState.REJECTED, ConsentState.CONFLICTED, ConsentState.DEALER_PROPOSED) or slot.enquiry_only or slot.live_options > 1:
        return slot, False
    day, window, ds, ws = verified
    if day in slot.rejected or (day, window) in slot.unavailable:
        return slot, False
    if source.position != latest.position or max(ds.clause.position, ws.clause.position) > source.position:
        return slot, False
    # Recovered slots are informational only. Never promote consent.
    return replace(slot, date=day, window=window, candidate_date=day, date_source=ds, window_source=ws, consent=ConsentState.DEFERRED, consent_source=source, temporal_named=True), True


def booking_agreement(slot, grounded):
    data = grounded.value("schedule")
    if not slot.authorised or slot.enquiry_only or slot.live_options > 1 or not data or slot.consent_source is None:
        return False
    consent, verified, clauses = data
    return bool(consent == "confirmed" and verified and verified[:2] == (slot.date, slot.window) and slot.consent_source.operative and slot.consent_source in clauses and slot.date not in slot.rejected and (slot.date, slot.window) not in slot.unavailable)


def reconcile_urgency(rule, deadline_date, escalation, grounded, conversation):
    if escalation.escalate:
        return "high"
    if deadline_date is not None and deadline_date >= conversation.today:
        return rule
    return grounded.value("urgency") or rule


async def propose(adapter, conversation, usage, deadline):
    reading = await adapter.infer(prompt(conversation), usage, deadline, system_prompt=SYSTEM_D, schema=FusionReading.model_json_schema(), contract=FusionReading)
    return None if reading is None else ground_fusion(reading, conversation)
