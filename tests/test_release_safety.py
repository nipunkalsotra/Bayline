"""Contrastive release regressions against the unchanged mock ticket store."""

import pytest

from tests.conftest import thread


@pytest.mark.parametrize(
    ("text", "intent", "slot"),
    [
        ("रीना की गाड़ी की गुरुवार दोपहर की सर्विस कैंसिल करनी है।", "cancel", None),
        ("रीना की गाड़ी की गुरुवार दोपहर की सर्विस बुक कर दीजिए।", "service_booking", "S0114A"),
        ("I'll come Thursday afternoon to collect the car. No workshop slot needed.", "status_query", None),
        ("I'll come Thursday afternoon for a service. Please book the slot.", "service_booking", "S0114A"),
        ("I would want home pickup Thursday afternoon if you offer it.", "pickup_drop", None),
        ("Please arrange home pickup Thursday afternoon.", "pickup_drop", "S0114A"),
    ],
)
async def test_book_only_the_active_appointment_request(agent, tools_state, text, intent, slot):
    messages = [{"text": "Is my car ready for delivery?"}, {"text": text}]
    response = await agent.post("/process", json=thread(messages))
    assert response.status_code == 200
    ticket = response.json()
    assert ticket["intent"] == intent
    assert ticket["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(("phone", "slot"), [("+918888441234", None), ("+917232425978", "S0114A")])
async def test_existing_appointment_move_requires_verifiable_customer(agent, tools_state, phone, slot):
    body = thread(
        [
            {"text": "मेरा सर्विस स्लॉट बुधवार का है। उसे गुरुवार दोपहर कर दीजिए।", "phone": phone},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    ticket = response.json()
    assert ticket["intent"] == "reschedule"
    assert ticket["booking"]["slot_id"] == slot
    assert ticket["needs_human"] is (slot is None)
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(
    ("last_turn", "slot"),
    [
        ("Yes, Friday morning suits me.", "S0122M"),
        ("Please move it to next Friday morning.", "S0129M"),
    ],
)
async def test_repeating_the_same_weekday_uses_the_conversation_anchor(agent, tools_state, last_turn, slot):
    body = thread(
        [
            {"text": "Book a service for January 22 morning please.", "ts": "2027-01-21T15:00:00+05:30"},
            {"text": last_turn, "ts": "2027-01-22T08:00:00+05:30"},
        ],
        now="2027-01-22T08:30:00+05:30",
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


async def test_relative_word_uses_the_official_thread_now(agent, tools_state):
    body = thread(
        [{"text": "Please book tomorrow afternoon for service.", "ts": "2027-01-12T09:00:00+05:30"}]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == "S0114A"
    assert [row["slot_id"] for row in tools_state.TICKETS] == ["S0114A"]


async def test_midnight_anchor_and_reordered_messages(agent, tools_state):
    body = thread(
        [
            {
                "text": "Actually tomorrow afternoon instead, please book it.",
                "ts": "2027-01-12T18:25:00Z",
            },
            {"text": "Please schedule service on January 15 morning.", "ts": "2027-01-12T16:00:00Z"},
        ],
        now="2027-01-12T18:35:00Z",
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == "S0114A"
    assert [row["slot_id"] for row in tools_state.TICKETS] == ["S0114A"]


@pytest.mark.parametrize(
    ("text", "slot"),
    [
        ("Please book Thursday 14 afternoon for service.", "S0114A"),
        ("Please book Thursday 15 afternoon for service.", None),
        ("Please book Thursday 10 am for service.", "S0114M"),
    ],
)
async def test_weekday_with_numeric_date_is_distinct_from_a_clock(agent, tools_state, text, slot):
    response = await agent.post("/process", json=thread([{"text": text}]))
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(
    ("dealer_reply", "slot"),
    [
        ("Friday 22 January morning is available.", "S0122M"),
        ("I will check availability.", None),
    ],
)
async def test_same_day_weekday_needs_an_anchor(agent, tools_state, dealer_reply, slot):
    body = thread(
        [
            {"text": "Please book a service Friday morning."},
            {"text": dealer_reply, "sender": "dealer"},
        ],
        now="2027-01-22T08:30:00+05:30",
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(
    ("change", "slot"),
    [
        ("Please move it from Thursday morning to Thursday afternoon.", "S0114A"),
        ("Please move it from Thursday morning to Friday.", None),
    ],
)
async def test_directional_change_does_not_carry_an_old_window(agent, tools_state, change, slot):
    body = thread([{"text": "Please book Thursday morning for service."}, {"text": change}])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(
    ("change", "slot"),
    [
        ("Please move it from Thursday to Friday 15 January afternoon.", "S0115A"),
        ("Thursday ki jagah Friday 15 January दोपहर kar dijiye.", "S0115A"),
        ("Please move it from Thursday to Friday 16 January afternoon.", None),
    ],
)
async def test_weekday_validation_uses_only_the_directed_destination(agent, tools_state, change, slot):
    body = thread([{"text": "Please book Thursday morning for service."}, {"text": change}])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(
    ("selection", "slot"),
    [
        ("Afternoon hi kar dijiye.", "S0114A"),
        ("Evening hi kar dijiye.", None),
    ],
)
async def test_matching_window_accepts_the_unique_dated_offer(agent, tools_state, selection, slot):
    body = thread(
        [
            {"text": "Can you arrange a pickup for servicing?"},
            {"text": "Thursday 14 January afternoon is available.", "sender": "dealer"},
            {"text": selection},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("The brake pedal sinks all the way down to the floor.", "safety_risk"),
        ("The brake pedal does not sink to the floor. It works normally.", "none"),
        ("There is dust on the floor mat next to the brake pedal.", "none"),
        ("The front tyre has a sidewall bulge and the car is still being driven.", "safety_risk"),
        ("Does this tyre cover a sidewall bulge under warranty? The tyre is fine.", "none"),
        ("आज ब्रेक पैडल नीचे चला गया। गाड़ी मुश्किल से रुकी।", "safety_risk"),
        ("Agar baarish mein brake fail ho jaye to kya karna chahiye?", "none"),
        ("The steering wheel tugged and the car veered sharply into the next lane.", "safety_risk"),
        ("The steering wheel jerked a little during parking. I never lost control.", "none"),
        ("Tum log nalayak ho. Get me the manager.", "angry"),
        ("I found your service frustrating. Could you explain the delay?", "none"),
    ],
)
async def test_escalation_requires_a_live_defect_or_direct_abuse(agent, tools_state, text, reason):
    response = await agent.post("/process", json=thread([{"text": text}]))
    assert response.status_code == 200
    assert response.json()["escalation"]["reason"] == reason
    assert [row["escalate"] for row in tools_state.TICKETS] == [reason != "none"]


@pytest.mark.parametrize(
    ("followup", "slot"),
    [
        ("Keep my appointment. I'll drive the car in Thursday afternoon.", None),
        ("Please book a new service slot Thursday afternoon.", "S0114A"),
    ],
)
async def test_cancelling_pickup_does_not_rebook_an_existing_visit(agent, tools_state, followup, slot):
    body = thread(
        [
            {"text": "Thursday afternoon is your booked workshop appointment.", "sender": "dealer"},
            {"text": f"Cancel the pickup and don't send a driver. {followup}"},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == slot
    assert [row["slot_id"] for row in tools_state.TICKETS] == [slot]


async def test_accepting_workshop_offer_can_decline_pickup_and_sales(agent, tools_state):
    body = thread(
        [
            {"text": "I need a routine service for my car."},
            {"text": "Thursday 14 January afternoon is available.", "sender": "dealer"},
            {"text": "Haan kar do. Khud drop karungi, pickup nahi chahiye."},
            {"text": "The third-party ad was just an example. Mujhe kuch nahi chahiye."},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == "S0114A"
    assert not response.json()["sales_lead"]["is_lead"]
    assert [row["slot_id"] for row in tools_state.TICKETS] == ["S0114A"]


async def test_historical_and_forwarded_non_booking_words_do_not_revoke_consent(agent, tools_state):
    body = thread(
        [
            {"text": "I need you to book January 14 afternoon for service."},
            {"text": "Last time no appointment was needed."},
            {"type": "forwarded", "text": "No service slot needed."},
        ]
    )
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["booking"]["slot_id"] == "S0114A"
    assert [row["slot_id"] for row in tools_state.TICKETS] == ["S0114A"]


@pytest.mark.parametrize(
    ("update", "expected"),
    [
        ("I withdraw my threat of legal action. The concern is now resolved.", "none"),
        ("The concern is still open. I will file in consumer court.", "legal_threat"),
    ],
)
async def test_legal_threat_requires_current_evidence(agent, tools_state, update, expected):
    body = thread([{"text": "I am sending you a legal notice."}, {"text": update}])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["escalation"]["reason"] == expected
    assert [row["escalate"] for row in tools_state.TICKETS] == [expected != "none"]


@pytest.mark.parametrize(
    ("customer_message", "slot"),
    [
        ("Please book a service slot Thursday afternoon.", "S0114A"),
        ("I'll come on Thursday afternoon to discuss the complaint.", None),
    ],
)
async def test_safety_escalates_separately_from_appointment_consent(
    agent, tools_state, customer_message, slot
):
    body = thread([{"text": "The brakes are failing."}, {"text": customer_message}])
    response = await agent.post("/process", json=body)
    assert response.status_code == 200
    assert response.json()["escalation"]["reason"] == "safety_risk"
    assert response.json()["booking"]["slot_id"] == slot
    assert [(row["slot_id"], row["escalate"]) for row in tools_state.TICKETS] == [(slot, True)]


@pytest.mark.parametrize(
    ("messages", "interest"),
    [
        (["I want a new vehicle. Can I take a test drive?"], "new_car"),
        (["Your technician took a test drive to diagnose my brakes."], "none"),
        (["I want a new car.", "Nayi gaadi ka plan cancel kar diya."], "none"),
        (["I took the extended warranty at the time of purchase."], "none"),
        (["I'd like to buy an extended warranty. What will it cost?"], "extended_warranty"),
        (["मुझे नई कार लेनी है। कितनी कीमत होगी?"], "new_car"),
        (["Can you fit new brake pads to my Creta?"], "none"),
    ],
)
async def test_sales_needs_active_first_party_purchase_interest(agent, messages, interest):
    response = await agent.post("/process", json=thread([{"text": text} for text in messages]))
    assert response.status_code == 200
    assert response.json()["sales_lead"]["interest"] == interest
