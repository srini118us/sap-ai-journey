"""Tests for step 3 of the advisor: review rules.

The order 3842 answer comes from the approved business rules.
All other items here are invented.
"""
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from compare import compare
from load import validate
from rules import find_flags, load_settings

SNAPSHOTS = Path(__file__).parents[3] / "snapshots" / "order-3842"
SETTINGS = load_settings()
DUE = date(2027, 3, 1)
D = Decimal


def item(quantity="100", due=DUE, price="10", cost="2", confirmed=None, confirmed_on=None, **changes):
    """An invented item whose amounts and schedule line fit its quantity."""
    quantity = D(quantity)
    values = {
        "material": "M1",
        "description": "Invented item",
        "quantity": quantity,
        "unit": "PC",
        "net_amount": quantity * D(price),
        "currency": "USD",
        "cost": quantity * D(cost),
        "rejection_reason": "",
        "schedule": [{
            "requested_date": due,
            "confirmed_date": confirmed_on or due,
            "ordered_quantity": quantity,
            "confirmed_quantity": quantity if confirmed is None else D(confirmed),
        }],
    }
    return {**values, **changes}


def order(items, due=DUE):
    return {
        "order": "1",
        "saved_at": datetime(2027, 1, 1, 12, tzinfo=timezone.utc),
        "currency": "USD",
        "net_total": D("1000"),
        "requested_date": due,
        "items": items,
    }


def rules_hit(before, after, due=DUE, settings=SETTINGS):
    """Compare two versions of item 10 and return the names of the rules that fired."""
    new = order({"10": after}, due)
    return [flag["rule"] for flag in find_flags(compare(order({"10": before}), new), new, settings)]


def earlier(days):
    return DUE - timedelta(days=days)


def test_real_order_3842():
    pair = validate(
        SNAPSHOTS / "demo-before-date-2027-02-26.json",
        SNAPSHOTS / "demo-after-qty-12-date-2027-01-29.json",
    )
    flags = find_flags(compare(pair["before"], pair["after"]), pair["after"], SETTINGS)
    assert flags == [
        {"rule": "quantity_change", "item": "10",
         "message": "Quantity changed by +20.0% (limit 10%)."},
        {"rule": "earlier_date", "item": "10",
         "message": "Requested date moved 28 days earlier (limit 7)."},
        {"rule": "quantity_up_and_date_earlier", "item": "10",
         "message": "Quantity went up and the requested date moved earlier."},
        {"rule": "unit_cost_change", "item": "10",
         "message": "Cost per piece changed by +10.2% (limit 5%)."},
    ]


def test_no_change_no_flags():
    assert rules_hit(item(), item()) == []


@pytest.mark.parametrize("quantity, expected", [
    ("110", ["quantity_change"]),    # exactly 10% up
    ("109.9", []),                   # 9.9% up
    ("109.96", []),                  # 9.96% up, which would round to 10.0%
    ("90", ["quantity_change"]),     # exactly 10% down
    ("90.1", []),                    # 9.9% down
])
def test_quantity_limit(quantity, expected):
    assert rules_hit(item(), item(quantity)) == expected


@pytest.mark.parametrize("days, expected", [(7, ["earlier_date"]), (6, []), (-30, [])])
def test_earlier_date_limit(days, expected):
    assert rules_hit(item(), item(due=earlier(days)), due=earlier(days)) == expected


def test_small_increase_with_small_pull_forward_hits_only_the_combined_rule():
    assert rules_hit(item(), item("101", due=earlier(1)), due=earlier(1)) == ["quantity_up_and_date_earlier"]


def test_smaller_quantity_with_earlier_date_is_not_the_combined_rule():
    assert rules_hit(item(), item("99", due=earlier(1)), due=earlier(1)) == []


@pytest.mark.parametrize("cost, expected", [
    ("2.10", ["unit_cost_change"]),   # exactly 5% up
    ("2.098", []),                    # 4.9% up
    ("1.90", ["unit_cost_change"]),   # exactly 5% down
])
def test_unit_cost_limit(cost, expected):
    assert rules_hit(item(), item(cost=cost)) == expected


