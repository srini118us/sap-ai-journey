"""Step 4 of the advisor: turn the results into a report.

Other code calls three functions here:
    build_report(checked, changes, flags)   collects everything to be said
    to_markdown(report)                     the version for people
    to_json(report)                         the version for tests and programs

`checked` is the result of validate(). If it has problems, leave out changes
and flags: the report then only says why the comparison stopped.

Every sentence is a fixed template filled with values from earlier steps.
"""
import json
import re

from compare import confirmed_date, confirmed_quantity
from load import SnapshotError, to_time

# field in compare.py, label in the report, how to show it
ITEM_FIELDS = (
    ("material", "Material", "text"),
    ("rejection_reason", "Rejection reason", "text"),
    ("quantity", "Quantity", "quantity"),
    ("requested_date", "Requested date", "date"),
    ("confirmed_date", "Confirmed date", "date"),
    ("confirmed_quantity", "Confirmed quantity", "quantity"),
    ("net_amount", "Net value", "money"),
    ("net_price", "Net price per piece", "money"),
    ("unit_cost", "Cost per piece", "money"),
)
ORDER_FIELDS = (("net_total", "Order total", "money"), ("requested_date", "Header requested date", "date"))
BACKGROUND_LABELS = {
    "BillingDocumentDate": "Billing date", "TaxAmount": "Tax",
    "ItemGrossWeight": "Gross weight", "ItemNetWeight": "Net weight",
    **{f"Subtotal{n}Amount": f"Subtotal {n}" for n in range(1, 7)},
}


def build_report(checked, changes=None, flags=()):
    before, after = checked["before"], checked["after"]
    if checked["problems"]:
        same_time = before and after and before["order"] == after["order"] and before["saved_at"] == after["saved_at"]
        status = "no saved change" if same_time else "refused"
        return {"status": status, "problems": checked["problems"], "notes": checked["notes"]}

    report = {
        "status": "compared",
        "order": after["order"],
        "before_saved": f"{before['saved_at']:%Y-%m-%d %H:%M} UTC",
        "after_saved": f"{after['saved_at']:%Y-%m-%d %H:%M} UTC",
        "order_rows": rows(changes["order"], ORDER_FIELDS, before, after),
        "added": [describe(number, item) for number, item in changes["added"].items()],
        "removed": [describe(number, item) for number, item in changes["removed"].items()],
        "items": [],
        "flags": list(flags),
        "recommendations": recommend(flags, after),
        "unknown": checked["notes"] + not_known("", changes["order"], ORDER_FIELDS),
        "also_changed": also_changed("Whole order", before, after),
        "details": changes,  # exact, unrounded values
    }
    for number, change in changes["items"].items():
        old, new = before["items"][number], after["items"][number]
        item_rows = rows(change, ITEM_FIELDS, old, new)
        if item_rows:
            report["items"].append({
                "item": number,
                "material": new["material"] or "material unknown",
                "text": new["description"] or "none",
                "rows": item_rows,
            })
        report["unknown"] += not_known(f"Item {number}: ", change, ITEM_FIELDS)
        if change["unit_cost"]["status"] == "changed":
            report["unknown"].append(f"Item {number}: Why the cost per piece changed. "
                                     "The snapshots show that it did, not the reason.")
        report["also_changed"] += also_changed(f"Item {number}", old, new)
    return report


def rows(change, fields, old, new):
    """One table row per changed field."""
    result = []
    for field, label, kind in fields:
        entry = change[field]
        # An unchanged price is worth showing when the net value moved: it explains why.
        explains = field == "net_price" and entry["status"] == "unchanged" and change["net_amount"]["status"] == "changed"
        if entry["status"] == "changed" or explains:
            result.append([label, show(entry["before"], kind, old), show(entry["after"], kind, new),
                           show_difference(field, kind, entry)])
    return result


def show(value, kind, source):
    if kind == "money":
        return f"{value:,.2f} {source['currency']}"
    if kind == "quantity":
        return f"{value.normalize():,f} {source['unit']}"
    return str(value) or "(blank)"


def show_difference(field, kind, entry):
    if entry["status"] == "unchanged":
        return "none"
    difference, percent = entry["difference"], entry["percent"]
    if kind == "text":
        return "changed"
    if kind == "date":
        days = abs(difference)
        return f"{days} day{'' if days == 1 else 's'} {'earlier' if difference < 0 else 'later'}"
    text = f"{difference:+,.2f}" if kind == "money" else f"{difference.normalize():+,f}"
    if percent is None or field == "confirmed_quantity":
        return text
    return f"{text} ({percent:+.1f}%)"


