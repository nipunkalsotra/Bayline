from datetime import date

from agent.contracts import Escalation
from agent.extraction.conversation import resolve_slot
from agent.extraction.evidence import Authority
from agent.semantic_fusion import (
    FIELDS,
    FusionReading,
    booking_agreement,
    ground_fusion,
    reconcile_schedule,
    reconcile_urgency,
)
from tests.conftest import conversation


def reading(c, field, **kw):
    payload = dict(
        intent=None,
        issue_category=None,
        mood=None,
        escalation=None,
        sales_interest=None,
        urgency=None,
        requested_slot=None,
        consent="unclear",
        refs={k: [] for k in FIELDS},
    )
    payload["refs"][field] = list(range(len(c.clauses)))
    payload.update(kw)
    return FusionReading.model_validate(payload)


def test_fabricated_date_cannot_authorize():
    c = conversation(["Please book service Thursday morning."])
    g = ground_fusion(
        reading(
            c, "schedule", consent="confirmed", requested_slot={"date": "2027-02-04", "window": "morning"}
        ),
        c,
    )
    assert "schedule" in g.rejected
    assert not booking_agreement(resolve_slot(c), g)


def test_deferred_consent_stays_non_authorizing():
    c = conversation(
        [{"sender": "dealer", "text": "Thursday morning is available."}, {"text": "I will confirm later."}]
    )
    g = ground_fusion(
        reading(
            c, "schedule", consent="confirmed", requested_slot={"date": "2027-01-14", "window": "morning"}
        ),
        c,
    )
    s, _ = reconcile_schedule(resolve_slot(c), g, c)
    assert not s.authorised
    assert not booking_agreement(s, g)


def test_explicit_authority_and_verified_slot_agree():
    c = conversation(["Please book my service for Thursday morning."])
    g = ground_fusion(
        reading(
            c, "schedule", consent="confirmed", requested_slot={"date": "2027-01-14", "window": "morning"}
        ),
        c,
    )
    s = resolve_slot(c)
    assert s.authorised
    assert booking_agreement(s, g)


def test_urgency_cannot_downgrade_escalation_or_deadline():
    c = conversation(["I need help tomorrow."])
    g = ground_fusion(reading(c, "urgency", urgency="low"), c)
    assert reconcile_urgency("high", date(2027, 1, 14), Escalation(), g, c) == "high"
    assert reconcile_urgency("low", None, Escalation(escalate=True, reason="safety_risk"), g, c) == "high"


def gated(texts, slot=None, consent="confirmed"):
    slot = slot or {"date": "2027-01-15", "window": "evening"}
    c = conversation(texts)
    g = ground_fusion(reading(c, "schedule", consent=consent, requested_slot=slot), c)
    return reconcile_schedule(resolve_slot(c), g, c)[0]


def test_final_turn_agreement_authorizes_split_date_and_window():
    # Rules alone cannot join the day, the window and the request across clauses.
    texts = ["Brake pads are squeaking.", "Parso shaam ko gaadi laaunga, slot book karna."]
    assert not resolve_slot(conversation(texts)).authorised
    s = gated(texts)
    assert s.authorised and (s.date, s.window) == (date(2027, 1, 15), "evening")
    assert (
        s.date_source.clause.authority is Authority.CUSTOMER
        and s.window_source.clause.authority is Authority.CUSTOMER
    )


def test_model_confirmation_alone_cannot_authorize():
    texts = ["Brake pads are squeaking.", "Parso shaam ko gaadi laaunga, slot book karna."]
    assert not gated(texts, consent="conditional").authorised
    # The window only appears in the dealer's offer, so the customer's final words do not pin it.
    assert not gated(
        [
            {"sender": "dealer", "text": "We have Friday evening."},
            {"text": "Friday ko aa jaunga, book kar do."},
        ]
    ).authorised
    # The day is in an earlier message; the final message alone must carry the whole slot.
    assert not gated(["Parso ka plan hai.", "Shaam ko slot book karna."]).authorised


def test_final_turn_vetoes_hold_even_when_model_says_confirmed():
    for texts in (
        ["Parso shaam ko gaadi laaunga, slot book karna, par pehle wife se confirm karunga."],
        ["Book a slot for Friday evening, but I'll check with my boss and let you know."],
        ["शुक्रवार शाम का स्लॉट बुक कर दीजिए, मैं पक्का करके बता दूंगा।"],
        ["Agar pickup free hai to Friday evening book kar do."],
        ["Friday evening wali booking cancel kar do."],
    ):
        assert not gated(texts).authorised, texts


def test_final_turn_selection_among_offers_authorizes_only_the_chosen_slot():
    s = gated(
        [
            {"text": "Service karani hai, Thursday morning chalega?"},
            {"sender": "dealer", "text": "Thursday is full. Friday evening or Saturday morning are open."},
            {"text": "Thursday nahi ho payega. Friday evening final kar do."},
        ]
    )
    assert s.authorised and (s.date, s.window) == (date(2027, 1, 15), "evening")
    # A model reading that disagrees with the customer's final words is not promoted.
    assert not gated(
        ["Brake pads are squeaking.", "Parso shaam ko gaadi laaunga, slot book karna."],
        slot={"date": "2027-01-15", "window": "morning"},
    ).authorised
