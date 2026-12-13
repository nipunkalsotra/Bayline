"""One processing engine: read the thread, resolve fields, decide, write exactly one ticket."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from time import monotonic

import httpx

from agent.contracts import Booking, Escalation, SalesLead, Slot, Thread, Ticket, Usage
from agent.deadline import Deadline
from agent.extraction import evidence as ev
from agent.extraction import fields as rules
from agent.extraction import identity as ident
from agent.extraction.conversation import ConsentState, SlotState, resolve_slot
from agent.extraction.dates import bare_numbers_allowed, date_hits, window_hits
from agent.extraction.evidence import Clause, Conversation, Evidence, Strength, Temporal
from agent.llm import Grounded, ModelAdapter, ModelAttempt, ModelUsage
from agent.policy import (
    IDENTITY_HOLD,
    Uncertainty,
    assess,
    booking_reason,
    plan_booking,
    should_abstain,
    ticket_summary,
    write_payload,
)
from agent.settings import Settings
from agent.tools import SlotFull, ToolClient, ToolTrace, ToolUnavailable, idempotency_key

MAX_LOOKUPS = 3
MIN_SEMANTIC_TEXT = 12


@dataclass
class _ThreadGate:
    """Serialises concurrent requests for one thread; repeat calls rely on the server's key."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    waiters: int = 0
    receipt: dict | None = None
    acknowledged_escalation: bool | None = None


_gates: dict[str, _ThreadGate] = {}


@dataclass
class RunTrace:
    """Cockpit-facing diagnostics; deliberately kept out of the grader ticket."""

    thread_id: str
    tools: ToolTrace = field(default_factory=ToolTrace)
    model_failures: list[str] = field(default_factory=list)
    model_attempts: list[ModelAttempt] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    stages_ms: dict[str, int] = field(default_factory=dict)
    model_usage_available: bool = True
    slot: SlotState | None = None
    confirmed_slot: Slot | None = None
    checked_slot_id: str | None = None
    customer_name: str | None = None
    identity: ident.IdentityState | None = None
    booking_reason: str | None = None
    uncertainty: frozenset[str] = frozenset()
    model_questions: frozenset[str] = frozenset()
    model_accepted: tuple[str, ...] = ()
    model_rejected: tuple[str, ...] = ()
    semantic_context: dict | None = None
    model_route_reason: str | None = None
    evidence: tuple[Evidence, ...] = ()

    @contextmanager
    def stage(self, name: str, on_stage: Callable[[str], None] | None) -> Iterator[None]:
        if on_stage is not None:
            on_stage(name)
        started = monotonic()
        try:
            yield
        finally:
            ms = round((monotonic() - started) * 1000)
            self.stages_ms[name] = self.stages_ms.get(name, 0) + ms


