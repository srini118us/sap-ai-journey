"""Tests for the A2A server, against answers that were written before its code."""
import json
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

import pytest

import client
import server

HERE = Path(__file__).parent
APP = HERE.parent / "app"
REPORT = (HERE / "expected_report_3842.md").read_text(encoding="utf-8")
CARD = json.loads((HERE / "expected_agent_card.json").read_text(encoding="utf-8"))


def read_expected():
    """Read expected_server_answers.md: questions start with "- ", their answer with "> "."""
    cases, questions = [], []
    for line in (HERE / "expected_server_answers.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("- "):
            questions.append(line[2:])
        elif line.startswith("> ") or line.startswith("Each of these gets the report"):
            cases += [(question, line[2:] if line.startswith("> ") else REPORT) for question in questions]
            questions = []
    return cases


CASES = read_expected()


def test_every_expected_case_is_read():
    assert len(CASES) == 13
    assert sum(expected == REPORT for _, expected in CASES) == 7


@pytest.mark.parametrize("question, expected", CASES)
def test_answers(question, expected):
    assert server.answer(question) == expected


def test_empty_message():
    assert server.answer("") == server.answer("  ") == server.ASK_FOR_NUMBER


def test_folder_without_a_clear_pair_is_left_out(tmp_path):
    shutil.copytree(server.ORDERS / "order-3842", tmp_path / "order-3842")
    extra = next((tmp_path / "order-3842").glob("*-after-*.json"))
    shutil.copy(extra, extra.with_name("demo-after-copy.json"))
    assert server.answer("order 3842", tmp_path) == (
        "I have no saved files for order 3842. I can compare these orders: none.")


def test_bad_limits_are_reported_without_details(monkeypatch, capsys):
    def fail(*paths):
        raise ValueError("limit is not a number")

    monkeypatch.setattr(server, "run_advisor", fail)
    assert server.answer("order 3842") == "The advisor could not finish. The reason is in the server's window."
    assert "limit is not a number" in capsys.readouterr().err


@pytest.fixture(scope="module")
def port():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        number = free.getsockname()[1]
    process = subprocess.Popen([sys.executable, APP / "server.py", "--port", str(number)])
    try:
        for _ in range(150):
            assert process.poll() is None, "the server stopped while starting"
            try:
                get(number, "/.well-known/agent.json")
                break
            except URLError:
                time.sleep(0.2)
        else:
            pytest.fail("the server did not start in time")
        yield number
    finally:
        process.terminate()
        process.wait(timeout=10)


def get(port, path, **headers):
    request = Request(f"http://127.0.0.1:{port}{path}", headers=headers)
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        return json.load(response)


def test_agent_card(port):
    expected = {**CARD, "url": f"http://localhost:{port}/"}
    assert get(port, "/.well-known/agent-card.json") == expected
    asset = (HERE.parent / "asset.yaml").read_text(encoding="utf-8")
    for path in set(re.findall(r"path: (/\S+)", asset)):  # the addresses that asset.yaml promises
        assert get(port, path) == expected


def test_card_uses_the_port_in_the_asset_file():
    asset = (HERE.parent / "asset.yaml").read_text(encoding="utf-8")
    assert server.agent_card(5000).url == CARD["url"]
    assert "port: 5000" in asset


@pytest.mark.parametrize("question, expected", [CASES[0], CASES[5], ("", server.ASK_FOR_NUMBER)])
def test_answers_over_a2a(port, question, expected):
    assert client.ask(question, port) == expected


def test_client_command(port):
    command = [sys.executable, APP / "client.py", "What changed on order 3842?", "--port", str(port)]
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    assert done.stdout == REPORT + "\n"


def test_client_without_a_server():
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))  # taken but not listening, so nothing can answer
        command = [sys.executable, APP / "client.py", "order 3842", "--port", str(unused.getsockname()[1])]
        done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 1
    assert "Is server.py running" in done.stderr


def test_other_host_names_are_refused(port):
    with pytest.raises(HTTPError) as error:
        get(port, "/.well-known/agent.json", Host="example.com")
    assert error.value.code == 400
