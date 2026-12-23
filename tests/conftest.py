import pytest

from agent import core, db, vector_store
from config import Settings, settings


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Default settings (no .env), an empty database and a scripted model."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    for name, value in Settings(_env_file=None).model_dump().items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    db.close()
    vector_store._indexes.clear()
    yield
    db.close()


class FakeLLM:
    """Plays back replies: text, or (tool name, arguments) for a tool call."""

    def __init__(self):
        self.replies = []
        self.requests = []

    def chat(self, messages, tools=None):
        self.requests.append({"messages": list(messages), "tools": tools})
        reply = self.replies.pop(0) if self.replies else "ok"
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, tuple):
            call = {"id": "c1", "name": reply[0], "arguments": reply[1]}
            return {"content": "", "tool_calls": [call]}
        return {"content": reply, "tool_calls": []}


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(core, "LLMClient", lambda: fake)
    return fake