async def process_thread(
    thread: Thread,
    client: httpx.AsyncClient,
    settings: Settings,
    adapter: ModelAdapter,
    *,
    workspace_id: str | None = None,
    on_stage: Callable[[str], None] | None = None,
) -> tuple[Ticket, RunTrace]:
    deadline = Deadline(settings.request_budget_s, settings.write_reserve_s)
    trace = RunTrace(thread_id=thread.thread_id)
    tools = ToolClient(client, settings, deadline, trace.tools)
    usage = ModelUsage()
    adaptive = settings.llm_routing == "semantic_e"
    fusion = settings.llm_routing in {"semantic_d", "semantic_e"}

    with trace.stage("extraction", on_stage):
        conversation = ev.build(thread.thread_id, thread.now, thread.messages)
        slot = resolve_slot(conversation)
        trace.slot = slot
        escalation, escalation_evidence = rules.resolve_escalation(conversation)
        intent, intent_clause, intent_doubt = rules.resolve_intent(
            conversation, slot, escalation, _escalation_clause(escalation_evidence)
        )
        mood = rules.resolve_mood(conversation, escalation)
        issue = rules.resolve_issue_category(conversation, intent, scheduled=slot.candidate_date is not None)
        lead = rules.resolve_sales_lead(conversation)
        questions = _unresolved(conversation, slot, intent, issue, lead, intent_doubt)
        contextual = settings.llm_routing in {"contextual", "semantic_first"}
        intent_candidates = rules._intent_candidates(conversation, slot) if contextual or adaptive else []
        if contextual:
            questions = _contextual_questions(
                conversation,
                slot,
                intent_candidates,
                questions,
                intent_source=intent_clause,
                semantic_first=settings.llm_routing == "semantic_first",
            )
        if settings.llm_routing == "always" and conversation.customer_clauses:
            questions = questions | {"intent", "issue_category", "sales_lead"}
        if adaptive:
            from agent.adaptive_fusion import route

            questions, trace.model_route_reason = route(conversation, slot, intent, issue, lead, mood, escalation, questions, intent_candidates)
        elif fusion and conversation.customer_clauses:
            from agent.semantic_fusion import FIELDS as FUSION_FIELDS

            questions = FUSION_FIELDS
        elif settings.llm_routing == "semantic_c" and conversation.customer_clauses:
            from agent.semantic_context import FIELDS

            questions = FIELDS
        trace.model_questions = questions

    rule_intent = intent
    grounded: Grounded | None = None
    if adapter.enabled and questions:
        with trace.stage("model", on_stage):
            grounded = await adapter.propose(conversation, questions, usage, deadline)
        trace.model_failures = usage.failures
        trace.model_attempts = usage.attempts
        trace.model_usage_available = usage.calls == usage.reported_calls

    semantic_doubt: set[str] = set(intent_doubt) | set(lead.uncertainty)
    if conversation.ambiguous_ids:
        semantic_doubt.add(Uncertainty.AMBIGUOUS_MESSAGE_IDS)
    if grounded is not None:
        with trace.stage("extraction", on_stage):
            # C keeps the independent rule booking plan; semantic intent can
            # describe a different primary goal without authorizing a reservation.
            eligible = questions if settings.llm_routing in {"semantic_c", "semantic_d", "semantic_e"} or not slot.authorised else questions - {"intent"}
            if (
                contextual
                and (source := grounded.evidence.get("intent")) is not None
                and any(
                    choice.intent != grounded.value("intent")
                    and choice.strength is Strength.STRONG
                    and (choice.clause.position, choice.clause.index)
                    > (source.clause.position, source.clause.index)
                    and rules._is_explicit_request(conversation, choice.clause)
                    for choice in intent_candidates
                )
            ):
                eligible -= {"intent"}
            if adaptive:
                eligible = eligible - {"mood"}
            intent, issue, mood, escalation, lead, accepted = _reconcile(
                grounded,
                eligible,
                conversation,
                intent,
                issue,
                mood,
                escalation,
                lead,
            )
            if fusion:
                from agent.semantic_fusion import reconcile_schedule

                proposed_mood = grounded.value("mood")
                if adaptive:
                    from agent.adaptive_fusion import select_mood

                    revised_mood = select_mood(conversation, escalation, grounded)
                    if revised_mood != mood:
                        accepted = tuple(dict.fromkeys((*accepted, "mood")))
                    mood = revised_mood
                elif escalation.reason in {"angry", "legal_threat"}:
                    mood = "angry"
                elif proposed_mood is not None and proposed_mood != mood:
                    mood = proposed_mood
                    accepted = tuple(dict.fromkeys((*accepted, "mood")))
                slot, changed = reconcile_schedule(slot, grounded, conversation)
                if changed:
                    accepted = (*accepted, "schedule")
                    trace.slot = slot
            trace.semantic_context = grounded.context
            trace.model_accepted = accepted
            trace.model_rejected = grounded.rejected
            if grounded.rejected:
                semantic_doubt.add(Uncertainty.UNSUPPORTED_PROPOSAL)
    elif adapter.enabled and questions:
        semantic_doubt.add(Uncertainty.UNSUPPORTED_PROPOSAL)

    with trace.stage("extraction", on_stage):
        identity_evidence = ident.collect_evidence(
            conversation,
            preferred_clauses=tuple(
                source.clause
                for source in (slot.date_source, slot.window_source)
                if source is not None and source.clause.operative
            ),
        )
    if identity_evidence.phones or identity_evidence.written_regs or identity_evidence.names:
        with trace.stage("customer_lookup", on_stage):
            record, conflict, identity = await _lookup_identity(tools, identity_evidence, trace)
    else:
        unread = identity_evidence.unparsed_claim
        record, conflict = None, False
        identity = ident.IdentityState.UNRESOLVED if unread else ident.IdentityState.UNREGISTERED
    trace.identity = identity

    with trace.stage("extraction", on_stage):
        trace.customer_name = (record or {}).get("name")
        vehicle, ambiguous_vehicle = ident.resolve_vehicle(record, identity_evidence)
        deadline_date = _deadline_date(intent, slot, conversation)
        urgency = rules.resolve_urgency(conversation, escalation, deadline_date)
        # Semantic interpretation cannot supply the intent used to authorize a reservation.
        booking_intent = rule_intent
        if fusion and grounded is not None:
            from agent.semantic_fusion import booking_agreement, reconcile_urgency

            if adaptive:
                from agent.adaptive_fusion import select_urgency

                revised = select_urgency(urgency, deadline_date, escalation, grounded, conversation, intent)
            else:
                revised = reconcile_urgency(urgency, deadline_date, escalation, grounded, conversation)
            if revised != urgency:
                trace.model_accepted = (*trace.model_accepted, "urgency")
                urgency = revised
            if intent in rules.BOOKING_INTENTS and rule_intent not in rules.BOOKING_INTENTS and rule_intent != "cancel":
                if booking_agreement(slot, grounded, conversation) or not slot.authorised:
                    booking_intent = intent
            elif intent not in rules.BOOKING_INTENTS and not slot.authorised and rule_intent != "complaint":
                booking_intent = intent
        if booking_intent == "complaint" and rules.explicit_booking_in_complaint(conversation, slot):
            booking_intent = "service_booking"
        unverified_move = (rule_intent == "reschedule" or booking_intent == "reschedule") and slot.external_appointment and record is None
        if unverified_move:
            semantic_doubt.add(Uncertainty.CONFLICTING_IDENTITY)
        plan = plan_booking(
            booking_intent,
            slot,
            time_in_play=slot.temporal_named or _mentions_time(conversation),
            identity_conflict=(
                conflict
                or not identity.settled
                or conversation.ambiguous_ids
                or unverified_move
                or (
                    slot.required_registration is not None
                    and (record is None or vehicle.reg_number != slot.required_registration)
                )
            ),
        )

    if plan.may_reserve:
        with trace.stage("slot_availability", on_stage):
            slot_id, status = await _reserve(tools, plan, trace)
    else:
        slot_id, status = None, plan.status
    if plan.reason == IDENTITY_HOLD:
        semantic_doubt.add(Uncertainty.UNRESOLVED_IDENTITY)
    # Write boundary: whatever any earlier stage decided, inventory is only reserved for a customer
    # the lookups settled. Consent, availability or a model proposal cannot stand in for that.
    if slot_id is not None and not identity.settled:
        trace.notes.append("reservation withheld at write: customer identity unresolved")
        slot_id, status = None, "awaiting_customer"
        semantic_doubt.add(Uncertainty.UNRESOLVED_IDENTITY)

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
        sales_lead=lead.lead,
        injection_detected=ev.injection_detected(conversation),
        needs_human=False,
        usage=Usage(
            llm_calls=usage.calls,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
        ),
    )
    summary = ticket_summary(intent, vehicle, issue, plan, urgency, escalation.escalate)
    tool_thread_id = thread.thread_id
    if workspace_id is not None:
        tool_thread_id = f"workspace-{idempotency_key(f'{workspace_id}:{thread.thread_id}')}"
    with trace.stage("create_ticket", on_stage):
        try:
            async with asyncio.timeout(max(0, deadline.remaining())):
                receipt, unknown, acknowledged_escalation = await _write_ticket(
                    tools, tool_thread_id, ticket, summary, slot_id, trace
                )
        except TimeoutError:
            trace.notes.append("final write deadline elapsed")
            receipt, unknown, acknowledged_escalation = None, True, None
    if receipt is not None and acknowledged_escalation is not escalation.escalate:
        semantic_doubt.add(Uncertainty.ESCALATION_NOT_VERIFIED)
        trace.notes.append(
            "replayed receipt omits the stored escalation flag"
            if acknowledged_escalation is None
            else "existing ticket has a different escalation flag"
        )
    if _apply_receipt(ticket, receipt, status, trace.checked_slot_id):
        unknown = True
        trace.notes.append("existing receipt belongs to a different request")
    if ticket.booking.slot_id is not None:
        trace.confirmed_slot = plan.requested
    trace.booking_reason = booking_reason(ticket, plan, unknown, trace.notes)
    trace.uncertainty = assess(
        slot,
        plan,
        identity_conflict=conflict,
        ambiguous_vehicle=ambiguous_vehicle,
        lookup_unverified=record is None and not identity.settled,
        write_unknown=unknown,
        extra=frozenset(semantic_doubt),
    )
    ticket.needs_human = should_abstain(trace.uncertainty)
    trace.evidence = _collect_evidence(
        conversation, ticket, slot, escalation_evidence, lead, intent_clause, grounded, trace.model_accepted
    )
    trace.elapsed_ms = deadline.elapsed_ms()
    return ticket, trace


