"""The flow: connects the four steps with LangGraph.

    validate -> compare -> review -> explain
        |                               ^
        +---- if there is a problem ----+

LangGraph passes one dictionary, the state, from step to step. Each step
reads what it needs and returns only the entries it adds.
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from compare import compare
from load import validate
from report import build_report
from rules import find_flags, load_settings


class State(TypedDict, total=False):
    before_path: str  # given at the start
    after_path: str
    checked: dict     # added by validate
    changes: dict     # added by compare
    flags: list       # added by review
    report: dict      # added by explain


def validate_step(state):
    return {"checked": validate(state["before_path"], state["after_path"])}


def compare_step(state):
    return {"changes": compare(state["checked"]["before"], state["checked"]["after"])}


def review_step(state):
    return {"flags": find_flags(state["changes"], state["checked"]["after"], load_settings())}


def explain_step(state):
    return {"report": build_report(state["checked"], state.get("changes"), state.get("flags", ()))}


def after_validate(state):
    """Choose the next step: stop comparing if there is a problem."""
    return "explain" if state["checked"]["problems"] else "compare"


def build_graph():
    graph = StateGraph(State)
    graph.add_node("validate", validate_step)
    graph.add_node("compare", compare_step)
    graph.add_node("review", review_step)
    graph.add_node("explain", explain_step)

    graph.add_edge(START, "validate")
    graph.add_conditional_edges("validate", after_validate, ["compare", "explain"])
    graph.add_edge("compare", "review")
    graph.add_edge("review", "explain")
    graph.add_edge("explain", END)
    return graph.compile()


def run_advisor(before_path, after_path):
    """Run the whole flow and return the report."""
    # Keeps order data on this computer, even if LangSmith uploads are switched on.
    with tracing_context(enabled=False):
        state = build_graph().invoke({"before_path": before_path, "after_path": after_path})
    return state["report"]
