"""Tests for the Joule Work Desktop skill, run from the zip that gets uploaded.

The check codes were written down before the skill ran in Joule.
"""
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2]
SNAPSHOTS = LAB / "snapshots" / "order-3842"
BEFORE = SNAPSHOTS / "demo-before-date-2027-02-26.json"
AFTER = SNAPSHOTS / "demo-after-qty-12-date-2027-01-29.json"
EXPECTED = (HERE / "expected_report_3842.md").read_text(encoding="utf-8")

sys.path.insert(0, str(LAB / "joule-work-skill"))
from build_skill import build  # noqa: E402


@pytest.fixture
def skill(tmp_path):
    with zipfile.ZipFile(build(tmp_path)) as file:
        file.extractall(tmp_path)
    return tmp_path / "sales-order-change-advisor"


def run_skill(skill, before, after):
    out = skill.parent / "report.md"
    # -S leaves out installed packages, as on a computer with only Python
    command = [sys.executable, "-S", skill / "scripts" / "advise.py", before, after, "--out", out]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    assert out.read_text(encoding="utf-8") == done.stdout
    return done.stdout


def test_changed_order_gives_the_approved_report(skill):
    text = run_skill(skill, BEFORE, AFTER)
    assert text == f"{EXPECTED}\nCheck code: ea360902\n"


def test_unchanged_order_reports_no_change(skill):
    text = run_skill(skill, AFTER, AFTER)
    assert "No saved change found" in text
    assert "Check code: f45db0c2" in text


def test_other_order_is_refused(skill, tmp_path):
    other = tmp_path / "order-29.json"
    other.write_text(AFTER.read_text(encoding="utf-8").replace("3842", "29"), encoding="utf-8")
    text = run_skill(skill, BEFORE, other)
    assert "Check code: dc290ef3" in text
    assert "## Confirmed changes" not in text


def test_wrong_cost_changes_the_check_code(skill, tmp_path):
    wrong = json.loads(AFTER.read_text(encoding="utf-8"))
    wrong["A_SalesOrderItem"]["d"]["results"][0]["CostAmount"] = "206.04"
    path = tmp_path / "wrong.json"
    path.write_text(json.dumps(wrong), encoding="utf-8")
    assert "ea360902" not in run_skill(skill, BEFORE, path)
