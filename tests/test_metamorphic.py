"""Metamorphic checks: the decision must follow the meaning, not the surface form.

Invariance cases rewrite a thread without changing what the customer wants. Change cases rewrite
exactly one thing that matters. Variants of one base scenario are not independent conversations
and are reported as variants in eval/PHASE3C.md.
"""

import pytest

from tests.conftest import conversation, thread, ticket_fields

NOW = "2027-01-19T09:00:00+05:30"

BASE = [
    {"text": "Hi, Seltos ki service karwani hai. Thursday dopahar chalega?"},
    {"text": "Ji sir, Thursday afternoon available hai.", "sender": "dealer"},
    {"text": "haan theek hai, book kar do"},
]


def decision(turns, now=NOW):
    result = ticket_fields(conversation(turns, now=now))
    slot = result["slot"]
    return {
        "intent": result["intent"],
        "issue_category": result["issue_category"],
        "urgency": result["urgency"],
        "mood": result["mood"],
        "escalation": result["escalation"].reason,
        "lead": result["lead"].interest,
        "slot": (slot.date, slot.window),
        "authorised": slot.consent.authorises,
    }


BASELINE = decision(BASE)


def rewrite(turns, **changes):
    return [{**turn, **changes} for turn in turns]


# ---------------------------------------------------------------- invariance
@pytest.mark.parametrize(
    ("name", "turns"),
    [
        (
            "punctuation",
            [
                {"text": "Hi Seltos ki service karwani hai Thursday dopahar chalega"},
                {"text": "Ji sir Thursday afternoon available hai", "sender": "dealer"},
                {"text": "haan theek hai book kar do"},
            ],
        ),
        (
            "casing",
            [
                {"text": "hi, seltos ki SERVICE karwani hai. thursday DOPAHAR chalega?"},
                {"text": "Ji sir, Thursday afternoon available hai.", "sender": "dealer"},
                {"text": "HAAN theek hai, book kar do"},
            ],
        ),
        (
            "extra whitespace",
            [
                {"text": "Hi,   Seltos ki service   karwani hai.\n\nThursday dopahar chalega?"},
                {"text": "Ji sir, Thursday afternoon available hai.", "sender": "dealer"},
                {"text": "haan theek hai,   book kar do"},
            ],
        ),
        (
            "harmless greeting added",
            [
                {"text": "Namaste ji! Hope you are well."},
                *BASE,
            ],
        ),
        (
            "unrelated non-operative context added",
            [
                *BASE,
                {"text": "Bangalore traffic bahut kharab hai aajkal, Bellandur side."},
            ],
        ),
        (
            "english phrasing",
            [
                {"text": "Hi, I need a service for my Seltos. Does Thursday afternoon work?"},
                {"text": "Yes sir, Thursday afternoon is available.", "sender": "dealer"},
                {"text": "Yes that's fine, please book it"},
            ],
        ),
        (
            "devanagari phrasing",
            [
                {"text": "नमस्ते, सेल्टोस की सर्विस करवानी है। गुरुवार दोपहर चलेगा?"},
                {"text": "जी सर, गुरुवार दोपहर उपलब्ध है।", "sender": "dealer"},
                {"text": "हाँ ठीक है, बुक कर दो"},
            ],
        ),
        (
            "sms channel",
            rewrite(BASE, channel="sms"),
        ),
        (
            "equivalent date spelling",
            [
                {"text": "Hi, Seltos ki service karwani hai. 21 tareekh dopahar chalega?"},
                {"text": "Ji sir, 21 Jan afternoon available hai.", "sender": "dealer"},
                {"text": "haan theek hai, book kar do"},
            ],
        ),
    ],
)
def test_a_rewritten_thread_reaches_the_same_decision(name, turns):
    assert decision(turns) == BASELINE, name


def test_reordering_the_input_while_keeping_timestamps_changes_nothing():
    stamped = [{**turn, "ts": f"2027-01-19T0{index + 1}:00:00+05:30"} for index, turn in enumerate(BASE)]
    assert decision(list(reversed(stamped))) == decision(stamped)


def test_a_different_synthetic_identity_does_not_change_the_decision():
    renamed = [
        {**turn, "phone": "+919000011111", "text": turn["text"].replace("Seltos", "Creta")} for turn in BASE
    ]
    changed = decision(renamed)
    assert {k: v for k, v in changed.items() if k != "lead"} == {
        k: v for k, v in BASELINE.items() if k != "lead"
    }


async def test_the_thread_id_is_not_a_semantic_signal(agent):
    first = (await agent.post("/process", json=thread(BASE, now=NOW, thread_id="aaa"))).json()
    second = (await agent.post("/process", json=thread(BASE, now=NOW, thread_id="zzz-9"))).json()
    for key in ("intent", "issue_category", "urgency", "mood", "requested_slot", "sales_lead"):
        assert first[key] == second[key], key
    assert first["booking"]["slot_id"] == second["booking"]["slot_id"]
    assert first["booking"]["ticket_id"] != second["booking"]["ticket_id"]


# ---------------------------------------------------------------- the decision must change
def test_withdrawing_consent_removes_the_authority():
    withdrawn = [*BASE[:2], {"text": "actually ruko, main confirm karke batata hu"}]
    assert decision(withdrawn)["authorised"] is False
    assert BASELINE["authorised"] is True


def test_correcting_the_date_moves_the_slot():
    corrected = [*BASE, {"text": "Thursday nahi, Friday dopahar kar do"}]
    assert decision(corrected)["slot"] != BASELINE["slot"]
    assert decision(corrected)["authorised"] is True


def test_cancelling_removes_the_slot_and_changes_the_intent():
    cancelled = [*BASE, {"text": "Sorry, cancel kar do booking"}]
    result = decision(cancelled)
    assert result["intent"] == "cancel" and result["authorised"] is False


def test_turning_a_purchase_enquiry_into_a_complaint_drops_the_lead():
    enquiry = [*BASE, {"text": "Aur naya music system kitne ka padega?"}]
    complaint = [*BASE, {"text": "Aur mera music system kaam nahi kar raha"}]
    assert decision(enquiry)["lead"] == "accessories"
    assert decision(complaint)["lead"] == "none"


def test_adding_a_safety_report_escalates_and_raises_urgency():
    unsafe = [*BASE, {"text": "Waise brakes fail ho rahe hai, bahut dangerous hai"}]
    result = decision(unsafe)
    assert result["escalation"] == "safety_risk" and result["urgency"] == "high"
    assert BASELINE["escalation"] == "none"


def test_replacing_a_confirmed_slot_with_alternatives_removes_the_authority():
    vague = [BASE[0], BASE[1], {"text": "Thursday ya Friday, dono chalega, dekh ke bata dena"}]
    assert decision(vague)["authorised"] is False


def test_negating_the_fault_changes_the_issue_category():
    faulty = [{"text": "AC thanda nahi kar raha, Thursday dopahar dekh lijiye"}]
    fixed = [{"text": "AC ab theek hai, bas normal service Thursday dopahar kar do"}]
    assert decision(faulty)["issue_category"] == "ac"
    assert decision(fixed)["issue_category"] == "periodic_service"
