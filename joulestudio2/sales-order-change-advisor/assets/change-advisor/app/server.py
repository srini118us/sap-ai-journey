"""The A2A server: lets other software ask the advisor about an order.

    python server.py

A2A is a protocol for programs that talk to agents. This server has two parts:
    the agent card    a description that anyone can read before asking
    the answer        the change report for the order number in the message

It uses no AI model. It looks for one order number and ignores the rest of the
message. It only reads the order folders it finds at the start of each answer,
so a message can't make it open another file.
"""
import argparse
import re
import sys
import warnings
from pathlib import Path

# The A2A package uses an older name from its web library. That is harmless here.
warnings.filterwarnings("ignore", message="'HTTP_413")

import uvicorn
from a2a.server.agent_execution import AgentExecutor
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill, UnsupportedOperationError
from a2a.utils import new_agent_text_message
from a2a.utils.errors import ServerError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from graph import run_advisor
from report import to_markdown

ORDERS = Path(__file__).resolve().parents[3] / "snapshots"
NUMBER = r"#?[0-9]{1,10}(?![0-9]|-[0-9])"
AFTER_ORDER = re.compile(rf"\borders?\s*(?:number|no\.?)?[\s:]*({NUMBER}(?:\s*(?:,|and|&)\s*{NUMBER})*)", re.IGNORECASE)
ASK_FOR_NUMBER = "Which sales order? Send one order number, for example: What changed on order 3842?"


def find_orders(message):
    """Return the order numbers in a message, without repeats or leading zeros."""
    found = AFTER_ORDER.findall(message)
    if not found and re.fullmatch(NUMBER, message.strip()):
        found = [message]
    numbers = re.findall(r"[0-9]+", " ".join(found))
    return list(dict.fromkeys(number.lstrip("0") or "0" for number in numbers))


def saved_orders(folder):
    """Find the folders that hold one before file and one after file."""
    saved = {}
    for path in sorted(Path(folder).glob("order-*")):
        before, after = list(path.glob("*-before-*.json")), list(path.glob("*-after-*.json"))
        if len(before) == len(after) == 1:
            saved[path.name.removeprefix("order-")] = (before[0], after[0])
    return saved


def answer(message, folder=ORDERS):
    """Return the whole answer to one message."""
    orders = find_orders(message)
    if not orders:
        return ASK_FOR_NUMBER
    if len(orders) > 1:
        return f"Ask about one order at a time. I found these numbers: {', '.join(orders)}."
    saved = saved_orders(folder)
    if orders[0] not in saved:
        return (f"I have no saved files for order {orders[0]}. "
                f"I can compare these orders: {', '.join(saved) or 'none'}.")
    try:
        return to_markdown(run_advisor(*saved[orders[0]]))
    except (OSError, ValueError) as error:  # such as a bad limits file
        print(f"The advisor could not finish: {error}", file=sys.stderr)
        return "The advisor could not finish. The reason is in the server's window."


class Advisor(AgentExecutor):
    """Connects answer() to the A2A package, which calls execute() for each message."""

    def __init__(self, folder):
        self.folder = folder

    async def execute(self, context, event_queue):
        text = answer(context.get_user_input(), self.folder)
        await event_queue.enqueue_event(new_agent_text_message(text, context.context_id, context.task_id))

    async def cancel(self, context, event_queue):
        raise ServerError(error=UnsupportedOperationError())  # answers are immediate: nothing to cancel


def agent_card(port):
    return AgentCard(
        name="change-advisor",
        description="Compares two saved versions of an SAP sales order with fixed rules and returns a report of "
                    "what changed and what to review. It uses no AI model, has no SAP connection and never "
                    "changes an order.",
        version="1.0.0",
        url=f"http://localhost:{port}/",
        capabilities=AgentCapabilities(streaming=False),
        default_input_modes=["text/plain"],
        default_output_modes=["text/markdown"],
        skills=[AgentSkill(
            id="compare-order",
            name="Compare a sales order",
            description="Send a message with one sales order number. The answer is the change report for that "
                        "order, if its before and after files are saved.",
            tags=["sales order", "change review", "read-only"],
            examples=["What changed on order 3842?"],
        )],
    )


def build_app(port, only_this_computer=True, folder=ORDERS):
    handler = DefaultRequestHandler(agent_executor=Advisor(folder), task_store=InMemoryTaskStore())
    app = A2AStarletteApplication(agent_card=agent_card(port), http_handler=handler).build()
    if only_this_computer:
        # Refuses requests that reach this computer under another name, such as from a web page.
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    return app


def main():
    parser = argparse.ArgumentParser(description="Start the advisor's A2A server.")
    parser.add_argument("--host", default="127.0.0.1", help="127.0.0.1 (the default) accepts only this computer")
    parser.add_argument("--port", type=int, default=5000)
    options = parser.parse_args()
    print(f"Agent card: http://localhost:{options.port}/.well-known/agent-card.json")
    print("Press Ctrl+C to stop.", flush=True)
    app = build_app(options.port, only_this_computer=options.host == "127.0.0.1")
    uvicorn.run(app, host=options.host, port=options.port, log_level="warning")


if __name__ == "__main__":
    main()
