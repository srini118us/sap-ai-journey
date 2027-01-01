"""Tests for step 2 of the advisor: compare.

The order 3842 answers were worked out by hand from the SAP output.
All other items here are invented.
"""
from datetime import date
from decimal import Decimal
from pathlib import Path

from compare import compare
from load import validate

SNAPSHOTS = Path(__file__).parents[3] / "snapshots" / "order-3842"
D = Decimal


def line(requested, confirmed, ordered, confirmed_quantity):
    return {
        "requested_date": requested,
        "confirmed_date": confirmed,
        "ordered_quantity": D(ordered),
        "confirmed_quantity": D(confirmed_quantity),
    }


def item(**changes):
    """An invented item: 10 pieces at 100.00, costing 20.00 each."""
    values = {
        "material": "M1",
        "description": "Invented item",
        "quantity": D("10"),
        "unit": "PC",
        "net_amount": D("1000.00"),
        "currency": "USD",
        "cost": D("200.00"),
        "rejection_reason": "",
        "schedule": [line(date(2027, 3, 1), date(2027, 3, 1), "10", "10")],
    }
    return {**values, **changes}


def order(items, **changes):
    values = {"order": "1", "currency": "USD", "net_total": D("1000.00"), "requested_date": date(2027, 3, 1)}
    return {**values, **changes, "items": items}


def compare_items(before, after):
    return compare(order({"10": before}), order({"10": after}))["items"]["10"]


def test_real_order_3842():
    pair = validate(
        SNAPSHOTS / "demo-before-date-2027-02-26.json",
        SNAPSHOTS / "demo-after-qty-12-date-2027-01-29.json",
    )
    changes = compare(pair["before"], pair["after"])
    assert changes["added"] == changes["removed"] == {}
    assert list(changes["items"]) == ["10"]

    total = changes["order"]["net_total"]
    assert (total["before"], total["after"], total["percent"]) == (D("1000.00"), D("1200.00"), D("20"))
    assert changes["order"]["requested_date"]["difference"] == -28

    ten = changes["items"]["10"]
    expected = {  # before, after, difference
        "quantity": (D("10"), D("12"), D("2")),
        "requested_date": (date(2027, 2, 26), date(2027, 1, 29), -28),
        "confirmed_date": (date(2027, 2, 26), date(2027, 1, 29), -28),
        "confirmed_quantity": (D("10"), D("12"), D("2")),
        "net_amount": (D("1000.00"), D("1200.00"), D("200.00")),
        "unit_cost": (D("17.17"), D("18.92"), D("1.75")),
    }
    for field, (before, after, difference) in expected.items():
        assert ten[field]["status"] == "changed", field
        assert (ten[field]["before"], ten[field]["after"], ten[field]["difference"]) == (before, after, difference), field

    assert ten["quantity"]["percent"] == D("20")
    assert round(ten["unit_cost"]["percent"], 1) == D("10.2")
    assert ten["net_price"]["status"] == "unchanged"
    assert ten["net_price"]["after"] == D("100")
    assert ten["material"]["status"] == ten["rejection_reason"]["status"] == "unchanged"
    assert ten["cancelled"] is False


def test_identical_items_have_no_changes():
    result = compare_items(item(), item())
    assert result.pop("cancelled") is False
    assert {change["status"] for change in result.values()} == {"unchanged"}


def test_added_and_removed_items_match_by_number_not_position():
    changes = compare(order({"10": item(), "20": item()}), order({"30": item(), "20": item()}))
    assert list(changes["added"]) == ["30"]
    assert list(changes["removed"]) == ["10"]
    assert list(changes["items"]) == ["20"]


def test_quantity_decrease_is_negative():
    change = compare_items(item(), item(quantity=D("8")))["quantity"]
    assert (change["difference"], change["percent"]) == (D("-2"), D("-20"))


def test_percent_is_not_rounded():
    change = compare_items(item(quantity=D("1000")), item(quantity=D("1099.6")))["quantity"]
    assert change["percent"] == D("9.96")


