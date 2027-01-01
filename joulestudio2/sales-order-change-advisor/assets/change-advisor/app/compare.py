"""Step 2 of the advisor: work out what differs between two snapshots.

Other code calls one function here, compare(before, after), with the two
cleaned snapshots from load.py. It reports facts only. Deciding which
changes need a review is the job of step 3.

Every compared field gives the same small record:
    before, after   the two values
    status          "changed", "unchanged", "unknown" or "not comparable"
    difference      after minus before (days for dates; negative = earlier)
    percent         the difference as a percentage of before, not rounded
    reason          why a value is unknown or not comparable
"""
from decimal import Decimal


def compare(before, after):
    old, new = before["items"], after["items"]
    currency_block = mismatch("currency", before["currency"], after["currency"])
    return {
        "order": {
            "net_total": record(before["net_total"], after["net_total"], block=currency_block),
            "requested_date": record(before["requested_date"], after["requested_date"]),
        },
        "added": {number: new[number] for number in new if number not in old},
        "removed": {number: old[number] for number in old if number not in new},
        "items": {number: compare_item(old[number], new[number]) for number in old if number in new},
    }


def compare_item(old, new):
    unit_block = mismatch("unit", old["unit"], new["unit"])
    currency_block = mismatch("currency", old["currency"], new["currency"])
    material_block = None if old["material"] == new["material"] else "the material was replaced"
    price_block = material_block or currency_block or unit_block

    def both(calculate, block=None):
        """Run one calculation on the old and the new item, then compare."""
        (before, why_before), (after, why_after) = calculate(old), calculate(new)
        reasons = [f"before: {why_before}"] if why_before else []
        reasons += [f"after: {why_after}"] if why_after else []
        return record(before, after, block, "; ".join(reasons))

    return {
        "material": record(old["material"], new["material"]),
        "rejection_reason": record(old["rejection_reason"], new["rejection_reason"]),
        "cancelled": old["rejection_reason"] == "" and bool(new["rejection_reason"]),
        "quantity": record(old["quantity"], new["quantity"], unit_block),
        "requested_date": both(requested_date),
        "confirmed_date": both(confirmed_date),
        "confirmed_quantity": both(confirmed_quantity, unit_block),
        "net_amount": record(old["net_amount"], new["net_amount"], currency_block),
        "net_price": both(lambda item: per_piece(item, "net_amount"), price_block),
        "unit_cost": both(lambda item: per_piece(item, "cost"), price_block),
    }


def record(before, after, block=None, reason=None):
    """Compare two values and describe the result."""
    result = {"before": before, "after": after, "status": "", "difference": None, "percent": None, "reason": None}
    if before is None or after is None:
        result.update(status="unknown", reason=reason or "a value is missing")
    elif block:
        result.update(status="not comparable", reason=block)
    elif before == after:
        result["status"] = "unchanged"
    else:
        result["status"] = "changed"
        if isinstance(before, Decimal):
            result["difference"] = after - before
            if before != 0:
                result["percent"] = (after - before) * 100 / before
        elif not isinstance(before, str):  # a date
            result["difference"] = (after - before).days
    return result


def mismatch(name, before, after):
    """Explain why two currencies or units can't be compared, or return None."""
    if before is None or after is None:
        return f"the {name} is unknown"
    if before != after:
        return f"the {name} differs: {before} and {after}"
    return None


# Each function below returns two things: the value, and why it is None.

def per_piece(item, field):
    if item[field] is None or item["quantity"] is None:
        return None, "the amount or quantity is missing"
    if item["quantity"] == 0:
        return None, "cannot be calculated, because the quantity is zero"
    return item[field] / item["quantity"], None


def requested_date(item):
    """The earliest date asked for, on lines that order something."""
    dates = [line["requested_date"] for line in item["schedule"] if line["ordered_quantity"] != 0]
    if not dates or None in dates:
        return None, "the schedule lines have no requested date"
    return min(dates), None


def confirmed_quantity(item):
    quantities = [line["confirmed_quantity"] for line in item["schedule"]]
    if not quantities or None in quantities:
        return None, "the schedule lines have no confirmed quantity"
    return sum(quantities), None


def confirmed_date(item):
    """The date by which SAP has confirmed the whole item quantity."""
    total, why = confirmed_quantity(item)
    if why or item["quantity"] is None:
        return None, why or "the quantity is missing"
    if total < item["quantity"]:
        return None, f"only {total} of {item['quantity']} confirmed"

    lines = [line for line in item["schedule"] if line["confirmed_quantity"] != 0]
    if not lines or None in [line["confirmed_date"] for line in lines]:
        return None, "the schedule lines have no confirmed date"
    so_far = 0
    for line in sorted(lines, key=lambda line: line["confirmed_date"]):
        so_far += line["confirmed_quantity"]
        if so_far >= item["quantity"]:
            return line["confirmed_date"], None
