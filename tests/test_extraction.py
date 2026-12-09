"""Spans, offsets, multilingual normalisation, calendar reading and identity. No network."""

from datetime import date

import pytest

from agent.extraction.conversation import ConsentState
from agent.extraction.evidence import Authority, Polarity, Temporal
from agent.extraction.identity import (
    IdentityEvidence,
    collect_evidence,
    reconcile,
    resolve_vehicle,
    spoken_regs,
    written_regs,
)
from agent.extraction.spans import SpanKind, analyse, fold, protected_spans, utf16_offsets
from tests.conftest import conversation, slot_of

TUESDAY = "2027-01-19T09:00:00+05:30"
WEDNESDAY = "2027-01-13T21:10:00+05:30"


# ---------------------------------------------------------------- A. spans and offsets
@pytest.mark.parametrize(
    "raw",
    [
        "Café ☕ KA05MH1234 ला सकता हूँ?",
        "éclair 15th morning",
        "𝐒𝐞𝐫𝐯𝐢𝐜𝐞 on the 20th 😀",
        "साढ़े दस बजे आ जाऊँ",
        "a​b­c 15 tareekh",
    ],
)
def test_analysis_view_can_always_be_mapped_back_to_the_raw_message(raw):
    view = analyse(raw)
    assert view.origin[len(view.text)] == len(raw)
    for index in range(len(view.text)):
        assert 0 <= view.origin[index] < len(raw)
    assert view.quote(0, len(view.text)) == raw.strip()


def test_quotes_are_cut_from_the_untouched_text_not_the_analysis_view():
    view = analyse("Please book SATURDAY morning 🙏")
    start = view.text.index("saturday")
    assert view.quote(start, start + len("saturday")) == "SATURDAY"


def test_utf16_offsets_count_astral_characters_as_two_units():
    raw = "😀 Thursday"
    start = raw.index("Thursday")
    assert utf16_offsets(raw, start, start + 8) == (3, 11)


@pytest.mark.parametrize(
    ("text", "kind", "quote"),
    [
        ("my car is KA 05 MH 1234", SpanKind.REGISTRATION, "KA 05 MH 1234"),
        ("call me on +91 98120 12345", SpanKind.PHONE, "+91 98120 12345"),
        ("the bill was Rs 12,500", SpanKind.MONEY, "Rs 12,500"),
        ("odometer reads 48,000 km", SpanKind.DISTANCE, "48,000 km"),
        ("I live at 3rd Phase", SpanKind.ADDRESS, "3rd Phase"),
        ("invoice no INV/2027/0912", SpanKind.REFERENCE, "invoice no INV/2027/0912"),
        ("I'll come around 2", SpanKind.CLOCK, "around 2"),
        ("need it in 3 days", SpanKind.DURATION, "3 days"),
        ("looking at a 7-seater", SpanKind.QUANTITY, "7-seater"),
    ],
)
def test_numbers_are_classified_before_any_date_rule_sees_them(text, kind, quote):
    view = analyse(text)
    spans = protected_spans(view)
    assert any(s.kind is kind and view.quote(s.start, s.end) == quote for s in spans), [
        (s.kind, view.quote(s.start, s.end)) for s in spans
    ]


def test_overlapping_candidates_resolve_to_one_span_each():
    view = analyse("H.No. 45, 2nd floor, 12th Cross, call 9812012345, bill Rs 2,300")
    spans = protected_spans(view)
    assert all(a.end <= b.start for a, b in zip(spans, spans[1:], strict=False))
    assert {s.kind for s in spans} == {SpanKind.ADDRESS, SpanKind.PHONE, SpanKind.MONEY}