def test_price_per_piece_change_is_flagged_but_quantity_alone_is_not():
    assert rules_hit(item(), item(price="10.01")) == ["net_price_change"]
    assert "net_price_change" not in rules_hit(item(), item("200"))


def test_rounding_to_cents_is_not_a_price_change():
    """3 pieces for 100.00 and 7 for 233.33 are the same price, rounded to cents."""
    before = item("3", net_amount=D("100.00"))
    assert "net_price_change" not in rules_hit(before, item("7", net_amount=D("233.33")))
    assert "net_price_change" in rules_hit(before, item("7", net_amount=D("233.40")))


def test_added_removed_cancelled_and_replaced():
    new = order({"20": item()})
    flags = find_flags(compare(order({"10": item()}), new), new, SETTINGS)
    assert [(flag["rule"], flag["item"]) for flag in flags] == [("item_added", "20"), ("item_removed", "10")]
    assert rules_hit(item(), item(rejection_reason="50")) == ["item_cancelled"]
    assert rules_hit(item(), item(material="M2")) == ["material_replaced"]


def test_mistyped_header_year():
    """The 2202 slip: the header date is far away and no longer matches the item."""
    assert rules_hit(item(), item(), due=date(2202, 1, 29)) == ["distant_date", "header_date_differs"]


def test_distant_date_limit_is_more_than_two_years():
    on_limit, over = date(2029, 1, 1), date(2029, 1, 2)
    assert rules_hit(item(due=on_limit), item(due=on_limit), due=on_limit) == []
    # the header, the item's requested date and its confirmed date are all too far away
    assert rules_hit(item(due=over), item(due=over), due=over) == ["distant_date"] * 3


@pytest.mark.parametrize("day, expected", [(date(2030, 2, 28), []), (date(2030, 3, 1), ["distant_date"] * 3)])
def test_distant_date_when_saved_on_a_leap_day(day, expected):
    """2030 has no 29 February, so 28 February is the last day within two years."""
    new = order({"10": item(due=day)}, due=day)
    new["saved_at"] = datetime(2028, 2, 29, tzinfo=timezone.utc)
    assert [flag["rule"] for flag in find_flags(compare(new, new), new, SETTINGS)] == expected


def test_confirmation_problems():
    assert rules_hit(item(), item(confirmed="80")) == ["not_fully_confirmed"]
    assert rules_hit(item(), item(confirmed_on=date(2027, 3, 2))) == ["confirmed_late"]


def test_added_item_gets_the_delivery_checks_too():
    new = order({"10": item(), "20": item(confirmed="0")})
    flags = find_flags(compare(order({"10": item()}), new), new, SETTINGS)
    assert [flag["rule"] for flag in flags] == ["item_added", "not_fully_confirmed"]


def test_unknown_and_not_comparable_values_raise_no_limit_flags():
    assert rules_hit(item(), item(cost="9", currency="EUR")) == []
    assert rules_hit(item(), {**item(), "cost": None}) == []


def test_change_from_zero_is_flagged_without_a_percentage():
    old, new = order({"10": item("0")}), order({"10": item()})
    flags = find_flags(compare(old, new), new, SETTINGS)
    assert [flag["message"] for flag in flags] == ["Quantity changed from 0 to 100, so there is no percentage."]


def test_changing_a_limit_changes_the_result():
    assert rules_hit(item(), item("110"), settings={**SETTINGS, "quantity_change_percent": 25}) == []


def test_settings_file_holds_the_approved_limits():
    assert SETTINGS == {
        "quantity_change_percent": 10,
        "requested_date_earlier_days": 7,
        "unit_cost_change_percent": 5,
        "distant_date_years": 2,
    }


@pytest.mark.parametrize("change", [
    {"quantity_change_percent": "ten"},
    {"quantity_change_percent": -1},
    {"quantity_change_percent": True},
    {"distant_date_years": 1.5},
    {"quantity_change_percnt": 10},
])
def test_bad_settings_are_refused(tmp_path, change):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({**SETTINGS, **change}), encoding="utf-8")
    with pytest.raises(ValueError, match="review_rules"):
        load_settings(path)


def test_missing_setting_is_refused(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text('{"quantity_change_percent": 10}', encoding="utf-8")
    with pytest.raises(ValueError, match="distant_date_years"):
        load_settings(path)