def test_new_rejection_reason_means_cancelled():
    assert compare_items(item(), item(rejection_reason="50"))["cancelled"] is True
    assert compare_items(item(rejection_reason="50"), item(rejection_reason="50"))["cancelled"] is False


def test_replaced_material_does_not_compare_prices():
    result = compare_items(item(), item(material="M2", net_amount=D("5000.00")))
    assert result["material"]["status"] == "changed"
    assert result["net_price"]["status"] == result["unit_cost"]["status"] == "not comparable"
    assert result["net_price"]["reason"] == "the material was replaced"
    assert result["quantity"]["status"] == "unchanged"


def test_different_currency_blocks_amounts_only():
    result = compare_items(item(), item(currency="EUR", quantity=D("12")))
    for field in ("net_amount", "net_price", "unit_cost"):
        assert result[field]["status"] == "not comparable"
        assert result[field]["percent"] is None
    assert result["net_amount"]["reason"] == "the currency differs: USD and EUR"
    assert result["quantity"]["status"] == "changed"

    changes = compare(order({"10": item()}), order({"10": item()}, currency="EUR"))
    assert changes["order"]["net_total"]["status"] == "not comparable"


def test_different_unit_blocks_quantities_and_prices():
    result = compare_items(item(), item(unit="BOX"))
    for field in ("quantity", "confirmed_quantity", "net_price", "unit_cost"):
        assert result[field]["status"] == "not comparable"
    assert result["net_amount"]["status"] == "unchanged"


def test_missing_value_is_unknown_never_unchanged():
    result = compare_items(item(cost=None), item(cost=None))
    assert result["unit_cost"]["status"] == "unknown"
    assert result["net_price"]["status"] == "unchanged"


def test_zero_quantity_is_not_divided():
    result = compare_items(item(), item(quantity=D("0")))
    assert result["net_price"]["status"] == "unknown"
    assert result["net_price"]["reason"] == "after: cannot be calculated, because the quantity is zero"


def test_change_from_zero_has_no_percentage():
    change = compare_items(item(quantity=D("0")), item())["quantity"]
    assert (change["status"], change["difference"], change["percent"]) == ("changed", D("10"), None)


def test_split_schedule_lines_are_combined():
    """SAP often puts the request on one line and the confirmation on another."""
    split = item(schedule=[
        line(date(2027, 3, 1), None, "10", "0"),
        line(None, date(2027, 3, 9), "0", "10"),
    ])
    result = compare_items(item(), split)
    assert result["requested_date"]["status"] == "unchanged"
    assert (result["confirmed_date"]["after"], result["confirmed_date"]["difference"]) == (date(2027, 3, 9), 8)
    assert result["confirmed_quantity"]["status"] == "unchanged"


def test_dates_with_several_deliveries():
    """Requested date: the earliest. Confirmed date: when the last piece needed is confirmed."""
    several = item(schedule=[
        line(date(2027, 3, 20), date(2027, 3, 25), "4", "4"),
        line(date(2027, 3, 5), date(2027, 3, 5), "6", "6"),
    ])
    result = compare_items(item(), several)
    assert result["requested_date"]["after"] == date(2027, 3, 5)
    assert result["confirmed_date"]["after"] == date(2027, 3, 25)


def test_partly_confirmed_item_has_no_confirmed_date():
    partly = item(schedule=[line(date(2027, 3, 1), date(2027, 3, 1), "10", "8")])
    result = compare_items(item(), partly)
    assert result["confirmed_quantity"]["after"] == D("8")
    assert result["confirmed_date"]["status"] == "unknown"
    assert result["confirmed_date"]["reason"] == "after: only 8 of 10 confirmed"


def test_item_without_schedule_lines_is_unknown():
    result = compare_items(item(), item(schedule=[]))
    for field in ("requested_date", "confirmed_date", "confirmed_quantity"):
        assert result[field]["status"] == "unknown"
