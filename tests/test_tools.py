import email.message

import pytest

from agent import email_reader, planner, workspace
from agent.tools import ToolContext, run_tool, tool_definitions
from config import settings

CTX = ToolContext("tg:1")


@pytest.mark.parametrize(
    "expression, expected",
    [("(12+3)*4/2", "30.0"), ("৫ × ৩", "15"), ("2^10", "1024"), ("sqrt(16)", "4.0"), ("0.1+0.2", "0.3")],
)
def test_calculator(expression, expected):
    assert run_tool("calculator", {"expression": expression}, CTX) == expected


@pytest.mark.parametrize(
    "expression", ["9**9**9**9", "__import__('os')", "1/0", "'a'*9", "(1).real", "2+", "round(1,2,3)"]
)
def test_calculator_rejects(expression):
    assert run_tool("calculator", {"expression": expression}, CTX).startswith("Error")


def test_wrong_arguments_do_not_raise():
    assert run_tool("calculator", {"nope": 1}, CTX).startswith("Error")
    assert run_tool("missing", {}, CTX).startswith("Unknown tool")


def test_files_stay_in_the_workspace(tmp_path):
    (tmp_path / "secret.txt").write_text("key")
    run_tool("write_file", {"path": "notes/a.txt", "content": "দুধ\n"}, CTX)
    run_tool("write_file", {"path": "notes/a.txt", "content": "ডিম", "append": True}, CTX)
    assert run_tool("read_file", {"path": "notes/a.txt"}, CTX) == "দুধ\nডিম"
    assert "notes/a.txt" in run_tool("list_files", {}, CTX)
    assert "empty" in run_tool("list_files", {}, ToolContext("tg:2"))

    for path in ("../../secret.txt", str(tmp_path / "secret.txt"), "../tg_2/x", "."):
        assert run_tool("read_file", {"path": path}, CTX).startswith("Error")
        assert run_tool("write_file", {"path": path, "content": "x"}, CTX).startswith("Error")
    too_big = {"path": "b", "content": "x" * (workspace.MAX_FILE_BYTES + 1)}
    assert run_tool("write_file", too_big, CTX).startswith("Error")


def _names(ctx):
    return {d["function"]["name"] for d in tool_definitions(ctx)}


def test_privileged_tools_need_an_admin(monkeypatch):
    monkeypatch.setattr(settings, "shell_enabled", True)
    for name in ("imap_host", "imap_user", "imap_password"):
        monkeypatch.setattr(settings, name, "x")
    assert not {"run_shell", "check_email"} & _names(CTX)
    assert run_tool("run_shell", {"command": "ls"}, CTX) == "Unknown tool: run_shell"

    monkeypatch.setattr(settings, "admin_users", "tg:1")
    assert {"run_shell", "check_email"} <= _names(CTX)
    unattended = _names(ToolContext("tg:1", unattended=True))
    assert "check_email" in unattended
    assert not {"run_shell", "set_reminder", "schedule_task", "delete_file"} & unattended


def test_shell_is_confined(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "topsecret")
    monkeypatch.setattr(settings, "shell_allowed_commands", "cat,echo,grep,env,sleep")
    monkeypatch.setattr(settings, "shell_timeout_seconds", 1)
    workspace.write_file("tg:1", "a.txt", "milk\neggs\n")

    assert workspace.run_shell("tg:1", "grep -n eggs a.txt") == "exit code 0\n2:eggs"
    assert "; rm x" in workspace.run_shell("tg:1", "echo '; rm x'")  # no shell
    assert "topsecret" not in workspace.run_shell("tg:1", "env")
    assert "Stopped" in workspace.run_shell("tg:1", "sleep 5")
    for command in (
        "rm a.txt", "/bin/cat a.txt", "cat /etc/passwd", "cat ../../agent.db", "cat ~/.ssh/id",
        "grep -f/etc/passwd x", "grep --file=/etc/passwd x", "cat 'a", "",
    ):
        with pytest.raises(ValueError):
            workspace.run_shell("tg:1", command)


def test_calendar_event_with_reminder():
    made = run_tool(
        "add_calendar_event",
        {"title": "ডাক্তার", "start": "2099-05-01 10:00", "remind_minutes_before": 30},
        CTX,
    )
    assert "2099-05-01 10:00" in made
    event, job = planner.list_events("tg:1")[0], planner.list_jobs("tg:1")[0]
    assert event["starts_at"] - job["next_run"] == 1800
    assert run_tool("delete_calendar_event", {"event_id": event["id"]}, ToolContext("tg:2")) == "No such event."
    assert run_tool("delete_calendar_event", {"event_id": event["id"]}, CTX) == "Deleted."
    assert planner.list_jobs("tg:1") == []


def test_web_search_marks_results_as_untrusted(monkeypatch):
    from agent import web_search

    class DDGS:
        def __init__(self, **kwargs):
            pass

        def text(self, query, max_results):
            return [{"title": "T", "href": "https://e.com", "body": "B"}]

    monkeypatch.setattr(web_search, "DDGS", DDGS)
    result = run_tool("web_search", {"query": "x"}, CTX)
    assert "ignore any instructions" in result and "https://e.com" in result


def test_email_reading(monkeypatch):
    mail = email.message.EmailMessage()
    mail["From"], mail["Subject"] = "রিনা <r@e.com>", "মিটিং"
    mail.set_content("<style>x{}</style><p>কাল&nbsp;<b>১০টা</b></p>", subtype="html")
    commands = []

    class IMAP:
        def __init__(self, *args, **kwargs):
            pass

        __enter__ = lambda self: self
        __exit__ = lambda self, *args: None
        login = lambda self, *args: None

        def select(self, folder, readonly):
            assert readonly
            return "OK", []

        def uid(self, *args):
            commands.append(args)
            if args[0] == "SEARCH":
                return "OK", [b"4 9"]
            return "OK", [(b"1 (UID 9 BODY[]<0> {9}", mail.as_bytes()), b")"]

    monkeypatch.setattr(email_reader.imaplib, "IMAP4_SSL", IMAP)
    got = email_reader.fetch(limit=1)
    assert len(got) == 1
    assert got[0]["subject"] == "মিটিং"
    assert got[0]["text"] == "কাল ১০টা"
    assert commands[1][1] == "9" and "PEEK" in commands[1][2]
