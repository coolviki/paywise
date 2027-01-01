"""Lounge evaluator: pure logic on plain objects, no database."""
from datetime import date, datetime
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from app.services.lounge_service import (
    CONDITIONAL,
    ELIGIBLE,
    NOT_OFFERED,
    UNKNOWN,
    _sort_key,
    evaluate_card,
    in_force,
    period_bounds,
    spend_window,
    visits_label,
)

MASTERCARD = NS(code="mastercard_in_domestic", name="Mastercard lounge programme (India)",
                access_method="card_swipe", how_to_use="Show your card\nA ₹25 hold checks the card")
VOUCHER = NS(code="hdfc_voucher", name="HDFC lounge vouchers", access_method="voucher_prebooked",
             how_to_use="Claim a voucher before you travel")


def card(name="Test Card", network="visa"):
    return NS(id=uuid4(), name=name, card_network=network, bank=NS(name="Test Bank"))


def rule(**kw):
    base = dict(scope="domestic_airport", visits=None, period="year", spend_condition=None,
                unlock_model="none", guest_visits=None, guest_note=None, effective_from=None,
                effective_to=None, status="active", confidence="official_verified", needs_check=False,
                source_url="https://bank.example/card", verified_at=datetime(2026, 12, 12),
                review_due=date(2027, 4, 1), notes=None, program=MASTERCARD, lounge_set=None)
    base.update(kw)
    return NS(**base)


TODAY = date(2027, 1, 1)


# ------------------------------------------------------------------ dates

@pytest.mark.parametrize("period,d,expected", [
    ("quarter", date(2027, 1, 1), (date(2027, 1, 1), date(2027, 3, 31))),
    ("quarter", date(2026, 12, 31), (date(2026, 10, 1), date(2026, 12, 31))),
    ("quarter", date(2027, 5, 15), (date(2027, 4, 1), date(2027, 6, 30))),
    ("month", date(2028, 2, 10), (date(2028, 2, 1), date(2028, 2, 29))),  # leap year
    ("year", date(2027, 7, 4), (date(2027, 1, 1), date(2027, 12, 31))),
    ("card_year", date(2027, 7, 4), None),
])
def test_period_bounds(period, d, expected):
    assert period_bounds(period, d) == expected


def test_previous_quarter_spend_window():
    r = rule(period="quarter", spend_condition={"amount": 60000, "window": "previous_period"})
    assert spend_window(r, date(2027, 1, 15)) == (date(2026, 10, 1), date(2026, 12, 31))
    assert spend_window(r, date(2027, 4, 1)) == (date(2027, 1, 1), date(2027, 3, 31))


def test_icici_offset_window_26th_to_25th():
    r = rule(period="quarter", spend_condition={"amount": 75000, "window": "previous_period", "offset_day": 26})
    # ICICI: spend 26 Jun - 25 Sep 2025 unlocks 1 Oct - 31 Dec 2025
    assert spend_window(r, date(2025, 10, 10)) == (date(2025, 6, 26), date(2025, 9, 25))
    # Jan access crosses a year boundary
    assert spend_window(r, date(2027, 2, 1)) == (date(2026, 9, 26), date(2026, 12, 25))


def test_rolling_and_current_windows():
    rolling = rule(period="quarter", spend_condition={"amount": 50000, "window": "rolling_months", "months": 3})
    assert spend_window(rolling, date(2027, 5, 31)) == (date(2027, 2, 28), date(2027, 5, 30))
    current = rule(period="quarter", spend_condition={"amount": 50000, "window": "current_period"})
    assert spend_window(current, date(2027, 2, 14)) == (date(2027, 1, 1), date(2027, 3, 31))


def test_in_force_boundaries():
    r = rule(effective_from=date(2026, 4, 12), effective_to=date(2027, 1, 1))
    assert not in_force(r, date(2026, 4, 11))
    assert in_force(r, date(2026, 4, 12))          # from is inclusive
    assert in_force(r, date(2026, 12, 31))
    assert not in_force(r, date(2027, 1, 1))       # to is exclusive
    assert not in_force(rule(status="retired"), TODAY)


@pytest.mark.parametrize("visits,period,label", [
    (None, "year", "Unlimited"), (2, "quarter", "2 per quarter"), (4, "year", "4 per year"),
    (6, "card_year", "6 per card year"), (1, "lifetime", "1 in total"),
])
def test_visits_label(visits, period, label):
    assert visits_label(visits, period) == label


# --------------------------------------------------------------- verdicts

def test_no_rules_is_unknown_not_no():
    v = evaluate_card(card(), [], TODAY)
    assert v["status"] == UNKNOWN and v["checked"] is False
    assert "haven't checked" in v["headline"]


def test_unlimited_card_is_eligible_with_how_to_use():
    c = card("HSBC Premier", "mastercard")
    v = evaluate_card(c, [rule(), rule(scope="international_airport", guest_visits=8)], TODAY)
    assert v["status"] == ELIGIBLE
    assert v["headline"] == "Unlimited domestic and international lounge visits"
    assert v["access"][0]["how_to_use"] == ["Show your card", "A ₹25 hold checks the card"]
    assert v["access"][1]["guest_visits"] == 8


def test_spend_gated_card_is_conditional_and_names_the_window():
    r = rule(program=VOUCHER, visits=2, period="quarter", unlock_model="spend_gated",
             spend_condition={"amount": 60000, "window": "previous_period"}, effective_from=date(2026, 7, 1))
    v = evaluate_card(card("Diners Privilege", "diners"), [r], TODAY, date(2027, 1, 20))
    assert v["status"] == CONDITIONAL
    spend = v["access"][0]["spend"]
    assert (spend["window_start"], spend["window_end"]) == ("2026-10-01", "2026-12-31")
    assert v["headline"] == "Free if you spent ₹60,000 between 1 Oct 2026 and 31 Dec 2026"


