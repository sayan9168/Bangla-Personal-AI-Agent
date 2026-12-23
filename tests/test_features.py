"""Links between accounts, media, web pages, lists, briefing, fallback model."""
import asyncio
import io
import zipfile
from types import SimpleNamespace

import httpx
import openai
import pytest

from agent import briefing, db, documents, lists, llm as llm_module, media, planner, users
from agent import vector_store, weather, webpage, workspace
from agent.commands import handle as command
from agent.gateway import Gateway
from agent.media import Attachment
from agent.tools import ToolContext, run_tool
from config import settings

FORECAST = {  # shape of a real answer
    "place": "Kolkata, India",
    "current": {"temperature_2m": 23.7, "apparent_temperature": 24.5, "relative_humidity_2m": 54,
                "weather_code": 3, "wind_speed_10m": 3.4},
    "daily": {"time": ["2026-12-23"], "weather_code": [61], "temperature_2m_max": [23.9],
              "temperature_2m_min": [16.4], "precipitation_probability_max": [None]},
}


def attachment(data, mime, name="file", size=None):
    async def load():
        return data

    return Attachment(name, mime, load, size)


def ask(address, text="", file=None, gateway=None):
    return asyncio.run((gateway or Gateway()).handle(address, text, attachment=file))


# --- linked accounts ------------------------------------------------------


def link(first, second):
    code = ask(first, "/link").split("/link ")[1].split()[0]
    assert code in ask(second, f"/link {code}")  # asks for confirmation first
    assert users.resolve(second) == second
    return ask(second, f"/link {code.lower()} yes")


def test_link_moves_data(llm, monkeypatch):
    monkeypatch.setattr(settings, "allowed_users", "tg:1,wa:911")
    command("tg:1", "/lang en")
    ask("tg:1", "/remember my cat is Mini")
    ask("wa:911", "/todo milk")
    ask("wa:911", "/remember my dog is Tom")
    ask("wa:911", "/briefing 08:00")
    ask("tg:1", "/briefing 07:00")
    workspace.write_file("wa:911", "a.txt", "from whatsapp")

    link("tg:1", "wa:911")
    assert "milk" in ask("tg:1", "/todo")
    assert {m["content"] for m in vector_store.list_facts("tg:1")} == {"my cat is Mini", "my dog is Tom"}
    assert "dog" in vector_store.search("tg:1", "dog Tom")[0]["content"]
    assert workspace.read_file("tg:1", "from_wa_911/a.txt") == "from whatsapp"
    assert [j["cron"] for j in planner.list_jobs("tg:1")] == ["0 7 * * *"]
    ask("wa:911", "/spent 50 tea")
    assert lists.expense_report("tg:1")["total"] == 5000
    assert "tg:1" in ask("wa:911", "/id") and "wa:911" in ask("tg:1", "/id")

    assert ask("tg:1", "/unlink").startswith("This is the main")
    ask("wa:911", "/unlink")
    assert users.resolve("wa:911") == "wa:911"
    assert "milk" not in ask("wa:911", "/todo") and "milk" in ask("tg:1", "/todo")


def test_link_codes_expire_and_work_once(monkeypatch):
    command("tg:1", "/lang en")
    command("tg:2", "/lang en")
    code = users.link_codes.create("tg:1")
    assert "already" in command("tg:1", f"/link {code} yes")
    clock = users.time.monotonic
    monkeypatch.setattr(users.time, "monotonic", lambda: clock() + 601)
    assert command("tg:2", f"/link {code} yes").startswith("Wrong")


def test_removed_address_loses_access_even_when_linked(llm, monkeypatch):
    monkeypatch.setattr(settings, "allowed_users", "tg:1,wa:911")
    link("tg:1", "wa:911")
    assert ask("wa:911", "hi")
    monkeypatch.setattr(settings, "allowed_users", "tg:1")
    assert ask("wa:911", "hi") is None
    assert users.is_allowed("tg:1")