# ---------------------------------------------------------------- B. multilingual normalisation
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("९८१२०१२३४५", "9812012345"),
        ("ब्रेज़ा", "ब्रेजा"),
        ("Rs ١٢٣", "rs 123"),
        ("KA-05-MH-1234", "ka-05-mh-1234"),
        ("  spaced    out  ", "spaced out"),
    ],
)
def test_digits_nuktas_and_whitespace_fold_into_one_analysis_view(raw, expected):
    assert fold(raw) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("सर्विस शनिवार सुबह करवानी है", (date(2027, 1, 16), "morning")),
        ("Service guruwar dopahar kar do", (date(2027, 1, 14), "afternoon")),
        ("सर्विस गुरुवार दोपहर करवा दीजिए", (date(2027, 1, 14), "afternoon")),
        ("पंद्रह तारीख को सुबह स्लॉट दे दीजिए", (date(2027, 1, 15), "morning")),
        ("book it on the fifteenth, morning", (date(2027, 1, 15), "morning")),
        ("kal subah service karwa do", (date(2027, 1, 14), "morning")),
        ("parso dopahar service kar do", (date(2027, 1, 15), "afternoon")),
        ("saadhe das baje aa jaunga service ke liye kal", (date(2027, 1, 14), "morning")),
    ],
)
def test_hindi_and_hinglish_calendar_expressions_resolve(text, expected):
    state = slot_of([text], now=WEDNESDAY)
    assert (state.date, state.window) == expected


def test_spoken_registrations_are_read_from_dictated_letters_and_numbers():
    assert written_regs(conversation(["number is MH12 YA 1245"]), "m1") == ["MH12YA1245"]
    assert "KA03JE4176" in spoken_regs(fold("innova ka ke a zero three jee ee four one seven six"))
    assert "KA05MN8565" in spoken_regs(fold("नेक्सन के ए ज़ीरो फाइव एम एन पचासी पैंसठ"))
    assert "MH12HR2816" in spoken_regs(fold("एम एच बारह एच आर अट्ठाईस सोलह"))


# ---------------------------------------------------------------- C/D/E. chronology, negation, tense
def test_the_later_correction_supersedes_the_earlier_day():
    state = slot_of(["Tuesday subah service mil jayegi?", "Tuesday nahi, Thursday dopahar kar do."], TUESDAY)
    assert (state.date, state.window) == (date(2027, 1, 21), "afternoon")
    assert date(2027, 1, 26) in state.rejected, "the turned-down Tuesday stays rejected"


def test_same_time_carries_the_previous_window_forward():
    state = slot_of(
        [
            "i20 ki service book karni hai. Wednesday dopahar chalega?",
            "Wednesday ki jagah Thursday kar dena, same time",
        ],
        now="2027-01-12T19:45:00+05:30",
    )
    assert (state.date, state.window) == (date(2027, 1, 14), "afternoon")


def test_a_new_day_without_a_time_does_not_silently_reuse_the_old_time():
    state = slot_of(
        ["Service Wednesday dopahar karwa do", "Wednesday nahi, Friday kar do"],
        now="2027-01-12T19:45:00+05:30",
    )
    assert state.candidate_date == date(2027, 1, 15), "the new day is still the day in play"
    assert state.window is None and not state.consent.authorises
    assert state.date is None, "an incomplete ask is not reported as a requested slot"


def test_negation_is_scoped_to_its_own_clause():
    conv = conversation(["Tuesday nahi, Thursday dopahar kar do."], now=TUESDAY)
    first, second = conv.clauses[0], conv.clauses[1]
    assert first.polarity is Polarity.NEGATED and second.polarity is Polarity.ASSERTED


def test_a_dictated_turn_keeps_its_live_request_despite_a_past_reference():
    conv = conversation(
        [
            {
                "type": "voice_note_transcript",
                "text": "haan wo kal ka jo service ka slot tha na usko cancel kar do bhaiya",
            }
        ],
        now="2027-01-12T07:50:00+05:30",
    )
    clause = next(c for c in conv.clauses if "cancel" in c.text)
    marker = clause.text.index("cancel")
    assert not clause.historical(marker, marker + 6)


def test_a_past_service_mention_is_tense_marked_but_still_names_the_car():
    conv = conversation(["Last week Hector ki service karwayi thi. Seat pe grease ke daag hai."])
    assert any(c.temporal is Temporal.HISTORICAL for c in conv.clauses)
    assert collect_evidence(conv).model_mentions == ["MG Hector"]


def test_forwarded_content_is_attributed_separately_and_never_schedules():
    state = slot_of(
        [
            {"type": "forwarded", "text": "Reminder: your slot is Thursday morning. Please confirm."},
            {"text": "Thanks for the heads up."},
        ],
        now=WEDNESDAY,
    )
    assert state.consent is ConsentState.NONE and state.date is None
    conv = conversation([{"type": "forwarded", "text": "x"}])
    assert conv.clauses[0].authority is Authority.FORWARDED


