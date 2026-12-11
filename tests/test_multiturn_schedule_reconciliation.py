"""Multi-turn booking invariants, independent of evaluation examples."""
from datetime import date

import pytest

from tests.conftest import slot_of


@pytest.mark.parametrize("turns, day, window", [
    (["I need to get my car serviced on Monday.",
      {"sender": "dealer", "text": "Morning or afternoon?"},
      "Morning, please."], 18, "morning"),
    (["Book Tuesday morning.", "Actually, make it next Wednesday, same time."],
     20, "morning"),
    (["Book Friday morning.", "Afternoon would be better."], 15, "afternoon"),
    ([{"sender": "dealer", "text": "Monday morning is available. Tuesday evening is available."},
      "The second one works for me."], 19, "evening"),
    (["Book Monday morning.", "Wait, don't book it yet.",
      "I've checked my schedule. Please proceed with Monday."], 18, "morning"),
])
def test_customer_selected_final_slot(turns, day, window):
    slot = slot_of(turns)
    assert slot.authorised
    assert (slot.date, slot.window) == (date(2027, 1, day), window)


def test_confirmation_date_does_not_replace_appointment():
    slot = slot_of(["I want Saturday morning, but I will confirm tomorrow."])
    assert not slot.authorised
    assert (slot.date, slot.window) == (date(2027, 1, 16), "morning")


@pytest.mark.parametrize("response", [
    "The second one might work.",
    "Is the second one available?",
    "The second one works for me only if the estimate is approved.",
    "Do not book the second one.",
    "The third one works for me.",
])
def test_ordinal_is_not_implicit_authority(response):
    slot = slot_of([
        {"sender": "dealer", "text": "Monday morning is available. Tuesday evening is available."},
        response,
    ])
    assert not slot.authorised


def test_no_ordinal_selection_without_an_offer():
    assert not slot_of(["The second one works for me."]).authorised


def test_unrelated_later_time_does_not_change_slot():
    slot = slot_of(["Book Friday morning.", "Please send the invoice in the afternoon."])
    assert slot.authorised
    assert (slot.date, slot.window) == (date(2027, 1, 15), "morning")


def test_same_weekday_correction_without_week_reference_stays_unconfirmed():
    # Today is Wednesday. Moving a future Tuesday appointment to bare
    # Wednesday can mean today or the following week; don't silently choose.
    slot = slot_of(["Book Tuesday morning.", "Actually, make it Wednesday, same time."])
    assert not slot.authorised


def test_earlier_date_change_with_explicit_reference_retains_window():
    slot = slot_of(["Book Tuesday morning.", "Actually, make it tomorrow, same time."])
    assert slot.authorised
    assert (slot.date, slot.window) == (date(2027, 1, 14), "morning")


def test_immediate_rejection_does_not_preserve_requested_slot():
    slot = slot_of(["Book Friday morning.", "Abhi book mat kijiye."])
    assert not slot.authorised
    assert not slot.complete