def describe(number, item):
    known = [item["material"] or "material unknown"]
    if item["quantity"] is not None:
        known.append(show(item["quantity"], "quantity", item))
    if item["net_amount"] is not None:
        known.append(show(item["net_amount"], "money", item))
    return {"item": number, "summary": ", ".join(known)}


def not_known(prefix, change, fields):
    lines = []
    for field, label, _ in fields:
        if change[field]["status"] == "unknown":
            lines.append(f"{prefix}{label} is unknown ({change[field]['reason']}).")
        elif change[field]["status"] == "not comparable":
            lines.append(f"{prefix}{label} is not comparable, because {change[field]['reason']}.")
    return lines


def recommend(flags, after):
    lines = []
    for flag in flags:
        if flag["rule"] == "quantity_up_and_date_earlier":
            lines.append(f"Item {flag['item']}: Have someone review fulfilment. "
                         + confirmation(after["items"][flag["item"]]))
    if lines:
        return lines
    return ["Have someone check the flags above." if flags else "No review needed under the current limits."]


def confirmation(item):
    """Say what SAP confirmed, and nothing more than that."""
    quantity, _ = confirmed_quantity(item)
    day, _ = confirmed_date(item)
    if day:
        return (f"SAP confirmed all {show(item['quantity'], 'quantity', item)} for {day}, "
                "but this report can't check stock or production capacity.")
    if quantity is not None and quantity < item["quantity"]:
        return f"SAP has confirmed only {quantity.normalize():,f} of {show(item['quantity'], 'quantity', item)}."
    return "The snapshot doesn't show what SAP confirmed."


def also_changed(name, old, new):
    old, new = old["background"], new["background"]
    return [f"{name}: {label}, {plain(old[field])} to {plain(new[field])}"
            for field, label in BACKGROUND_LABELS.items()
            if field in old and field in new and old[field] != new[field]]


def plain(value):
    """Show an SAP date as a normal date, and anything else as it is."""
    try:
        return str(to_time(value, "").date())
    except SnapshotError:
        return str(value)


def to_json(report):
    return json.dumps(report, indent=2, default=str)  # str() writes dates and decimals as text


def to_markdown(report):
    if report["status"] != "compared":
        title = "No saved change" if report["status"] == "no saved change" else "Comparison stopped"
        return "\n".join([f"# {title}", "", *bullets(report["problems"] + report["notes"])]) + "\n"

    lines = [f"# Order {safe(report['order'])}: what changed", "",
             f"Before was last saved {report['before_saved']}, after {report['after_saved']}.", "",
             "## Confirmed changes", ""]
    if report["order_rows"]:
        lines += ["### Whole order", "", *table(report["order_rows"]), ""]
    for word in ("added", "removed"):
        if report[word]:
            lines += [*bullets(f"Item {entry['item']} was {word}: {entry['summary']}" for entry in report[word]), ""]
    for item in report["items"]:
        lines += [f"### Item {safe(item['item'])} ({safe(item['material'])})", "",
                  f"Item text: {safe(item['text'])}", "", *table(item["rows"]), ""]
    if not (report["order_rows"] or report["added"] or report["removed"] or report["items"]):
        lines += ["No changes in the fields this report compares.", ""]

    flags = [f"{'Item ' + flag['item'] if flag['item'] else 'Whole order'}: {flag['message']}" for flag in report["flags"]]
    lines += ["## Review flags", "", *bullets(flags or ["None under the current limits."]), ""]
    lines += ["## Recommendation", "", *bullets(report["recommendations"]), ""]
    if report["unknown"]:
        lines += ["## Unknown", "", *bullets(report["unknown"]), ""]
    if report["also_changed"]:
        lines += ["## Also changed", "", "These are never flagged on their own.", "", *bullets(report["also_changed"]), ""]
    return "\n".join(lines)


def table(rows):
    return ["| What | Before | After | Change |", "|---|---|---|---|",
            *("| " + " | ".join(safe(cell) for cell in row) + " |" for row in rows)]


def bullets(lines):
    return [f"- {safe(line)}" for line in lines]


def safe(text):
    """Keep text from SAP on one line, and stop it from acting as Markdown."""
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", " ".join(str(text).split()))
