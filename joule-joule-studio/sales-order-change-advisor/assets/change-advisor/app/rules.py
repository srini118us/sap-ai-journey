"""Step 3 of the advisor: decide which changes a person should review.

Other code calls find_flags(changes, after, settings):
    changes    the result of compare.py
    after      the cleaned after snapshot, for checks on the order as it is now
    settings   the limits, read from review_rules.json by load_settings()

It returns a list of flags. Each flag names the rule, the item (None for
the order header) and a message with the numbers behind it.
"""
import json
from decimal import Decimal
from pathlib import Path

from compare import confirmed_date, confirmed_quantity, requested_date

SETTINGS_FILE = Path(__file__).with_name("review_rules.json")
WHOLE_NUMBERS = {"requested_date_earlier_days", "distant_date_years"}
SETTING_NAMES = WHOLE_NUMBERS | {"quantity_change_percent", "unit_cost_change_percent"}


def load_settings(path=SETTINGS_FILE):
    """Read the limits. Refuse a file with a missing, misspelled or bad one."""
    with open(path, encoding="utf-8-sig") as file:
        settings = json.load(file, parse_float=Decimal)
    wrong_names = SETTING_NAMES ^ set(settings)  # names in one set but not both
    if wrong_names:
        raise ValueError(f"review_rules: missing or unknown setting: {', '.join(sorted(wrong_names))}")
    for name, value in settings.items():
        allowed = int if name in WHOLE_NUMBERS else (int, Decimal)
        if isinstance(value, bool) or not isinstance(value, allowed) or not value > 0:
            raise ValueError(f"review_rules: {name} can't be {value!r}")
    return settings


def find_flags(changes, after, settings):
    flags = [flag("item_added", number, "Item was added.") for number in changes["added"]]
    flags += [flag("item_removed", number, "Item was removed.") for number in changes["removed"]]
    flags += check_distant(None, "Header requested date", after["requested_date"], after, settings)
    for number, change in changes["items"].items():
        flags += check_changes(number, change, settings)
    for number, item in after["items"].items():
        if not item["rejection_reason"]:  # a cancelled item won't be delivered
            flags += check_delivery(number, item, after, settings)
    return flags


def check_changes(number, change, settings):
    """Rules about what changed on an item that is in both snapshots."""
    flags = []
    if change["cancelled"]:
        flags.append(flag("item_cancelled", number, "Item was cancelled: it now has a rejection reason."))
    if change["material"]["status"] == "changed":
        old, new = change["material"]["before"], change["material"]["after"]
        flags.append(flag("material_replaced", number, f"Material was replaced: {old} became {new}."))

    flags += check_percent("quantity_change", number, "Quantity", change["quantity"],
                           settings["quantity_change_percent"])

    days_earlier = -(change["requested_date"]["difference"] or 0)
    limit = settings["requested_date_earlier_days"]
    if days_earlier >= limit:
        flags.append(flag("earlier_date", number,
                          f"Requested date moved {days_earlier} days earlier (limit {limit})."))
    if (change["quantity"]["difference"] or 0) > 0 and days_earlier > 0:
        flags.append(flag("quantity_up_and_date_earlier", number,
                          "Quantity went up and the requested date moved earlier."))

    flags += check_percent("unit_cost_change", number, "Cost per piece", change["unit_cost"],
                           settings["unit_cost_change_percent"])
    price = change["net_price"]
    if price["status"] == "changed":
        # SAP rounds amounts to cents, which can shift a price per piece very slightly.
        rounding = Decimal("0.005") / change["quantity"]["before"] + Decimal("0.005") / change["quantity"]["after"]
        if abs(price["difference"]) > rounding:
            flags.append(flag("net_price_change", number,
                              f"Net price per piece changed from {price['before']:.4f} to {price['after']:.4f}."))
    return flags


def check_percent(rule, number, name, change, limit):
    """Flag a change, up or down, that reaches the limit."""
    if change["status"] != "changed":
        return []
    percent = change["percent"]
    if percent is None:
        return [flag(rule, number, f"{name} changed from 0 to {change['after']}, so there is no percentage.")]
    if abs(percent) >= limit:
        return [flag(rule, number, f"{name} changed by {percent:+.1f}% (limit {limit}%).")]
    return []


def check_delivery(number, item, after, settings):
    """Rules about the dates and confirmations of an item as it is now."""
    requested, _ = requested_date(item)
    confirmed, _ = confirmed_date(item)
    quantity, _ = confirmed_quantity(item)

    flags = check_distant(number, "Requested date", requested, after, settings)
    flags += check_distant(number, "Confirmed date", confirmed, after, settings)
    if requested and after["requested_date"] and requested != after["requested_date"]:
        flags.append(flag("header_date_differs", number,
                          f"Header requested date {after['requested_date']} differs from the item's {requested}."))
    if quantity is not None and item["quantity"] is not None and quantity < item["quantity"]:
        flags.append(flag("not_fully_confirmed", number,
                          f"SAP confirmed only {quantity} of {item['quantity']}."))
    if requested and confirmed and confirmed > requested:
        flags.append(flag("confirmed_late", number,
                          f"Confirmed date {confirmed} is later than the requested date {requested}."))
    return flags


def check_distant(number, name, value, after, settings):
    years = settings["distant_date_years"]
    saved = after["saved_at"].date()
    # Comparing (year, month, day) avoids trouble when the order was saved on 29 February.
    if value and (value.year, value.month, value.day) > (saved.year + years, saved.month, saved.day):
        return [flag("distant_date", number,
                     f"{name} {value} is more than {years} years after the order was last saved.")]
    return []


def flag(rule, item, message):
    return {"rule": rule, "item": item, "message": message}