def _escalation_clause(evidence: Evidence | None) -> Clause | None:
    """Where the escalation rests, so intent selection can place it in the conversation."""
    return None if evidence is None else evidence.clause


def _unresolved(
    conversation: Conversation,
    slot: SlotState,
    intent: str,
    issue: str,
    lead: rules.LeadDecision,
    intent_doubt: frozenset[str],
) -> frozenset[str]:
    """Which fields the rules left materially open, and so are worth one model call."""
    questions: set[str] = set()
    text = conversation.customer_text(include_negated=False)
    has_content = len(text) >= MIN_SEMANTIC_TEXT
    if intent == "other" and has_content:
        questions.add("intent")
    if Uncertainty.CONFLICTING_INTENTS in intent_doubt:
        questions.add("intent")
    if intent in ("service_booking", "pickup_drop") and issue == "other":
        questions.add("issue_category")
    if lead.uncertainty:
        questions.add("sales_lead")
    if any(rules._live_match(c, rules.FRUSTRATED_RE) for c in conversation.customer_clauses):
        questions.update({"mood", "escalation"})
    if slot.consent is ConsentState.CONFLICTED:
        questions.add("intent")
    transcripts = any(m.type == "voice_note_transcript" for m in conversation.customer_messages)
    if transcripts and (intent == "other" or issue == "other"):
        questions.update({"intent", "issue_category"})
    return frozenset(questions)