def test_proactive_messages_go_to_the_address_used_last(monkeypatch):
    monkeypatch.setattr(settings, "allowed_users", "tg:1,wa:911")
    gateway, sent, broken = Gateway(), [], set()

    def sender(prefix):
        async def send(address, text):
            if prefix in broken:
                raise RuntimeError("down")
            sent.append(address)
        return send

    for prefix in ("tg", "wa", "web"):
        gateway.register_sender(prefix, sender(prefix))
    for i, address in enumerate(("tg:1", "wa:911", "web:admin")):
        users.touch(address)
        db.execute("UPDATE channels SET user_id = 'tg:1', last_used = ? WHERE id = ?", i, address)

    asyncio.run(gateway.send("tg:1", "x"))
    broken.add("wa")
    asyncio.run(gateway.send("tg:1", "x"))
    broken.add("tg")
    asyncio.run(gateway.send("tg:1", "x"))
    assert sent == ["wa:911", "tg:1", "web:admin"]  # the dashboard only as a last resort


# --- voice, photos, documents ---------------------------------------------


@pytest.fixture
def groq(monkeypatch):
    """Records what would be sent to Groq."""
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "k")
    sent = []

    class Client:
        def __init__(self, **kwargs):
            self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self.hear))
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.see))

        def hear(self, **kwargs):
            sent.append(kwargs)
            return SimpleNamespace(text=" কাল বাজার যাব ")

        def see(self, **kwargs):
            sent.append(kwargs)
            message = SimpleNamespace(content="<think>hm</think>A bill of 500", tool_calls=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    monkeypatch.setattr(media, "OpenAI", Client)
    monkeypatch.setattr(llm_module, "OpenAI", Client)
    return sent


def test_voice_message(llm, groq):
    llm.replies = ["ঠিক আছে"]
    reply = ask("tg:1", file=attachment(b"ogg", "audio/ogg; codecs=opus", "voice.ogg"))
    assert reply == "🎤 “কাল বাজার যাব”\n\nঠিক আছে"
    assert llm.requests[0]["messages"][-1]["content"] == "কাল বাজার যাব"
    assert groq[0]["model"] == "whisper-large-v3-turbo" and groq[0]["file"][0] == "voice.ogg"
    assert "language" not in groq[0]
    command("tg:1", "/lang banglish")
    ask("tg:1", file=attachment(b"x", "audio/mp4", "a.m4a"))
    assert groq[1]["language"] == "bn"


def test_photo_with_question(llm, groq):
    ask("tg:1", "মোট কত?", attachment(b"\xff\xd8", "image/jpeg"))
    parts = groq[0]["messages"][0]["content"]
    assert "মোট কত?" in parts[0]["text"]
    assert parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    message = llm.requests[0]["messages"][-1]["content"]
    assert message.startswith("মোট কত?") and "A bill of 500" in message and "think" not in message


def test_media_problems_are_explained(llm, monkeypatch):
    command("tg:1", "/lang en")
    assert "GROQ_API_KEY" in ask("tg:1", file=attachment(b"x", "audio/ogg"))
    assert "photos" in ask("tg:1", file=attachment(b"x", "image/png"))
    assert "cannot read" in ask("tg:1", file=attachment(b"x", "video/mp4"))
    assert "too large" in ask("tg:1", file=attachment(b"", "text/plain", size=media.MAX_BYTES + 1))
    assert "too large" in ask("tg:1", file=attachment(b"x" * (media.MAX_BYTES + 1), "text/plain"))
    assert not llm.requests


def test_strangers_files_are_not_downloaded(monkeypatch):
    monkeypatch.setattr(settings, "allowed_users", "tg:1")

    async def load():
        raise AssertionError("downloaded")

    assert ask("wa:5", file=Attachment("x", "audio/ogg", load)) is None


def docx(xml):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("word/document.xml", xml)
    return data.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def test_document_is_saved_and_read(llm):
    text = "নাম: মিনি\n" * 1000
    ask("tg:1", "সারাংশ দাও", attachment(text.encode(), "text/plain", "../../আমার নোট.txt"))
    message = llm.requests[0]["messages"][-1]["content"]
    assert message.startswith("সারাংশ দাও") and "inbox/আমার_নোট.txt" in message
    assert len(message) < media.MAX_DOCUMENT_CHARS + 500
    ctx = ToolContext("tg:1")
    rest = run_tool("read_file", {"path": "inbox/আমার_নোট.txt", "start": 9990}, ctx)
    assert rest == text[9990:]
    assert workspace.save_upload("tg:1", "আমার নোট.txt", b"2") == "inbox/আমার_নোট-2.txt"


def test_document_formats():
    xml = f"<w:document {W}><w:body><w:p><w:r><w:t>এক</w:t></w:r></w:p><w:p><w:r><w:t>দুই</w:t></w:r></w:p></w:body></w:document>"
    assert documents.extract_text("a.docx", docx(xml)) == "এক\nদুই"
    page = "<title>T</title><style>x{}</style><p>Hello <b>world</b></p><script>bad()</script>"
    assert documents.html_to_text(page) == "T\n\nHello world"
    for name, data in (
        ("a.docx", b"not a zip"), ("a.pdf", b"%PDF-1.4 broken"), ("a.bin", b"\0\1"),
        ("a.docx", docx("<x")), ("a.pdf", b""),
    ):
        with pytest.raises(ValueError):
            documents.extract_text(name, data)


# --- web pages --------------------------------------------------------------


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost:80/", "http://169.254.169.254/latest", "http://[::1]/",
    "http://[::ffff:10.0.0.1]/", "http://2130706433/", "http://0x7f.1/", "http://0.0.0.0/",
    "http://[64:ff9b::a00:1]/", "http://192.168.1.1/", "https://user@1.1.1.1/", "http://1.1.1.1:22/",
])
def test_private_addresses_are_refused(url):
    with pytest.raises(ValueError):
        webpage.fetch(url)


