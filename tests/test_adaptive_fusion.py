from datetime import date
from agent.adaptive_fusion import route, select_mood, select_urgency
from agent.contracts import Escalation, SalesLead
from agent.extraction import fields as rules
from agent.extraction.conversation import SlotState, resolve_slot
from agent.extraction.evidence import Strength
from agent.semantic_fusion import FIELDS, FusionReading, ground_fusion
from tests.conftest import conversation


def reading(c, field, **kw):
    p = dict(intent=None, issue_category=None, mood=None, escalation=None,
             sales_interest=None, urgency=None, requested_slot=None, consent="unclear",
             refs={k: [] for k in FIELDS})
    p["refs"][field] = list(range(len(c.clauses)))
    p.update(kw)
    return ground_fusion(FusionReading.model_validate(p), c)


def decision(c, intent="payment_query", questions=frozenset(), slot=None):
    slot = slot if slot is not None else resolve_slot(c)
    lead = rules.LeadDecision(SalesLead(), (), frozenset())
    candidates = [rules.IntentCandidate(intent, c.customer_clauses[0], Strength.STRONG)]
    return route(c, slot, intent, "none", lead, "neutral", Escalation(), questions, candidates)


def test_fast_path_only_for_clear_single_request():
    c = conversation(["What is the outstanding invoice balance?"])
    fields, reason = decision(c, slot=SlotState())
    assert not fields
    assert reason == "strong_single_request"


def test_contextual_and_unresolved_requests_route():
    c = conversation(["What is the invoice balance?", "Can you also check the delivery?"])
    assert decision(c)[0] == FIELDS
    c = conversation(["What is the invoice balance?"])
    assert decision(c, questions=frozenset({"intent"}))[0] == FIELDS


def test_booking_is_not_fast_path():
    c = conversation(["Please book service Thursday morning."])
    assert decision(c, intent="service_booking")[0] == FIELDS


def test_unbacked_urgency_is_rejected():
    c = conversation(["Can you tell me the invoice amount?"])
    g = reading(c, "urgency", urgency="high")
    assert select_urgency("low", None, Escalation(), g, c, "payment_query") == "low"


def test_urgency_keeps_verified_deadline_and_escalation():
    c = conversation(["I need help tomorrow."])
    g = reading(c, "urgency", urgency="low")
    assert select_urgency("high", date(2027, 1, 14), Escalation(), g, c, "service_booking") == "high"
    assert select_urgency("low", None, Escalation(escalate=True, reason="safety_risk"), g, c, "other") == "high"


def test_unbacked_sentiment_does_not_override():
    c = conversation(["What is my invoice balance?"])
    g = reading(c, "mood", mood="frustrated")
    assert select_mood(c, Escalation(), g) == "neutral"


def test_strong_rule_sentiment_and_escalation_are_preserved():
    c = conversation(["I am frustrated with the delay."])
    g = reading(c, "mood", mood="positive")
    assert select_mood(c, Escalation(), g) == "frustrated"
    assert select_mood(c, Escalation(escalate=True, reason="legal_threat"), g) == "angry"
