"""Tests for the whole advisor: the LangGraph flow and the command."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import graph
import run

HERE = Path(__file__).parent
SNAPSHOTS = HERE.parents[2] / "snapshots" / "order-3842"
BEFORE = SNAPSHOTS / "demo-before-date-2027-02-26.json"
AFTER = SNAPSHOTS / "demo-after-qty-12-date-2027-01-29.json"
EXPECTED = (HERE / "expected_report_3842.md").read_text(encoding="utf-8")


def steps_taken(before, after):
    flow = graph.build_graph()
    return [name for update in flow.stream({"before_path": before, "after_path": after}) for name in update]


def test_good_pair_runs_all_four_steps():
    assert steps_taken(BEFORE, AFTER) == ["validate", "compare", "review", "explain"]


def test_bad_pair_skips_to_the_explanation():
    assert steps_taken(AFTER, BEFORE) == ["validate", "explain"]


def test_command_writes_the_approved_report(tmp_path, capsys):
    assert run.main([str(BEFORE), str(AFTER), "--out", str(tmp_path / "new" / "folder")]) == 0
    folder = tmp_path / "new" / "folder"
    assert (folder / "report.md").read_text(encoding="utf-8") == EXPECTED
    assert len(json.loads((folder / "report.json").read_text(encoding="utf-8"))["flags"]) == 4
    assert "4 review flags" in capsys.readouterr().out


def test_command_works_from_any_folder(tmp_path):
    command = [sys.executable, str(HERE.parent / "app" / "run.py"), str(BEFORE), str(AFTER)]
    done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "reports" / "report.md").read_text(encoding="utf-8") == EXPECTED


def test_refused_comparison_still_writes_a_report_and_signals_failure(tmp_path, capsys):
    assert run.main([str(AFTER), str(BEFORE), "--out", str(tmp_path)]) == 1
    assert "# Comparison stopped" in (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "stopped" in capsys.readouterr().out


def test_same_file_twice_is_not_a_failure(tmp_path, capsys):
    assert run.main([str(BEFORE), str(BEFORE), "--out", str(tmp_path)]) == 0
    assert "No saved change" in capsys.readouterr().out


def test_bad_limits_give_a_clear_message(tmp_path, capsys, monkeypatch):
    def broken():
        raise ValueError("review_rules: quantity_change_percent can't be 'ten'")

    monkeypatch.setattr(graph, "load_settings", broken)
    assert run.main([str(BEFORE), str(AFTER), "--out", str(tmp_path)]) == 2
    assert "can't be 'ten'" in capsys.readouterr().out
    assert not (tmp_path / "report.md").exists()


@pytest.mark.parametrize("name", ["LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2"])
def test_order_data_is_never_sent_to_a_tracing_service(monkeypatch, name):
    """LangGraph can upload every step to LangSmith if the computer is set up for it."""
    from langsmith import utils

    utils.get_env_var.cache_clear()
    monkeypatch.setenv(name, "true")
    assert utils.tracing_is_enabled()  # the computer asks for uploads
    seen = []
    original = graph.validate
    monkeypatch.setattr(graph, "validate", lambda *paths: seen.append(utils.tracing_is_enabled()) or original(*paths))
    graph.run_advisor(BEFORE, AFTER)
    utils.get_env_var.cache_clear()
    assert seen == [False]
