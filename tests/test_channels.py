import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from agent import users, vector_store
from agent.gateway import Gateway
from agent.llm import LLMClient, _to_ollama
from agent.memory import Memory
from channels.telegram_bot import TelegramChannel, split_message
from channels.whatsapp_bot import WhatsAppChannel
from config import settings
from web.app import create_app


def ask(gateway, user_id, text):
    return asyncio.run(gateway.handle(user_id, text))


def test_gateway_limits_and_errors(llm, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    monkeypatch.setattr(settings, "default_language", "en")
    gateway = Gateway()
    llm.replies = [RuntimeError("boom key=abc")]
    reply = ask(gateway, "tg:1", "hi")
    assert reply.startswith("Sorry") and "abc" not in reply
    assert ask(gateway, "tg:1", "hi") == "ok"
    assert ask(gateway, "tg:1", "hi").startswith("Too fast")
    assert ask(gateway, "tg:2", "hi") == "ok"
    assert ask(gateway, "wa:919811111111", "hi") is None


def test_missing_key_is_explained():
    assert "GROQ_API_KEY" in ask(Gateway(), "tg:1", "hi")


def test_same_user_messages_run_in_order(llm):
    gateway = Gateway()

    async def both():
        return await asyncio.gather(gateway.handle("tg:1", "a"), gateway.handle("tg:1", "b"))

    asyncio.run(both())
    assert [m["content"] for m in Memory("tg:1").get_history()] == ["a", "ok", "b", "ok"]


def test_commands():
    gateway = Gateway()
    say = lambda text: ask(gateway, "tg:1", text)
    assert "/reminders" in say("/help@mybot")
    assert "tg:1" in say("/id")
    assert "English" in say("/lang en")
    assert say("/nope").startswith("Unknown")
    assert say("/remember I like tea") == "Saved (#1)"
    assert "I like tea" in say("/memory")
    assert say("/forget #1") == "Deleted."
    assert "Asia/Dhaka" in say("/tz Asia/Dhaka")
    assert "Unknown" in say("/tz ../../etc/passwd")
    say("/new Trip")
    assert "▶ 2: Trip" in say("/sessions")
    assert say("/switch 1") == "Now in conversation 1"
    assert say("/switch 99").startswith("No such")


def test_split_message():
    text = "এক দুই তিন\n" * 1000
    parts = split_message(text, 4096)
    assert all(0 < len(p) <= 4096 for p in parts)
    assert "".join("".join(parts).split()) == "".join(text.split())
    assert [len(p) for p in split_message("x" * 9000, 4096)] == [4096, 4096, 808]


def test_llm_request_shapes(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "k")
    client = LLMClient().clients[0]
    assert client.model == "gpt-6-luna" and client._reasoning_effort() == "none"
    monkeypatch.setattr(settings, "model_name", "gpt-4o-mini")
    assert LLMClient().clients[0]._reasoning_effort() == ""

    call = {"id": "1", "type": "function", "function": {"name": "f", "arguments": '{"a": 1}'}}
    converted = _to_ollama({"role": "assistant", "content": None, "tool_calls": [call]})
    assert converted["tool_calls"][0]["function"]["arguments"] == {"a": 1}


@pytest.fixture
def web(llm, monkeypatch):
    monkeypatch.setattr(settings, "dashboard_password", "পাসওয়ার্ড")
    monkeypatch.setattr(settings, "bridge_secret", "s3cret")
    gateway = Gateway()
    app = create_app(gateway, TelegramChannel(gateway), WhatsAppChannel(gateway))
    with TestClient(app) as client:
        yield client


def login(web):
    token = web.post("/api/login", json={"password": "পাসওয়ার্ড"}).json()["token"]
    web.headers["Authorization"] = f"Bearer {token}"


def test_dashboard_needs_login(web):
    assert web.get("/").status_code == 200
    for path in ("status", "users", "chat", "memories", "jobs", "events"):
        assert web.get(f"/api/{path}").status_code == 401
    assert web.post("/api/chat", json={"text": "hi"}).status_code == 401
    codes = [web.post("/api/login", json={"password": "x"}).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_dashboard_api(web):
    login(web)
    assert web.get("/api/status").json()["whatsapp"] == {"state": "disabled"}
    assert web.post("/api/chat", json={"text": "hi"}).json() == {"reply": "ok"}
    chat = web.get("/api/chat").json()
    assert [m["content"] for m in chat["messages"]] == ["hi", "ok"]

    assert web.post("/api/memories", json={"text": "likes tea"}).status_code == 200
    assert web.get("/api/memories", params={"q": "tea"}).json()[0]["content"] == "likes tea"
    assert web.post("/api/jobs", json={"text": "x", "at": "2020-01-01T10:00"}).status_code == 400
    job = web.post("/api/jobs", json={"text": "x", "at": "2099-01-01T10:00"}).json()
    assert web.delete(f"/api/jobs/{job['id']}").status_code == 200
    event = web.post("/api/events", json={"title": "x", "start": "2099-01-01T10:00"}).json()
    assert [e["id"] for e in web.get("/api/events").json()] == [event["id"]]

    # Another user's data is separate, and ids do not work across users.
    memory_id = vector_store.add("tg:5", "secret")
    Memory("tg:5")
    assert web.delete(f"/api/memories/{memory_id}").status_code == 404
    assert web.get("/api/memories", params={"user": "tg:5"}).json()[0]["content"] == "secret"
    assert web.get("/api/memories", params={"user": "tg:404"}).status_code == 404

    web.post("/api/logout")
    assert web.get("/api/status").status_code == 401


def test_whatsapp_endpoint(web, llm):
    def post(secret="s3cret", **body):
        return web.post(
            "/bridge/whatsapp/incoming",
            json={"text": "hi", **body},
            headers={"X-Bridge-Secret": secret},
        )

    assert post("wrong", phone="919800000000").status_code == 401
    assert post(phone="919811111111").json() == {"reply": None}  # a contact
    assert llm.requests == []
    assert post(phone="919800000000", is_self=True).json() == {"reply": "ok"}


def test_dashboard_lists_and_files(web, llm):
    assert web.post("/api/chat/file", files={"file": b"x"}).status_code == 401
    login(web)
    web.post("/api/todos", json={"text": "দুধ"})
    assert [t["text"] for t in web.get("/api/todos").json()] == ["দুধ"]
    assert web.post("/api/todos/1/done").status_code == 200
    assert web.post("/api/todos/1/done").status_code == 404
    web.post("/api/expenses", json={"amount": 120.5, "category": "চা"})
    report = web.get("/api/expenses").json()
    assert report["money"] == "₹120.50" and report["entries"][0]["category"] == "চা"
    assert web.post("/api/expenses", json={"amount": -1}).status_code == 400
    assert web.get("/api/expenses", params={"month": "x"}).status_code == 400

    files = {"file": ("note.txt", "গোপন কথা".encode(), "text/plain")}
    assert web.post("/api/chat/file", files=files, data={"text": "পড়ো"}).json()["reply"] == "ok"
    assert "গোপন কথা" in llm.requests[-1]["messages"][-1]["content"]
    assert web.post("/api/chat/file", data={"text": "x"}).status_code == 400


def test_odd_and_large_requests(web):
    big = b"x" * 11_000_000
    assert web.post("/api/login", content=big).status_code == 413  # before the login
    assert web.post("/bridge/whatsapp/incoming", content=big).status_code == 413
    login(web)
    assert web.post("/api/chat/file", files={"file": big}).status_code == 413
    assert web.delete(f"/api/memories/{10**30}").status_code == 400
    assert web.get("/api/chat", params={"user": "tg:404"}).status_code == 404
    assert web.get("/static/..%2f..%2fapp.py").status_code == 404


def test_linked_dashboard_shows_the_shared_account(web, llm):
    login(web)
    code = users.link_codes.create("tg:1")
    users.ensure("tg:1", "Rina")
    users.touch("tg:1")
    web.post("/api/memories", json={"text": "from the dashboard"})
    web.post("/api/chat", json={"text": f"/link {code} yes"})
    assert web.get("/api/status").json()["me"] == "tg:1"
    people = web.get("/api/users").json()
    assert [(p["id"], p["linked"], p["admin"]) for p in people] == [("tg:1", ["web:admin"], True)]
    assert web.get("/api/memories").json()[0]["content"] == "from the dashboard"
    web.post("/api/chat", json={"text": "hi"})
    assert web.get("/api/chat", params={"user": "tg:1"}).json()["messages"][0]["content"] == "hi"


def test_whatsapp_attachment_is_fetched_from_the_bridge(web, llm, monkeypatch):
    calls = []

    async def request(self, method, path, **kwargs):
        calls.append(path)
        return httpx.Response(200, content="বাজারের ফর্দ".encode())

    monkeypatch.setattr(WhatsAppChannel, "_request", request)
    body = {
        "phone": "919800000000", "text": "", "is_self": False,
        "attachment": {"id": "ab-1", "mime": "text/plain", "name": "l.txt", "size": 9},
    }
    post = lambda: web.post("/bridge/whatsapp/incoming", json=body, headers={"X-Bridge-Secret": "s3cret"})  # noqa: E731
    assert post().json() == {"reply": None} and not calls  # a stranger: nothing is downloaded
    body["is_self"] = True
    assert post().json() == {"reply": "ok"} and calls == ["/media/ab-1"]
    assert "বাজারের ফর্দ" in llm.requests[0]["messages"][-1]["content"]
    body["attachment"]["id"] = "../status"
    assert post().status_code == 422
