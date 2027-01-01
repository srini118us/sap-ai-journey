"""Step 1 of the advisor: read two snapshot files and check them.

Other code calls one function here, validate(before_path, after_path).
It returns a dictionary with:
    before, after   the cleaned snapshots (None if a file is unusable)
    problems        reasons the comparison must stop
    notes           things the report should mention, but that don't stop it
"""
import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

READS = ("A_SalesOrder", "A_SalesOrderItem", "A_SalesOrderScheduleLine")
SAP_DATE = re.compile(r"/Date\((-?\d+)([+-]\d{4})?\)/")
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

# Fields the report lists under "also changed". They are kept as SAP sent them,
# never checked and never flagged.
BACKGROUND = ("BillingDocumentDate", "TaxAmount", "ItemGrossWeight", "ItemNetWeight",
              "Subtotal1Amount", "Subtotal2Amount", "Subtotal3Amount",
              "Subtotal4Amount", "Subtotal5Amount", "Subtotal6Amount")


class SnapshotError(Exception):
    """The snapshot can't be used. The message says why."""


def validate(before_path, after_path):
    result = {"before": None, "after": None, "problems": [], "notes": []}
    for name, path in (("before", before_path), ("after", after_path)):
        label = name.capitalize() + " snapshot"
        try:
            snapshot, notes = load_snapshot(path)
        except SnapshotError as error:
            result["problems"].append(f"{label}: {error}")
        else:
            result[name] = snapshot
            result["notes"] += [f"{label}: {note}" for note in notes]

    before, after = result["before"], result["after"]
    if before and after:
        if before["order"] != after["order"]:
            result["problems"].append(
                f"The snapshots are for different orders: {before['order']} and {after['order']}."
            )
        elif before["saved_at"] == after["saved_at"]:
            result["problems"].append("No saved change found: both snapshots have the same last-saved time.")
        elif before["saved_at"] > after["saved_at"]:
            result["problems"].append("The before snapshot was saved later than the after one. Were the files swapped?")
    return result


def load_snapshot(path):
    """Read one file. Return the cleaned snapshot and a list of notes."""
    headers, item_rows, line_rows = read_rows(path)
    if len(headers) != 1:
        raise SnapshotError(f"expected one order header, found {len(headers)}.")
    header, notes = headers[0], []

    order = required(header, "SalesOrder", "the order header")
    for row in item_rows + line_rows:
        if row.get("SalesOrder") != order:
            raise SnapshotError(f"a row belongs to order {row.get('SalesOrder')}, not {order}.")

    saved_at = to_time(required(header, "LastChangeDateTime", "the order header"), "LastChangeDateTime")
    snapshot = {
        "order": order,
        "saved_at": saved_at,
        "currency": optional(header, "TransactionCurrency", "the order header", notes),
        "net_total": number(header, "TotalNetAmount", "the order header", notes),
        "requested_date": day(header, "RequestedDeliveryDate", "the order header", notes),
        "background": background(header),
        "items": {},
    }

    items = snapshot["items"]
    for row in item_rows:
        item_number = required(row, "SalesOrderItem", "an item")
        where = f"item {item_number}"
        if item_number in items:
            raise SnapshotError(f"{where} appears twice.")
        items[item_number] = {
            "material": optional(row, "Material", where, notes),
            "description": optional(row, "SalesOrderItemText", where, notes),
            "quantity": number(row, "RequestedQuantity", where, notes),
            "unit": optional(row, "RequestedQuantityUnit", where, notes),
            "net_amount": number(row, "NetAmount", where, notes),
            "currency": optional(row, "TransactionCurrency", where, notes),
            "cost": number(row, "CostAmount", where, notes),
            "rejection_reason": optional(row, "SalesDocumentRjcnReason", where, notes),
            "background": background(row),
            "schedule": [],
        }

    for row in line_rows:
        item_number = required(row, "SalesOrderItem", "a schedule line")
        where = f"a schedule line of item {item_number}"
        if item_number not in items:
            raise SnapshotError(f"item {item_number} has schedule lines but was not returned, so the data is incomplete.")
        items[item_number]["schedule"].append({
            "requested_date": day(row, "RequestedDeliveryDate", where, notes),
            "confirmed_date": day(row, "ConfirmedDeliveryDate", where, notes),
            "ordered_quantity": number(row, "ScheduleLineOrderQuantity", where, notes),
            "confirmed_quantity": number(row, "ConfdOrderQtyByMatlAvailCheck", where, notes),
        })

    if not items:
        raise SnapshotError("no items were returned, so there is nothing to compare.")

    amounts = [item["net_amount"] for item in items.values()]
    if snapshot["net_total"] is not None and None not in amounts and sum(amounts) != snapshot["net_total"]:
        notes.append(f"item amounts add up to {sum(amounts)}, but the order total is {snapshot['net_total']}.")
    return snapshot, notes


def read_rows(path):
    """Open the file and return the rows of the three SAP reads."""
    try:
        with open(path, encoding="utf-8-sig") as file:
            data = json.load(file)
    except (OSError, ValueError) as error:
        raise SnapshotError(f"the file could not be read ({error}).") from error

    tables = []
    for name in READS:
        try:
            read = data[name]["d"]
            rows = read["results"]
        except (KeyError, TypeError) as error:
            raise SnapshotError(f"the file has no {name} results.") from error
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise SnapshotError(f"the {name} results are not a list of rows.")
        if "__next" in read:
            raise SnapshotError(f"the file holds only part of {name}; SAP had more rows.")
        tables.append(rows)
    return tables


# Small helpers that read one field each.

def required(row, field, where):
    if not row.get(field):
        raise SnapshotError(f"{where} has no {field}.")
    return row[field]


def optional(row, field, where, notes):
    """Return the value. If the field isn't there at all, note it and return None."""
    if field not in row:
        notes.append(f"{where} has no {field}, so it is unknown.")
        return None
    return row[field]


def background(row):
    return {field: row[field] for field in BACKGROUND if field in row}


def number(row, field, where, notes):
    value = optional(row, field, where, notes)
    if value is None:
        return None
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        result = None
    if result is None or not result.is_finite():
        raise SnapshotError(f"{where} has {field} '{value}', which is not a valid number.")
    return result


def day(row, field, where, notes):
    value = optional(row, field, where, notes)
    return None if value is None else to_time(value, field).date()


def to_time(value, field):
    """Turn SAP's /Date(1801180800000)/, milliseconds since 1970, into a time."""
    match = SAP_DATE.fullmatch(str(value))
    try:
        return EPOCH + timedelta(milliseconds=int(match[1]))
    except (TypeError, OverflowError) as error:
        raise SnapshotError(f"{field} '{value}' is not a valid SAP date.") from error
