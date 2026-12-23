"""Bugs found by trying odd input on the running agent."""
import asyncio
import resource
import threading

import pytest

from agent import planner, workspace
from agent.commands import handle as command
from agent.core import Agent
from agent.gateway import Gateway
from agent.memory import Memory
from agent.tools import ToolContext, run_tool
from config import settings

ctx = ToolContext("tg:1")


@pytest.mark.parametrize("minutes", [1e12, float("inf"), float("nan"), -5, "abc", 1e18])
def test_impossible_reminder_is_not_stored(minutes):
    assert "rror" in run_tool("set_reminder", {"text": "x", "in_minutes": minutes}, ctx)
    assert "rror" in run_tool("set_reminder", {"text": "x", "at": "9999-12-31 23:59"}, ctx)
    assert run_tool("list_reminders", {}, ctx) == "None."


@pytest.mark.parametrize("name, arguments", [
    ("cancel_reminder", {"job_id": 10**30}), ("forget", {"memory_id": "x"}),
    ("write_file", {"path": "x" * 300, "content": "a"}), ("write_file", {"path": "a/b\nc", "content": "a"}),
    ("write_file", {"path": "f.txt/child", "content": "a"}),
    ("add_calendar_event", {"title": "a", "start": "2099-01-01", "remind_minutes_before": -5}),
])
def test_bad_arguments_give_a_readable_error(name, arguments):
    workspace.write_file("tg:1", "f.txt", "x")
    result = run_tool(name, arguments, ctx)
    assert result.startswith("Error: ") and "Errno" not in result


def test_sloppy_arguments_are_accepted():
    job = planner.create_job("tg:1", "reminder", "x", in_minutes=5)
    assert "ancel" in run_tool("cancel_reminder", {"job_id": f"#{job['id']}"}, ctx)
    assert not planner.list_jobs("tg:1")
    assert "Added" in run_tool(
        "add_calendar_event", {"title": "a", "start": "2099-01-01", "remind_minutes_before": ""}, ctx
    )
    assert "rror" not in run_tool("remember", {"fact": "broken \ud800 text"}, ctx)


@pytest.mark.parametrize("expression, expected", [
    ("৳৫০০ + ১,২০,০০০", "120500"), ("10,000+5", "10005"), ("log(100,10)", "2.0"), ("max(1,200)", "200"),
    ("(-1)**0.5", None), ("1e308*10", None), ("10**1000*10**1000", None),
])
def test_calculator_edges(expression, expected):
    result = run_tool("calculator", {"expression": expression}, ctx)
    assert result == expected if expected else result.startswith("Error")


def test_odd_commands():
    command("tg:1", "/lang en")
    for text in ("/switch 99999999999999999999", "/switch ²", "/forget 99999999999999999999", "/cancel ²"):
        assert command("tg:1", text)
    command("tg:1", "/new\nTrip")
    assert Memory("tg:1").sessions()[0]["title"] == "Trip"
    assert "/new" in command("tg:1", "/help\nfoo")
    assert command("tg:1", "/tz asia/dhaka").endswith("Asia/Dhaka")
    assert command("tg:1", "/tz kolkata").endswith("Asia/Kolkata")


def test_shell_is_bounded_and_cannot_write(monkeypatch):
    monkeypatch.setattr(settings, "shell_enabled", True)
    workspace.write_file("tg:1", "a", "x" * 199_000)
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert "stopped, the output" in workspace.run_shell("tg:1", "cat " + "a " * 2000)
    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before < 50_000  # KB
    for text in ("uniq a b", "date -s 2020-01-01", "date -us 2020-01-01", "wc --files0-from=a", "wc --files0-f=a"):
        with pytest.raises(ValueError):
            workspace.run_shell("tg:1", text)
    assert "exit code 0" in workspace.run_shell("tg:1", "date -Iseconds")
    monkeypatch.setattr(settings, "shell_timeout_seconds", 1)
    workspace.write_file("tg:1", "small", "hi")
    assert workspace.run_shell("tg:1", "tail -f small").startswith("Stopped after 1")
    assert not [t for t in threading.enumerate() if isinstance(t, threading.Timer)]


def test_failed_summary_is_not_retried_after_every_message(llm, monkeypatch):
    tries = []
    monkeypatch.setattr(Agent, "compact_memory", lambda self: tries.append(1) or 1 / 0)

    async def talk():
        gateway = Gateway()
        for _ in range(5):
            await gateway.handle("tg:1", "hi")
            await asyncio.sleep(0.05)

    asyncio.run(talk())
    assert len(tries) == 1