def test_spend_text_for_a_window_still_open_and_one_in_the_future():
    r = rule(visits=2, period="quarter", spend_condition={"amount": 60000})
    # Travelling in April: on 10 Feb the Jan-Mar spend window is still open
    ongoing = evaluate_card(card(), [r], date(2027, 2, 10), date(2027, 4, 5))
    assert ongoing["headline"] == "Free if you spend ₹60,000 by 31 Mar 2027 (from 1 Jan 2027)"
    future = evaluate_card(card(), [r], date(2026, 11, 1), date(2027, 4, 5))
    assert future["headline"] == "Free if you spend ₹60,000 between 1 Jan 2027 and 31 Mar 2027"


def test_milestone_vouchers_say_they_come_after_the_spend():
    r = rule(visits=2, period="quarter", unlock_model="milestone_voucher",
             spend_condition={"amount": 50000, "window": "current_period"})
    v = evaluate_card(card(), [r], TODAY)
    assert v["access"][0]["spend"]["text"].endswith("Vouchers are issued after the spend")


def test_removed_benefit_history_and_upcoming_warning():
    before = rule(visits=4, period="year", effective_to=date(2026, 4, 12), status="superseded")
    removed = rule(visits=0, period=None, effective_from=date(2026, 4, 12), program=None)
    c = card("Airtel Axis")
    assert evaluate_card(c, [before, removed], date(2026, 4, 1))["status"] == ELIGIBLE
    v = evaluate_card(c, [before, removed], date(2026, 5, 1))
    assert v["status"] == NOT_OFFERED
    assert v["headline"] == "Lounge access removed from 12 Apr 2026"
    # Checked before the change: still eligible, with a warning about what's coming
    early = evaluate_card(c, [before, removed], date(2026, 3, 1))
    assert early["status"] == ELIGIBLE
    assert early["warnings"] == ["Changes on 12 Apr 2026: domestic lounge access ends"]
    # Asking about a trip after the change, from before it
    assert evaluate_card(c, [before, removed], date(2026, 3, 1), date(2026, 6, 1))["status"] == NOT_OFFERED


def test_no_access_without_a_date_says_no_lounge_access():
    v = evaluate_card(card(), [rule(visits=0, period=None, program=None)], TODAY)
    assert (v["status"], v["headline"]) == (NOT_OFFERED, "No lounge access")


def test_no_access_shows_the_reason_when_there_is_one():
    r = rule(visits=0, period=None, program=None, notes="Only the Premium card has lounge access.")
    assert evaluate_card(card(), [r], TODAY)["headline"] == "Only the Premium card has lounge access."


@pytest.mark.parametrize("kw", [dict(needs_check=True), dict(confidence="secondary_only")])
def test_unconfirmed_rules_are_unknown_with_their_reason(kw):
    v = evaluate_card(card(), [rule(notes="Is yours Plus or Infinity?", **kw)], TODAY)
    assert v["status"] == UNKNOWN
    assert v["headline"] == "Is yours Plus or Infinity?"
    assert v["access"][0]["visits_label"] is None  # don't show visit counts we don't trust


def test_best_scope_decides_the_card_status():
    v = evaluate_card(card(), [rule(needs_check=True), rule(scope="international_airport", visits=6)], TODAY)
    assert v["status"] == ELIGIBLE
    assert v["headline"] == "6 per year international lounge visits"


def test_mixed_visit_counts_headline():
    v = evaluate_card(card(), [rule(visits=2, period="quarter"),
                               rule(scope="international_airport", visits=1, period="quarter")], TODAY)
    assert v["headline"] == "Domestic: 2 per quarter; International: 1 per quarter"


def test_conflicting_sources_and_overdue_review_warn():
    v = evaluate_card(card(), [rule(confidence="official_conflicting", review_due=date(2026, 12, 1))], TODAY)
    assert v["status"] == ELIGIBLE
    assert "The bank's own documents disagree on this card; we're re-checking" in v["warnings"]
    assert any("Not re-verified recently" in w for w in v["warnings"])


def test_overlapping_rules_latest_effective_wins():
    old = rule(visits=8)
    new = rule(visits=4, effective_from=date(2026, 6, 1))
    assert evaluate_card(card(), [new, old], TODAY)["access"][0]["visits"] == 4


def test_same_start_date_newest_created_wins():
    older = rule(visits=8, created_at=datetime(2026, 1, 1))
    newer = rule(visits=2, period="quarter", created_at=datetime(2026, 6, 1))
    assert evaluate_card(card(), [newer, older], TODAY)["access"][0]["visits"] == 2
    assert evaluate_card(card(), [older, newer], TODAY)["access"][0]["visits"] == 2


def test_rule_not_started_yet_for_that_date():
    v = evaluate_card(card(), [rule(effective_from=date(2027, 7, 1))], TODAY)
    assert v["status"] == UNKNOWN and v["checked"] is True
    assert v["warnings"] == []  # beyond the 120-day upcoming window


def test_cards_rank_best_first():
    results = [
        evaluate_card(card("No lounges"), [rule(visits=0, period=None)], TODAY),
        evaluate_card(card("Two a quarter"), [rule(visits=2, period="quarter")], TODAY),
        evaluate_card(card("Unchecked"), [], TODAY),
        evaluate_card(card("Unlimited"), [rule()], TODAY),
        evaluate_card(card("Spend first"), [rule(visits=2, spend_condition={"amount": 1})], TODAY),
    ]
    assert [r["card_name"] for r in sorted(results, key=_sort_key)] == \
        ["Unlimited", "Two a quarter", "Spend first", "Unchecked", "No lounges"]