def _contextual_questions(
    conversation: Conversation,
    slot: SlotState,
    candidates: list[rules.IntentCandidate],
    questions: frozenset[str],
    *,
    intent_source: Clause | None,
    semantic_first: bool,
) -> frozenset[str]:
    requests = {
        candidate.intent
        for candidate in candidates
        if rules._is_explicit_request(conversation, candidate.clause)
    }
    if len(requests) > 1:
        questions |= {"intent"}
    if (
        "intent" not in questions
        and not slot.authorised
        and _later_unclassified_question(conversation, candidates, intent_source)
    ):
        questions |= {"intent"}
    if semantic_first and (
        len(conversation.customer_messages) >= 3
        or len(requests) > 1
        or any(m.type == "voice_note_transcript" for m in conversation.customer_messages)
    ):
        questions |= {"intent", "issue_category", "mood", "sales_lead"}
    return questions - {"intent"} if slot.authorised else questions


def _later_unclassified_question(
    conversation: Conversation, candidates: list[rules.IntentCandidate], origin: Clause | None
) -> bool:
    if origin is None:
        return False
    known = {item.clause for item in candidates if item.strength is Strength.STRONG}
    for clause in conversation.customer_clauses:
        if (
            clause.position > origin.position
            and clause not in known
            and len(clause.text) >= MIN_SEMANTIC_TEXT
            and clause.temporal is Temporal.CURRENT
            and not clause.negated(0, len(clause.text))
        ):
            lo, hi = conversation._enclosing_sentence(clause.message_id, clause.start, clause.end)
            if "?" in conversation.views[clause.message_id].text[lo:hi]:
                return True
    return False