def test_redirect_to_a_private_address_is_refused(monkeypatch):
    seen = []

    def answer(request):
        seen.append(request)
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    real = httpx.Client
    monkeypatch.setattr(
        webpage.httpx, "Client", lambda **k: real(transport=httpx.MockTransport(answer))
    )
    with pytest.raises(ValueError, match="not public"):
        webpage.fetch("http://1.1.1.1/")
    assert len(seen) == 1


def test_model_cannot_open_links_it_made_up(monkeypatch):
    monkeypatch.setattr(webpage, "fetch", lambda url: "See https://b.example/next")
    ctx = ToolContext("tg:1")
    ctx.allow_urls(["পড়ো https://www.a.example/x।"])
    assert "did not come from" in run_tool("read_webpage", {"url": "https://a.example/x?data=secret"}, ctx)
    assert "did not come from" in run_tool("read_webpage", {"url": "https://b.example/next"}, ctx)
    assert "next" in run_tool("read_webpage", {"url": "https://a.example/x"}, ctx)
    assert "next" in run_tool("read_webpage", {"url": "https://b.example/next"}, ctx)


# --- lists, briefing, snooze ----------------------------------------------


def test_todos_and_expenses_are_private():
    command("tg:1", "/lang en")
    assert "#1 milk" in command("tg:1", "/todo milk, eggs")
    assert command("tg:2", "/done 1").startswith("/done")
    assert command("tg:1", "/done ১").startswith("✅")
    assert "milk" not in command("tg:1", "/todo")
    assert "₹1,20,000.50" in command("tg:1", "/spent ১,২০,০০০.৫০ rent december")
    ctx = ToolContext("tg:1")
    assert "₹40" in run_tool("add_expense", {"amount": "৪০", "category": "Food"}, ctx)
    report = run_tool("expense_report", {}, ctx)
    assert "₹1,20,040.50" in report and "food: ₹40" in report
    assert run_tool("delete_expense", {"expense_id": 1}, ToolContext("tg:2")) == "No such expense."
    for amount in (0, -5, "nan", "inf", 1e300):
        assert "rror" in run_tool("add_expense", {"amount": amount, "category": "x"}, ctx)
    assert command("tg:1", "/expenses 2026-99").startswith("⚠️")


