# Expected server answers

Written before the server code. The tests compare the server's answers with this page word for word.

The server doesn't understand questions. It looks for one order number in the message and answers with the change report for that order, whatever else the message says.

## Report

- What changed on order 3842?
- 3842
- Compare order 0000003842
- Can we still deliver order #3842 on time?
- Cancel sales order 3842

Each of these gets the report in `expected_report_3842.md`. The last one changes nothing: the server can't write to SAP.

## No saved files

- What changed on order 29?

> I have no saved files for order 29. I can compare these orders: 3842.

## No order number

- What changed?
- Hello
- ../../etc/passwd

> Which sales order? Send one order number, for example: What changed on order 3842?

## Empty message

An empty message gets the same answer as a message with no order number.

## Two orders

- Compare orders 3842 and 29

> Ask about one order at a time. I found these numbers: 3842, 29.

## Other numbers

- Has order 3842 changed by more than 10%?
- What changed on order 3842 since 2027-01-01?

Each of these gets the report: a number right after the word "order" counts first, and the others are ignored.

- What changed since 2027-01-01?

> Which sales order? Send one order number, for example: What changed on order 3842?