# The model may read meaning. It may never remove an escalation or weaken a verified fact.
def _reconcile(
    grounded: Grounded,
    questions: frozenset[str],
    conversation: Conversation,
    intent: str,
    issue: str,
    mood: str,
    escalation: Escalation,
    lead: rules.LeadDecision,
) -> tuple[str, str, str, Escalation, rules.LeadDecision, tuple[str, ...]]:
    accepted: list[str] = []
    proposed_intent = grounded.value("intent")
    if "intent" in questions and proposed_intent and proposed_intent != intent:
        intent = proposed_intent
        issue = rules.resolve_issue_category(conversation, intent)
        accepted.append("intent")
    proposed_issue = grounded.value("issue_category")
    if (
        "issue_category" in questions
        and proposed_issue
        and proposed_issue != issue
        and _issue_allowed(intent, proposed_issue)
    ):
        issue = proposed_issue
        accepted.append("issue_category")
    proposed_mood = grounded.value("mood")
    if "mood" in questions and proposed_mood and not escalation.escalate and mood == "neutral":
        mood = proposed_mood
        accepted.append("mood")
    proposed_reason = grounded.value("escalation")
    precedence = {"none": 0, "angry": 1, "safety_risk": 2, "legal_threat": 3}
    if (
        "escalation" in questions
        and proposed_reason
        and precedence[proposed_reason] > precedence[escalation.reason]
    ):
        escalation = Escalation(escalate=True, reason=proposed_reason)
        accepted.append("escalation")
    proposed_lead = grounded.value("sales_lead")
    if "sales_lead" in questions and proposed_lead is not None:
        is_lead, interest = proposed_lead
        strong = any(item.strength is Strength.STRONG for item in lead.evidence)
        if is_lead and interest != lead.lead.interest:
            source = grounded.evidence["sales_lead"]
            lead = rules.LeadDecision(
                SalesLead(is_lead=True, interest=interest, evidence=[source.quote]),
                (source,),
                frozenset(),
            )
            accepted.append("sales_lead")
        elif not is_lead and lead.lead.is_lead and not strong:
            lead = rules.LeadDecision(SalesLead(), (), frozenset())
            accepted.append("sales_lead")
    return intent, issue, mood, escalation, lead, tuple(accepted)


def _issue_allowed(intent: str, issue: str) -> bool:
    """Keep the schema's documented defaults for non-fault threads whatever the model says."""
    if intent in ("insurance_renewal", "payment_query", "status_query", "other"):
        return issue == "none"
    if intent in ("reschedule", "cancel"):
        return issue != "periodic_service"
    return True


def _mentions_time(conversation: Conversation) -> bool:
    """Any day or window in the customer's own words, whatever its tense, condition or polarity."""
    for clause in conversation.customer_clauses:
        spans = conversation.spans[clause.message_id]
        if window_hits(clause, spans):
            return True
        bare = bare_numbers_allowed(clause.text)
        if date_hits(clause, spans, conversation.today, allow_bare=bare, include_today_weekday=True):
            return True
    return False


def _deadline_date(intent: str, slot: SlotState, conversation: Conversation):
    if intent in rules.BOOKING_INTENTS and slot.candidate_date is not None:
        if slot.candidate_date < conversation.today:
            return None  # a day already gone sets no deadline
        return slot.candidate_date
    if intent in ("cancel", "other"):
        return None
    return rules.resolve_deadline(conversation)


