"""Contextual continuation is consent only for an identifiable live booking."""
from datetime import date

import pytest

from tests.conftest import slot_of


@pytest.mark.parametrize("response", ["Proceed", "Please proceed", "Proceed with it"])
def test_standalone_continuation_accepts_unique_offer(response):
    slot = slot_of([
        {"sender": "dealer", "text": "Thursday morning is available."},
        response,
    ])
    assert slot.authorised
    assert (slot.date, slot.window) == (date(2027, 1, 14), "morning")


@pytest.mark.parametrize("response", [
    "Do not proceed",
    "Proceed only if the estimate is approved",
    "Proceed with payment",
    "Can I proceed later?",
    "I will proceed after checking",
])
def test_non_authorizing_continuation_does_not_accept_offer(response):
    slot = slot_of([
        {"sender": "dealer", "text": "Thursday morning is available."},
        response,
    ])
    assert not slot.authorised


def test_continuation_without_offer_is_not_a_booking():
    assert not slot_of(["Proceed"]).authorised


def test_continuation_cannot_choose_between_multiple_offers():
    slot = slot_of([
        {"sender": "dealer", "text": "Thursday morning or Friday afternoon is available."},
        "Proceed",
    ])
    assert not slot.authorised
