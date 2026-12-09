"""Calendar, identity and field rules, tested without any network."""

from datetime import date, datetime

import pytest

from agent.contracts import Message
from agent.extraction import fields as rules
from agent.extraction.dates import resolve_deadline, resolve_requested_slot
from agent.extraction.identity import collect_evidence, resolve_vehicle
from agent.extraction.normalize import spoken_regs, written_regs

TUESDAY = datetime.fromisoformat("2027-01-19T09:00:00+05:30")
WEDNESDAY = datetime.fromisoformat("2027-01-13T21:10:00+05:30")


def msg(text: str, sender: str = "customer", kind: str = "text", phone: str = "+917232425978") -> Message:
    return Message(
        id="m",
        channel="whatsapp",
        sender=sender,
        phone=phone,
        ts=WEDNESDAY,
        type=kind,
        text=text,
    )


def test_later_correction_supersedes_the_earlier_day():
    request = resolve_requested_slot(
        ["Tuesday subah service mil jayegi?", "Tuesday nahi, Thursday dopahar kar do."], TUESDAY
    )
    assert (request.date, request.window) == (date(2027, 1, 21), "afternoon")


def test_same_time_carries_the_previous_window():
    request = resolve_requested_slot(
        [
            "i20 ki service book karni hai. Wednesday dopahar chalega?",
            "Wednesday ki jagah Thursday kar dena, same time",
        ],
        datetime.fromisoformat("2027-01-12T19:45:00+05:30"),
    )
    assert (request.date, request.window) == (date(2027, 1, 14), "afternoon")


def test_rejected_day_pushes_next_weekday_a_week_out():
    request = resolve_requested_slot(
        [
            "swift ki servicing karwani hai, fri dopahar ho jayega?",
            "sorry is friday nahi ho payega, next fri same time kar do na",
        ],
        datetime.fromisoformat("2027-01-12T12:55:00+05:30"),
    )
    assert request.date == date(2027, 1, 22)


def test_clock_time_without_a_window_word():
    request = resolve_requested_slot(["Need my car picked up Thursday around 10am"], WEDNESDAY)
    assert (request.date, request.window) == (date(2027, 1, 14), "morning")


def test_date_without_a_window_is_not_a_complete_slot():
    request = resolve_requested_slot(["Baleno ki service 20 tareekh ko karwa dijiye"], WEDNESDAY)
    assert request.date == date(2027, 1, 20)
    assert request.window is None and not request.complete


def test_devanagari_day_and_window():
    request = resolve_requested_slot(["सर्विस शनिवार सुबह करवानी है"], WEDNESDAY)
    assert (request.date, request.window) == (date(2027, 1, 16), "morning")


def test_prices_and_counts_are_not_dates():
    request = resolve_requested_slot(
        ["Venue 1.37 lakh chal gayi hai, ab 7-seater sochna pad raha hai"], WEDNESDAY
    )
    assert request.date is None


@pytest.mark.parametrize(
    "text",
    ["Service on the 20th main aaunga subah", "Service 20th block kar dijiye subah"],
)
def test_address_filter_keeps_dates_before_self_drop_or_booking_verbs(text):
    request = resolve_requested_slot([text], WEDNESDAY)
    assert (request.date, request.window) == (date(2027, 1, 20), "morning")


def test_deadline_only_counts_when_the_customer_demands_it():
    texts = ["Innova ready hui kya? Driver ko aaj hi bhejna hai lene"]
    assert resolve_deadline(texts, WEDNESDAY) == date(2027, 1, 13)
    assert resolve_deadline(["Monday ok."], WEDNESDAY) is None


def test_written_and_spoken_registrations():
    assert written_regs("number is MH12 YA 1245") == ["MH12YA1245"]
    assert "KA03JE4176" in spoken_regs("innova ka ke a zero three jee ee four one seven six")
    assert "KA05MN8565" in spoken_regs("नेक्सन के ए ज़ीरो फाइव एम एन पचासी पैंसठ")


def test_vehicle_picks_the_car_the_customer_is_talking_about():
    record = {
        "customer_id": "C9",
        "vehicles": [
            {"reg_number": "KA01AA1111", "model": "Maruti Baleno"},
            {"reg_number": "KA02BB2222", "model": "Tata Punch"},
        ],
    }
    evidence = collect_evidence([msg("Baleno theek hai, bas Punch dikhana hai")])
    assert resolve_vehicle(record, evidence).reg_number == "KA02BB2222"


def test_vehicle_is_null_when_two_cars_stay_credible():
    record = {
        "customer_id": "C9",
        "vehicles": [
            {"reg_number": "KA01AA1111", "model": "Mahindra XUV700"},
            {"reg_number": "KA02BB2222", "model": "Toyota Glanza"},
        ],
    }
    evidence = collect_evidence([msg("मुझे 24,000 का बकाया दिख रहा है, किसका है?")])
    vehicle = resolve_vehicle(record, evidence)
    assert vehicle.model is None and vehicle.reg_number is None


def test_unknown_customer_keeps_vehicle_facts_from_the_thread():
    evidence = collect_evidence([msg("Have a 2019 Hyundai Creta, TS09 EK 4471. Need a slot.")])
    vehicle = resolve_vehicle(None, evidence)
    assert (vehicle.model, vehicle.reg_number) == ("Hyundai Creta", "TS09EK4471")


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Vakil se baat ho gayi, consumer court mein case karunga", "legal_threat"),
        ("The brakes are spongy, I don't feel safe driving it", "safety_risk"),
        ("Chor ho tum log, ek rupaya nahi dungi", "angry"),
        ("Thoda disappointing hai honestly, please dhyan dijiye", "none"),
        ("I'll post a video and tag your team, great work this week.", "none"),
    ],
)
def test_escalation_precedence(text, reason):
    signals = rules.build_signals([msg(text)], resolve_requested_slot([text], WEDNESDAY))
    assert rules.resolve_escalation(signals).reason == reason


def test_polite_frustration_is_not_an_escalation():
    text = "Thoda disappointing hai honestly. Please agli baar dhyan dijiye."
    signals = rules.build_signals([msg(text)], resolve_requested_slot([text], WEDNESDAY))
    escalation = rules.resolve_escalation(signals)
    assert escalation.escalate is False
    assert rules.resolve_mood(signals, escalation) == "frustrated"


def test_a_standalone_emoji_is_neutral():
    text = "Noted, see you then 👍"
    signals = rules.build_signals([msg(text)], resolve_requested_slot([text], WEDNESDAY))
    assert rules.resolve_mood(signals, rules.resolve_escalation(signals)) == "neutral"
