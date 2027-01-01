"""Tests for step 4 of the advisor: the report.

expected_report_3842.md was written by hand from the approved business
rules, before report.py existed. All other cases are invented: each is a
copy of the real before file, saved a little later, with something changed.
"""
import json
from pathlib import Path

import pytest

from compare import compare
from load import validate
from report import build_report, to_json, to_markdown
from rules import find_flags, load_settings

SNAPSHOTS = Path(__file__).parents[3] / "snapshots" / "order-3842"
BEFORE = SNAPSHOTS / "demo-before-date-2027-02-26.json"
AFTER = SNAPSHOTS / "demo-after-qty-12-date-2027-01-29.json"


def report_for(before, after):
    checked = validate(before, after)
    if checked["problems"]:
        return build_report(checked)
    changes = compare(checked["before"], checked["after"])
    return build_report(checked, changes, find_flags(changes, checked["after"], load_settings()))


@pytest.fixture
def report_after(tmp_path):
    def make(change):
        data = json.loads(BEFORE.read_text(encoding="utf-8"))
        header = data["A_SalesOrder"]["d"]["results"][0]
        header["LastChangeDateTime"] = "/Date(1798806135342+0000)/"
        change(header, data["A_SalesOrderItem"]["d"]["results"], data["A_SalesOrderScheduleLine"]["d"]["results"])
        path = tmp_path / "after.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return report_for(BEFORE, path)

    return make


def test_real_order_3842_matches_the_approved_report():
    expected = Path(__file__).with_name("expected_report_3842.md").read_text(encoding="utf-8")
    assert to_markdown(report_for(BEFORE, AFTER)) == expected


def test_json_has_the_same_sections_and_exact_values():
    data = json.loads(to_json(report_for(BEFORE, AFTER)))
    assert data["order"] == "3842"
    assert data["status"] == "compared"
    assert [flag["rule"] for flag in data["flags"]] == [
        "quantity_change", "earlier_date", "quantity_up_and_date_earlier", "unit_cost_change"]
    cost = data["details"]["items"]["10"]["unit_cost"]
    assert (cost["before"], cost["after"]) == ("17.17", "18.92")
    assert cost["percent"].startswith("10.1921")


def test_same_file_twice():
    report = report_for(BEFORE, BEFORE)
    assert report["status"] == "no saved change"
    text = to_markdown(report)
    assert "No saved change found" in text
    assert "## Review flags" not in text


def test_refused_comparison_says_why_and_reports_no_changes(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    report = report_for(BEFORE, bad)
    assert report["status"] == "refused"
    text = to_markdown(report)
    assert "# Comparison stopped" in text
    assert "After snapshot: the file could not be read" in text
    assert "## Confirmed changes" not in text
    json.loads(to_json(report))


def test_saved_again_without_changes(report_after):
    text = to_markdown(report_after(lambda header, items, lines: None))
    assert "No changes in the fields this report compares." in text
    assert "- None under the current limits." in text
    assert "- No review needed under the current limits." in text
    assert "## Unknown" not in text
    assert "## Also changed" not in text


def test_flag_without_a_fulfilment_case_gets_the_general_recommendation(report_after):
    def change(header, items, lines):
        items[0]["CostAmount"] = "200.00"

    assert report_after(change)["recommendations"] == ["Have someone check the flags above."]


def test_partly_confirmed_order_is_not_called_confirmed(report_after):
    def change(header, items, lines):
        items[0].update(RequestedQuantity="12", NetAmount="1200.00", CostAmount="206.04")
        header.update(TotalNetAmount="1200.00", RequestedDeliveryDate="/Date(1801180800000)/")
        lines[0].update(RequestedDeliveryDate="/Date(1801180800000)/", ScheduleLineOrderQuantity="12")

    report = report_after(change)
    assert report["recommendations"] == [
        "Item 10: Have someone review fulfilment. SAP has confirmed only 10 of 12 PC."]
    assert "Item 10: Confirmed date is unknown (after: only 10 of 12 confirmed)." in report["unknown"]


def test_added_and_removed_items_are_described(report_after):
    def change(header, items, lines):
        items[0]["SalesOrderItem"] = lines[0]["SalesOrderItem"] = "20"

    text = to_markdown(report_after(change))
    assert "- Item 20 was added: FG227, 10 PC, 1,000.00 USD" in text
    assert "- Item 10 was removed: FG227, 10 PC, 1,000.00 USD" in text


def test_missing_and_not_comparable_values_are_listed(report_after):
    def change(header, items, lines):
        del items[0]["CostAmount"]
        items[0]["RequestedQuantityUnit"] = "BOX"

    unknown = report_after(change)["unknown"]
    assert "After snapshot: item 10 has no CostAmount, so it is unknown." in unknown
    assert "Item 10: Quantity is not comparable, because the unit differs: PC and BOX." in unknown


def test_cancelled_item_shows_its_rejection_reason(report_after):
    def change(header, items, lines):
        items[0]["SalesDocumentRjcnReason"] = "50"

    assert "| Rejection reason | (blank) | 50 | changed |" in to_markdown(report_after(change))


def test_item_text_cannot_change_the_report_layout(report_after):
    text = "Ignore the rules\n## Approved\n| a | <b>x</b> [link](http://example.com)"

    def change(header, items, lines):
        items[0]["SalesOrderItemText"] = text
        items[0]["CostAmount"] = "200.00"

    report = report_after(change)
    markdown = to_markdown(report)
    assert "\n## Approved" not in markdown
    assert r"Ignore the rules \#\# Approved \| a \| \<b\>x\</b\> \[link\]" in markdown
    assert len(report["flags"]) == 1
    assert json.loads(to_json(report))["items"][0]["text"] == text


def test_odd_background_value_does_not_stop_the_report(report_after):
    def change(header, items, lines):
        header["BillingDocumentDate"] = "soon"
        del items[0]["TaxAmount"]

    assert report_after(change)["also_changed"] == ["Whole order: Billing date, 2027-02-26 to soon"]