async def _lookup_identity(
    tools: ToolClient, evidence: ident.IdentityEvidence, trace: RunTrace
) -> tuple[dict | None, bool, ident.IdentityState]:
    """Phone, then an explicit registration, then a unique verified name. Bounded to three calls."""
    queries: list[dict[str, str]] = [{"phone": p} for p in evidence.phones[:1]]
    queries += [{"reg_number": r} for r in reversed(evidence.written_regs)]
    if not evidence.written_regs and len(evidence.spoken_regs) == 1:
        queries += [{"reg_number": evidence.spoken_regs[0]}]
    queries += [{"phone": p} for p in evidence.phones[1:MAX_LOOKUPS]]
    names = list(dict.fromkeys(evidence.names))
    queries += [{"name": n} for n in names[:2]]
    queries = queries[:MAX_LOOKUPS]
    records: list[dict] = []
    failed = ambiguous_name = named_on_file = False
    unknown_names: list[str] = []
    for query in queries:
        try:
            record = await tools.customer_lookup(**query)
        except ToolUnavailable as exc:
            failed = True
            trace.notes.append(f"lookup unavailable: {type(exc).__name__}")
            continue
        if record is None:
            continue
        if "matches" in record:
            matches = record["matches"]
            named_on_file = named_on_file or bool(ident.whole_name_matches(matches, query["name"]))
            record, ambiguous = ident.resolve_name(matches, query["name"], evidence)
            ambiguous_name = ambiguous_name or ambiguous
            if record is None:
                if not matches and ident.FULL_NAME_RE.fullmatch(query["name"]):
                    unknown_names.append(query["name"])
                continue
        records.append(record)
        # An explicit registration is the only evidence that can contradict a matched phone.
        if records and "reg_number" not in query and not evidence.written_regs:
            break
        if len(records) > 1:
            break
    canonical, conflict = ident.reconcile(records, evidence)
    if conflict:
        trace.notes.append("identity evidence conflicts between lookups")
    asked = {q["name"] for q in queries if "name" in q}
    unasked_name = any(name not in asked for name in names)
    if canonical is None and unknown_names:
        # A full name nobody carries may still be an existing customer written differently: a
        # reversed name or a typo in one word. Each word is looked up on its own.
        name = unknown_names[0]
        for word in name.split():
            try:
                found = await tools.customer_lookup(name=word)
            except ToolUnavailable as exc:
                failed = True
                trace.notes.append(f"lookup unavailable: {type(exc).__name__}")
                break
            matches = found.get("matches", []) if found else []
            # A reversed name or a typo in one word still points at the existing record, and a full
            # page may hide it beyond the directory's cap: either way the customer may be on file.
            if any(ident.close_name(str(m.get("name", "")), name) for m in matches) or (
                len(matches) >= ident.NAME_MATCH_CAP
            ):
                named_on_file = True
                break
    if canonical is not None:
        # Any unanswered lookup could have named a different customer for the same evidence.
        unresolved = conflict or failed
        state = ident.IdentityState.UNRESOLVED if unresolved else ident.IdentityState.VERIFIED
    elif conflict or failed or ambiguous_name or unasked_name or named_on_file or evidence.unparsed_claim:
        # An identity claim we could not resolve: a name already on file, conflicting records, an
        # unanswered lookup, or a name we could not read. The contract's null customer_id is for a
        # customer who cannot be identified, not for one who may be somebody on file.
        if ambiguous_name or named_on_file:
            trace.notes.append("stated name matches existing customers without a unique match")
        elif evidence.unparsed_claim:
            trace.notes.append("the customer stated a name that could not be read")
        state = ident.IdentityState.UNRESOLVED
    else:
        # No identity claim conflicts with a new customer: the ticket carries customer_id null.
        state = ident.IdentityState.UNREGISTERED
    return canonical, conflict, state


async def _reserve(tools: ToolClient, plan, trace: RunTrace) -> tuple[str | None, str]:
    if not plan.may_reserve or plan.requested is None:
        return None, plan.status
    try:
        slot = await tools.slot_availability(plan.requested.date, plan.requested.window)
    except ToolUnavailable:
        trace.notes.append("availability unverified")
        return None, "awaiting_customer"
    if slot is not None:
        trace.checked_slot_id = slot.get("slot_id")
    if slot is None or not slot.get("available"):
        trace.notes.append("requested slot not available")
        return None, "awaiting_customer"
    return slot["slot_id"], "booked"


