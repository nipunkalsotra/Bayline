from datetime import date
from agent.contracts import Escalation
from agent.extraction.conversation import resolve_slot
from agent.semantic_fusion import FIELDS, FusionReading, ground_fusion, booking_agreement, reconcile_schedule, reconcile_urgency
from tests.conftest import conversation


def reading(c, field, **kw):
    payload = dict(intent=None, issue_category=None, mood=None, escalation=None, sales_interest=None, urgency=None, requested_slot=None, consent="unclear", refs={k: [] for k in FIELDS})
    payload["refs"][field] = list(range(len(c.clauses)))
    payload.update(kw)
    return FusionReading.model_validate(payload)


def test_fabricated_date_cannot_authorize():
    c = conversation(["Please book service Thursday morning."])
    g = ground_fusion(reading(c, "schedule", consent="confirmed", requested_slot={"date":"2027-02-04","window":"morning"}), c)
    assert "schedule" in g.rejected
    assert not booking_agreement(resolve_slot(c), g)


def test_deferred_consent_stays_non_authorizing():
    c = conversation([{"sender":"dealer","text":"Thursday morning is available."},{"text":"I will confirm later."}])
    g = ground_fusion(reading(c, "schedule", consent="confirmed", requested_slot={"date":"2027-01-14","window":"morning"}), c)
    s, _ = reconcile_schedule(resolve_slot(c), g, c)
    assert not s.authorised
    assert not booking_agreement(s,g)


def test_explicit_authority_and_verified_slot_agree():
    c = conversation(["Please book my service for Thursday morning."])
    g = ground_fusion(reading(c, "schedule", consent="confirmed", requested_slot={"date":"2027-01-14","window":"morning"}), c)
    s = resolve_slot(c)
    assert s.authorised
    assert booking_agreement(s,g)


def test_urgency_cannot_downgrade_escalation_or_deadline():
    c = conversation(["I need help tomorrow."])
    g = ground_fusion(reading(c,"urgency",urgency="low"),c)
    assert reconcile_urgency("high",date(2027,1,14),Escalation(),g,c) == "high"
    assert reconcile_urgency("low",None,Escalation(escalate=True,reason="safety_risk"),g,c) == "high"
