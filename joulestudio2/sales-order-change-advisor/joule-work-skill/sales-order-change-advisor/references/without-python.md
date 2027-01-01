# When Python can't run

Start the report with: "Calculated by Joule without the script. Check the numbers before you use them." Don't show a check code.

## Stop without comparing if

- the two files are for different orders
- the last-saved times (`LastChangeDateTime`) are the same: say "No saved change found"
- the before file was saved later than the live order
- there isn't exactly one order header, or there are no items
- a schedule line belongs to an item that is missing

## Work out, for each item in both files

Dates such as `/Date(1801180800000)/` are milliseconds since 1970-01-01, in UTC.

| Value | How |
|---|---|
| Quantity | `RequestedQuantity` |
| Requested date | Earliest `RequestedDeliveryDate` of its schedule lines that order more than zero |
| Confirmed quantity | Sum of `ConfdOrderQtyByMatlAvailCheck` of its schedule lines |
| Confirmed date | Latest `ConfirmedDeliveryDate`, but only if the whole quantity is confirmed |
| Net price per piece | `NetAmount` divided by `RequestedQuantity` |
| Cost per piece | `CostAmount` divided by `RequestedQuantity` |
| Change in % | (after - before) divided by before, times 100 |

Show each calculation with its numbers. Write "unknown" for a missing value, "not comparable" if the currency or unit differs, and "cannot be calculated" if you would divide by zero.

## Flag

1. Quantity changed by 10% or more, up or down
2. Requested date is 7 or more days earlier
3. Quantity went up and the requested date is earlier, whatever the size: recommend a fulfilment review
4. Cost per piece changed by 5% or more, up or down
5. Requested date is more than 2 years after the order was last saved
6. Item added, removed or cancelled (`SalesDocumentRjcnReason` is filled), or its material replaced
7. Net price per piece changed by a cent or more
8. Header requested date differs from the item's requested date
9. Item isn't fully confirmed, or is confirmed later than requested

## Report sections, in this order

Confirmed changes, Review flags, Recommendation, Unknown. SAP's confirmation is a fact that you may repeat. Never say that there is enough stock or capacity, and never give a reason for a cost change.
