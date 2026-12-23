import asyncio

import pytest
from fastapi.testclient import TestClient

from agent import vector_store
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
    client = LLMClient()
    assert client.model == "gpt-6-luna" and client._reasoning_effort() == "none"
    monkeypatch.setattr(settings, "model_name", "gpt-4o-mini")
    assert LLMClient()._reasoning_effort() == ""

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