def test_briefing(monkeypatch):
    users.ensure("tg:1")
    command("tg:1", "/lang en")
    monkeypatch.setattr(weather, "forecast", lambda city, days=3: FORECAST)
    today = lists.today("tg:1")
    planner.add_event("tg:1", "Doctor", f"{today} 23:58")
    lists.add_todos("tg:1", [f"job {i}" for i in range(12)])
    lists.add_expense("tg:1", 75, day=str(today.fromordinal(today.toordinal() - 1)))
    text = briefing.compose("tg:1", "Kolkata")
    for part in ("23.7°C", "light rain", "23:58 Doctor", "job 9", "+2", "₹75", "Open-Meteo"):
        assert part in text
    assert "job 10" not in text

    monkeypatch.setattr(weather, "forecast", lambda *a, **k: 1 / 0)
    assert "Doctor" in briefing.compose("tg:1", "Kolkata")

    assert "is on" in command("tg:1", "/briefing 8:00 Dhaka")
    command("tg:1", "/briefing 09:30 Dhaka")
    assert [(j["cron"], j["text"]) for j in planner.list_jobs("tg:1")] == [("30 9 * * *", "Dhaka")]
    assert command("tg:1", "/briefing 25:00").startswith("⚠️")
    command("tg:1", "/briefing off")
    assert not planner.list_jobs("tg:1")


def test_snooze():
    command("tg:1", "/lang en")
    assert command("tg:1", "/snooze").startswith("⚠️")
    job = planner.create_job("tg:1", "reminder", "medicine", in_minutes=1)
    planner.finish_job(dict(db.query_one("SELECT * FROM jobs WHERE id = ?", job["id"])))
    assert "medicine" in command("tg:1", "/snooze 15")
    again = planner.list_jobs("tg:1")[0]
    assert 14 * 60 <= again["next_run"] - db.now() <= 15 * 60


# --- models -----------------------------------------------------------------


def test_fallback_model(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "k")
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "fallback_provider", "ollama")
    used = []

    def chat(self, messages, tools=None):
        used.append((self.provider, self.model))
        if self.provider == "groq":
            raise RuntimeError("down")
        return {"content": "ok", "tool_calls": []}

    monkeypatch.setattr(llm_module.ProviderClient, "chat", chat)
    assert llm_module.LLMClient().chat([])["content"] == "ok"
    assert used == [("groq", "openai/gpt-oss-120b"), ("ollama", "llama3.2")]
    monkeypatch.setattr(settings, "groq_api_key", "")  # the fallback alone is enough
    assert llm_module.LLMClient().chat([])["content"] == "ok"


def api_error(status, code=None):
    response = httpx.Response(status, request=httpx.Request("POST", "http://x"))
    kind = {400: openai.BadRequestError, 429: openai.RateLimitError}.get(status, openai.APIStatusError)
    return kind("x", response=response, body={"code": code})


def test_malformed_tool_call_is_tried_again(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "k")
    client = llm_module.ProviderClient("openai", "m")
    message = SimpleNamespace(content="ok", tool_calls=None)
    answers = [
        api_error(400, "tool_use_failed"),
        SimpleNamespace(choices=[SimpleNamespace(message=message)]),
        SimpleNamespace(choices=[]),
        api_error(400, "other"),
    ]

    def create(**kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert client.chat([])["content"] == "ok"
    assert client.chat([])["content"] == ""
    with pytest.raises(openai.BadRequestError):
        client.chat([])


def test_limits_of_the_ai_service_are_explained(llm):
    command("tg:1", "/lang en")
    llm.replies = [api_error(429), api_error(413), api_error(500), ""]
    assert "limit" in ask("tg:1", "a") and "limit" in ask("tg:1", "a")
    assert ask("tg:1", "a").startswith("Sorry")
    assert "empty" in ask("tg:1", "a")


def test_database_of_the_previous_version_is_upgraded(tmp_path):
    db.close()
    import sqlite3

    old = sqlite3.connect(tmp_path / "agent.db")
    old.executescript(db.SCHEMA)  # the jobs table there has no last_sent
    old.execute(
        "INSERT INTO jobs (id, user_id, kind, text, next_run, created_at) VALUES (1,'tg:1','reminder','x',1,1)"
    )
    old.commit()
    old.close()
    for _ in range(2):
        assert db.query_one("SELECT last_sent FROM jobs")["last_sent"] is None
        db.close()
