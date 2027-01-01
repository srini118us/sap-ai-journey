# Sales Order Change Impact Advisor

Compares two saved versions of one SAP sales order. It lists what changed, flags the changes a person should look at, and writes a short report.

It is a rules-based workflow built with Python and LangGraph. It has no AI model and no SAP connection: it reads two JSON files and never changes an order. This is a learning project, not a production tool.

## How it works

```mermaid
flowchart LR
    A[Validate] --> B[Compare]
    B --> C[Review rules]
    C --> D[Explain]
    A -- problem found --> D
```

| Step | File in `assets/change-advisor/app/` | What it does |
|---|---|---|
| Validate | `load.py` | Checks that both files are complete and belong to the same order |
| Compare | `compare.py` | Works out the differences |
| Review rules | `rules.py` | Checks the changes against the limits |
| Explain | `report.py` | Writes the report from fixed sentences |

`graph.py` connects the steps, and `run.py` is the command you type.

## Run it

You need Python 3.11 or newer. In PowerShell, from this folder:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe assets\change-advisor\app\run.py snapshots\order-3842\demo-before-date-2027-02-26.json snapshots\order-3842\demo-after-qty-12-date-2027-01-29.json
```

It should say "Comparison finished: 4 review flags." The report is saved as `reports\report.md`, with the same content for programs in `reports\report.json`. See the [expected report](assets/change-advisor/tests/expected_report_3842.md).

To run the tests:

```powershell
.venv\Scripts\python.exe -m pytest assets\change-advisor
```

## What gets flagged

These limits are in `assets/change-advisor/app/review_rules.json`, so you can change them without touching code:

| Change | Limit |
|---|---|
| Quantity | 10% or more, up or down |
| Requested date | 7 or more days earlier |
| Cost per piece | 5% or more, up or down |
| Requested date far in the future | More than 2 years after the order was last saved |

It also flags:

- a higher quantity together with an earlier date, whatever the size
- added, removed or cancelled items, and replaced materials
- a changed net price per piece
- a header date that differs from the items
- items that SAP has not fully confirmed, or has confirmed late

The limits were chosen for this demo. They are not SAP recommendations.

## The data

Order 3842 is demo data from a lab system. Its quantity and date were changed by hand for this test. The two snapshots were transcribed from connector output, so they are not exact copies of SAP output. The server address, user name and phone number are masked. The tests also use invented variations of this order.

## What it can't tell you

- Whether there is enough stock or production capacity. It only repeats what SAP confirmed.
- Why something changed. In the demo, the cost per piece rose, and the snapshots don't show the reason.
- Anything that needs currency or unit conversion. It says "not comparable" instead.

## Joule Studio

`solution.yaml` and `asset.yaml` were made with `jl`, SAP's Joule Studio command-line tool, and pass its offline check:

```powershell
jl solution validate
```

**This does not mean it can be deployed.** The check looks at the two description files, and it also passes for an empty agent. `asset.yaml` describes an agent that other software can call over A2A, SAP's choice of protocol for talking to agents. The server that would answer those calls is not written yet. Nothing here has run in Joule Studio.