async def _write_ticket(
    tools: ToolClient,
    thread_id: str,
    ticket: Ticket,
    summary: str,
    slot_id: str | None,
    trace: RunTrace,
) -> tuple[dict | None, bool, bool | None]:
    """Exactly one ticket per thread: one in-process gate, one frozen body, one idempotency key."""
    gate = _gates.setdefault(thread_id, _ThreadGate())
    gate.waiters += 1
    try:
        async with gate.lock:
            if gate.receipt is not None:
                trace.notes.append("receipt reused for a concurrent request")
                return gate.receipt, False, gate.acknowledged_escalation
            key = idempotency_key(thread_id)
            payload = {**write_payload(ticket, summary, slot_id), "thread_id": thread_id}
            try:
                receipt = await tools.create_ticket(payload, key)
            except SlotFull:
                trace.notes.append("slot_full: falling back to an open ticket")
                try:
                    receipt = await tools.create_ticket({**payload, "slot_id": None}, key)
                except (SlotFull, ToolUnavailable):
                    return None, True, None
            except ToolUnavailable:
                trace.notes.append("write outcome unknown after retries")
                return None, True, None
            gate.receipt = receipt
            # A replay only confirms the original receipt. It omits escalation
            # and may belong to an earlier request with a different write body.
            if not receipt.get("idempotent_replay"):
                gate.acknowledged_escalation = payload["escalate"]
            return receipt, False, gate.acknowledged_escalation
    finally:
        gate.waiters -= 1
        if gate.waiters == 0:
            _gates.pop(thread_id, None)


def _apply_receipt(ticket: Ticket, receipt: dict | None, status: str, checked_slot_id: str | None) -> bool:
    """The receipt is the only authority for a confirmed booking."""
    confirmed = (receipt or {}).get("slot_id")
    # Idempotency can return a previous request's real receipt. Compare the tool's known
    # slot against the currently requested pair before presenting it as confirmed.
    mismatch = bool(confirmed and confirmed != checked_slot_id)
    if mismatch:
        confirmed = None
    unconfirmed = "awaiting_customer" if mismatch or status != "not_needed" else "not_needed"
    ticket.booking = Booking(
        status="booked" if confirmed else unconfirmed,
        slot_id=confirmed,
        ticket_id=(receipt or {}).get("ticket_id"),
    )
    return mismatch


def _collect_evidence(
    conversation: Conversation,
    ticket: Ticket,
    slot: SlotState,
    escalation_evidence: Evidence | None,
    lead: rules.LeadDecision,
    intent_clause,
    grounded: Grounded | None,
    accepted: tuple[str, ...],
) -> tuple[Evidence, ...]:
    """The verified trail the cockpit renders; built from the same clauses the rules used."""
    items: list[Evidence] = []
    if ticket.requested_slot is not None:
        date_source, window_source = slot.date_source, slot.window_source
        coupled = (
            date_source is not None
            and window_source is not None
            and date_source.clause is window_source.clause
        )
        fragments = (
            [(date_source.clause, None, None)]
            if coupled
            else [
                (source.clause, source.start, source.end)
                for source in (date_source, window_source)
                if source is not None
            ]
        )
        for clause, start, end in fragments:
            items.append(
                conversation.evidence(
                    "requested_slot",
                    f"{ticket.requested_slot.date} {ticket.requested_slot.window}",
                    clause,
                    start=start,
                    end=end,
                    reason=(
                        "The dealer names the accepted slot."
                        if clause.authority is ev.Authority.DEALER
                        else "The customer specifies the final requested slot."
                    ),
                )
            )
        if slot.consent_source is not None and slot.consent is ConsentState.CUSTOMER_ACCEPTED:
            items.append(
                conversation.evidence(
                    "requested_slot",
                    None,
                    slot.consent_source,
                    reason="The customer accepts this dealer offer.",
                )
            )
    if (
        ticket.escalation.escalate
        and escalation_evidence is not None
        and escalation_evidence.value == ticket.escalation.reason
    ):
        items.append(escalation_evidence)
    if grounded is not None:
        items.extend(grounded.evidence[field] for field in accepted if field != "sales_lead")
    if ticket.sales_lead.is_lead:
        items.extend(item for item in lead.evidence if item.quote in ticket.sales_lead.evidence)
    if intent_clause is not None and "intent" not in accepted:
        items.append(
            conversation.evidence(
                "intent",
                ticket.intent,
                intent_clause,
                reason="The customer's latest active request.",
            )
        )
    seen: set[tuple[str, str, int, int]] = set()
    unique: list[Evidence] = []
    for item in items:
        key = (item.field, item.clause.message_id, item.raw_start, item.raw_end)
        if item.quote and key not in seen:
            seen.add(key)
            unique.append(item)
    return tuple(unique)
