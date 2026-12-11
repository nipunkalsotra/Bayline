"""E: selective evidence fusion. No labels or dataset IDs are used."""
from dataclasses import replace
from agent.extraction import fields as rules
from agent.extraction.conversation import ConsentState
from agent.extraction.evidence import Polarity, Strength, Temporal
from agent.semantic_fusion import FIELDS, checked_refs


def route(conversation, slot, intent, issue, lead, mood, escalation, questions, candidates):
    if not conversation.customer_clauses:
        return frozenset(), "no_customer_evidence"
    if conversation.ambiguous_ids or any(c.injected for c in conversation.clauses):
        return FIELDS, "untrusted_or_ambiguous"
    if escalation.escalate or mood != "neutral":
        return FIELDS, "safety_or_sentiment"
    if questions or lead.uncertainty or lead.lead.is_lead:
        return FIELDS, "unresolved_or_sales"
    if len(conversation.messages) != 1 or len(conversation.customer_clauses) != 1:
        return FIELDS, "contextual_turns"
    c = conversation.customer_clauses[0]
    if c.message_type != "text" or c.temporal is not Temporal.CURRENT or c.polarity is not Polarity.ASSERTED:
        return FIELDS, "nonliteral_context"
    explicit = [x for x in candidates if not x.derived and x.strength is Strength.STRONG
                and x.clause == c and rules._is_explicit_request(conversation, x.clause)]
    if not explicit or {x.intent for x in candidates} != {intent} or {x.intent for x in explicit} != {intent} or intent == "other":
        return FIELDS, "uncertain_primary_request"
    if slot.temporal_named or slot.consent is not ConsentState.NONE or intent in rules.BOOKING_INTENTS or intent == "cancel":
        return FIELDS, "scheduling"
    if issue != "none":
        return FIELDS, "active_issue"
    return frozenset(), "strong_single_request"


def current_cited_conversation(grounded, field, conversation):
    if grounded.context is None:
        return None
    clauses = checked_refs(conversation, grounded.context.get("refs", {}).get(field, []))
    if not clauses:
        return None
    customer = [c for c in clauses if c.operative and c.temporal is Temporal.CURRENT]
    latest = max(conversation.customer_clauses, key=lambda c: (c.position, c.index))
    if not customer or max(c.position for c in customer) != latest.position:
        return None
    if any(c.injected and c.message_id in {x.message_id for x in customer} for c in conversation.clauses):
        return None
    return replace(conversation, clauses=tuple(customer))


def select_mood(conversation, escalation, grounded):
    baseline = rules.resolve_mood(conversation, escalation)
    proposed = grounded.value("mood")
    if escalation.escalate or baseline != "neutral" or proposed is None or proposed == baseline:
        return baseline
    source = current_cited_conversation(grounded, "mood", conversation)
    return proposed if source is not None and rules.resolve_mood(source, escalation) == proposed else baseline


def select_urgency(rule, deadline_date, escalation, grounded, conversation, intent):
    if escalation.escalate:
        return "high"
    if deadline_date is not None or intent in ("cancel", "other"):
        return rule
    proposed = grounded.value("urgency")
    if proposed is None or proposed == rule:
        return rule
    source = current_cited_conversation(grounded, "urgency", conversation)
    if source is None:
        return rule
    confirmed_deadline = rules.resolve_deadline(source)
    rank = {"low": 0, "medium": 1, "high": 2}
    if confirmed_deadline is None or rank[proposed] <= rank[rule]:
        return rule
    return proposed if rules.resolve_urgency(source, escalation, confirmed_deadline) == proposed else rule
