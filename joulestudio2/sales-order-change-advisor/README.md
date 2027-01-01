# Sales Order Change Impact Advisor

Compares two saved versions of one SAP sales order. It lists what changed, flags the changes a person should look at, and writes a short report.

The comparing, calculating and flagging are done by fixed rules in Python, not by an AI model. You can use them in three ways:

| | What it does | AI model | SAP connection |
|---|---|---|---|
| **Joule Work Desktop skill** | Joule reads the current order from SAP, then runs the Python files | Joule | Yes, read-only |
| **Command line** | Compares two saved files. LangGraph runs the steps in order | None | None |
| **A2A server**, a pro-code project for Joule Studio's `jl` tool | Other software sends an order number and gets the report. Uses saved files and the same LangGraph steps | None | None |

None of them changes an order. This is a learning project, not a production tool.

## The Joule Work Desktop skill

```mermaid
flowchart LR
    A[Your question] --> B[Joule reads the order<br>three read-only calls]
    B --> C[Joule saves the rows<br>as a file]
    C --> D[Python compares it with<br>the before file]
    D --> E[Joule shows<br>the report]
```

`joule-work-skill/sales-order-change-advisor/SKILL.md` tells Joule what to read, when to stop, and to show the script's report word for word. `scripts/advise.py` runs the same Python files as the command line, without LangGraph.

### Install it

You need Joule Work Desktop with an MCP connector that can read `API_SALES_ORDER_SRV`. The skill expects the connector's tool to be called `query_odata_service`. If yours has another name, change it in `SKILL.md`. Turn off any connector tools that can write.

1. Make the zip, from this folder: `python joule-work-skill/build_skill.py`. It copies the Python files into `build/sales-order-change-advisor.zip`, so the repository needs only one copy of them.
2. In Joule Work Desktop, open **Extensions > + New > Add Skill > Upload** and choose that zip.
3. Put your "before" file in Joule's working directory. For the demo, that is `demo-before-date-2027-02-26.json`, renamed to `order-3842-before.json`.
4. Ask: *Use the sales-order-change-advisor skill. What changed on sales order 3842 compared with order-3842-before.json?*

A before file has to be saved before the order changes. The skill can't look up old versions in SAP.

### What was tested

The expected report and its check code were written down before the skill ran in Joule. The code is worked out from the report text, so a changed or made-up report doesn't match it.

These were run once each in Joule Work Desktop on 2027-01-01, against a lab S/4HANA system:

| Question | Result | Check code |
|---|---|---|
| What changed on order 3842? | The expected report, with four flags | `ea360902`, as expected |
| What changed on order 3842, using a file with its current values? | "No saved change found", and no flags | `f45db0c2`, as expected |
| What changed on order 29, using the file for order 3842? | It refused to compare them and listed no changes | `dc290ef3`, as expected |

In the order 29 run, Joule added a short explanation of its own below the script's report.

Each was a single run, and order 3842 has only one item, so this doesn't show that it always gets this right.

The code can't show who made a mistake. If Joule copies a value wrongly when it saves the file, the script calculates with the wrong value, and the code will be different from the expected one. With an order that has no expected report, check the saved values against SAP.

## The command line version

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

### Run it

You need Python 3.11 or newer. In PowerShell, from this folder:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe assets\change-advisor\app\run.py snapshots\order-3842\demo-before-date-2027-02-26.json snapshots\order-3842\demo-after-qty-12-date-2027-01-29.json
```

It should say "Comparison finished: 4 review flags." The report is saved as `reports\report.md`, with the same content for programs in `reports\report.json`. See the [expected report](assets/change-advisor/tests/expected_report_3842.md).

To run the tests, including the ones for the skill's zip:

```powershell
.venv\Scripts\python.exe -m pytest assets\change-advisor
```

## The A2A server

```mermaid
flowchart LR
    A[Other software] -- order number --> B[server.py]
    B --> C[The four steps above]
    C -- report --> A
```

A2A is a protocol for programs that talk to agents. The server publishes an *agent card*, which says what it does and how to ask. Then it answers messages.

**It is not an AI agent.** A2A and `jl` call any such program an agent. This one looks for an order number in the message, ignores the rest, and returns the report. "Can we still deliver order 3842?" and "What changed on order 3842?" get the same answer.

### Try it

Install the requirements as above. Then start the server, from this folder:

```powershell
.venv\Scripts\python.exe assets\change-advisor\app\server.py
```

Open http://localhost:5000/.well-known/agent-card.json in a browser to see the card. In a second window, ask a question:

```powershell
.venv\Scripts\python.exe assets\change-advisor\app\client.py "What changed on order 3842?"
```

The server accepts requests only from your own computer. It has no sign-in, so don't open it to a network. It can compare the orders in `snapshots`: one folder per order, with one `-before-` and one `-after-` file.

The [expected answers](assets/change-advisor/tests/expected_server_answers.md) and the [expected card](assets/change-advisor/tests/expected_agent_card.json) were written before the server's code, and the tests compare the server with them.

### What `jl` does here

`jl` is SAP's command-line tool for Joule Studio projects. It made `solution.yaml` and `asset.yaml`, which describe the project. It also checks the project and packs it into a zip:

```powershell
jl solution validate
jl solution build
```

The Python code is not from SAP's agent template. The server uses the open-source [A2A package for Python](https://github.com/a2aproject/a2a-python).

**Nothing here has been deployed to Joule Studio.** Passing the check doesn't show that it could be: the check also passes for an agent without any code. Two things are known to be missing for real use:

- The zip doesn't include the order files, so a deployed copy would answer that it has none.
- There is no sign-in.

The container file, `assets/change-advisor/Dockerfile`, was tried once on Linux with the order files mounted, and returned the expected report.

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
