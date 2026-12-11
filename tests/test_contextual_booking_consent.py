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


def test_prior_enquiry_is_resolved_by_explicit_acceptance():
    slot = slot_of([
        "Is Thursday morning available?",
        {"sender": "dealer", "text": "Thursday morning is available."},
        "Please proceed",
    ])
    assert slot.authorised
    assert not slot.enquiry_only
    assert slot.live_options == 0


def test_prior_alternatives_are_resolved_by_concrete_selection():
    slot = slot_of([
        {"sender": "dealer", "text": "Thursday morning or Friday afternoon is available."},
        "Please book my service for Friday afternoon.",
    ])
    assert slot.authorised
    assert (slot.date, slot.window) == (date(2027, 1, 15), "afternoon")
    assert slot.live_options == 0


def test_unanswered_enquiry_remains_non_authorizing():
    slot = slot_of([
        "Is Thursday morning available?",
        {"sender": "dealer", "text": "Thursday morning is available."},
        "I will confirm later.",
    ])
    assert not slot.authorised
    assert slot.enquiry_only


def test_unselected_alternatives_remain_non_authorizing():
    slot = slot_of([
        {"sender": "dealer", "text": "Thursday morning or Friday afternoon is available."},
        "I will decide later.",
    ])
    assert not slot.authorised
    assert slot.live_options > 1