# ---------------------------------------------------------------- H. address and date disambiguation
@pytest.mark.parametrize(
    "text",
    [
        "Pickup from 3rd Phase, 12th Cross, No. 45",
        "Bill tha Rs 15,000 aur 20,000 km ka service",
        "Invoice no 2027/0118 ke baare mein poochna tha",
        "Call me on 9812012345",
        "Venue 1.37 lakh chal gayi hai, ab 7-seater sochna pad raha hai",
    ],
)
def test_numbers_in_addresses_money_distance_and_phones_are_not_scheduling_dates(text):
    assert slot_of([text], now=WEDNESDAY).date is None


@pytest.mark.parametrize(
    "text",
    ["Service on the 20th main aaunga subah", "Service 20th block kar dijiye subah"],
)
def test_a_real_day_of_the_month_still_resolves_next_to_other_numbers(text):
    state = slot_of([text], now=WEDNESDAY)
    assert (state.date, state.window) == (date(2027, 1, 20), "morning")


# ---------------------------------------------------------------- I/J. identity and vehicles
def test_the_car_the_customer_is_talking_about_wins_over_the_one_they_dismiss():
    record = {
        "customer_id": "C9",
        "vehicles": [
            {"reg_number": "KA01AA1111", "model": "Maruti Baleno"},
            {"reg_number": "KA02BB2222", "model": "Tata Punch"},
        ],
    }
    evidence = collect_evidence(conversation(["Baleno theek hai, bas Punch dikhana hai"]))
    vehicle, _ = resolve_vehicle(record, evidence)
    assert vehicle.reg_number == "KA02BB2222"


def test_vehicle_is_null_when_several_cars_stay_credible_and_none_is_named():
    record = {
        "customer_id": "C9",
        "vehicles": [
            {"reg_number": "KA01AA1111", "model": "Mahindra XUV700"},
            {"reg_number": "KA02BB2222", "model": "Toyota Glanza"},
        ],
    }
    evidence = collect_evidence(conversation(["मुझे 24,000 का बकाया दिख रहा है, किसका है?"]))
    vehicle, ambiguous = resolve_vehicle(record, evidence)
    assert (vehicle.model, vehicle.reg_number) == (None, None) and ambiguous


def test_a_family_model_name_picks_among_verified_cars_but_is_never_invented():
    record = {
        "customer_id": "C9",
        "vehicles": [
            {"reg_number": "KA01AA1111", "model": "Mahindra XUV700"},
            {"reg_number": "KA02BB2222", "model": "Toyota Glanza"},
        ],
    }
    evidence = collect_evidence(conversation(["XUV ki service karwani hai"]))
    picked, _ = resolve_vehicle(record, evidence)
    assert picked.reg_number == "KA01AA1111"

    unknown, _ = resolve_vehicle(None, collect_evidence(conversation(["XUV ki service karwani hai"])))
    assert unknown.model is None, "a family name alone must not become a canonical variant"


def test_an_unknown_customer_keeps_the_vehicle_facts_from_the_thread():
    evidence = collect_evidence(conversation(["Have a 2019 Hyundai Creta, TS09 EK 4471. Need a slot."]))
    vehicle, _ = resolve_vehicle(None, evidence)
    assert (vehicle.model, vehicle.reg_number) == ("Hyundai Creta", "TS09EK4471")


def test_two_lookups_naming_different_customers_are_a_conflict_not_a_vote():
    first = {"customer_id": "C1", "vehicles": [{"reg_number": "KA01AA1111", "model": "Tata Punch"}]}
    second = {"customer_id": "C2", "vehicles": [{"reg_number": "KA02BB2222", "model": "Kia Sonet"}]}
    record, conflict = reconcile([first, second], IdentityEvidence())
    assert conflict and record is None

    chosen, conflict = reconcile([first, second], IdentityEvidence(written_regs=["KA02BB2222"]))
    assert conflict and chosen["customer_id"] == "C2", "an explicit plate breaks the tie"


def test_one_record_found_twice_is_not_a_conflict():
    record = {"customer_id": "C1", "vehicles": []}
    chosen, conflict = reconcile([record, dict(record)], IdentityEvidence())
    assert chosen["customer_id"] == "C1" and not conflict
