import json

import pytest

from agent import embeddings, users, vector_store
from agent.core import Agent
from agent.language import detect_language
from agent.memory import Memory
from config import settings


@pytest.mark.parametrize(
    "text, expected",
    [
        ("তুমি কেমন আছো?", "bn"),
        ("Python দিয়ে কোড লেখো", "bn"),
        ("Atai all add koro features", "banglish"),
        ("kal shokal 8 tay mone koriye dio", "banglish"),
        ("What is the weather in Kolkata?", "en"),
        ("What is the ETA?", "en"),
        ("I have a tooth ache", "en"),
        ("৫+৩", "bn"),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) == expected


def test_tool_rounds_and_history(llm):
    llm.replies = [("calculator", {"expression": "6*7"}), ("remember", {"fact": "Likes 42"}), "42!"]
    assert Agent("tg:1").chat("6*7?") == "42!"

    results = [m["content"] for m in llm.requests[-1]["messages"] if m["role"] == "tool"]
    assert results == ["42", "Saved as memory #1."]
    assert Memory("tg:1").get_history() == [
        {"role": "user", "content": "6*7?"},
        {"role": "assistant", "content": "42!"},
    ]


def test_tool_loop_is_bounded(llm):
    llm.replies = [("get_current_datetime", {})] * settings.max_tool_rounds + ["done"]
    assert Agent("tg:1").chat("hi") == "done"
    assert llm.requests[-1]["tools"] is None


def test_relevant_memory_reaches_the_prompt(llm):
    vector_store.add("tg:1", "আমার বোনের জন্মদিন ৫ মে")
    vector_store.add("tg:2", "অন্য কারও বোনের জন্মদিন ৯ জুন")
    Agent("tg:1").chat("বোনের জন্মদিন কবে?")
    prompt = llm.requests[0]["messages"][0]["content"]
    assert "৫ মে" in prompt
    assert "৯ জুন" not in prompt  # never another user's memory


def test_chat_survives_embedding_outage(llm, monkeypatch):
    vector_store.add("tg:1", "fact")

    def broken():
        raise RuntimeError("down")

    monkeypatch.setattr(vector_store, "get_embedder", broken)
    assert Agent("tg:1").chat("fact?") == "ok"


def test_vector_search_updates_when_the_embedder_changes(monkeypatch):
    vector_store.add("tg:1", "coffee without sugar")
    assert vector_store.search("tg:1", "sugar in coffee")

    class Other(embeddings.LocalEmbedder):
        name, dim = "other", 64

    monkeypatch.setattr(vector_store, "get_embedder", Other)
    assert vector_store.search("tg:1", "sugar in coffee")[0]["content"] == "coffee without sugar"


def test_compaction_summarizes_and_archives(llm, monkeypatch):
    monkeypatch.setattr(settings, "max_memory_messages", 4)
    memory = Memory("tg:1")
    for i in range(3):
        memory.add("user", f"question {i} about the Darjeeling trip")
        memory.add("assistant", f"answer {i}")

    llm.replies = [RuntimeError("offline")]
    with pytest.raises(RuntimeError):
        Agent("tg:1").compact_memory()
    assert memory.summary == ""  # a failure loses nothing

    llm.replies = ["Planning a Darjeeling trip"]
    assert Agent("tg:1").compact_memory()
    assert memory.summary == "Planning a Darjeeling trip"
    assert [m["content"] for m in memory.get_history()] == [
        "question 2 about the Darjeeling trip", "answer 2",
    ]
    assert len(memory.transcript()) == 6
    assert "question 0" in vector_store.search("tg:1", "question 0 Darjeeling")[0]["content"]

    memory.clear()
    assert not vector_store.search("tg:1", "Darjeeling")


def test_sessions_are_separate_and_private():
    memory = Memory("tg:1")
    memory.add("user", "first")
    first = memory.session_id
    memory.new_session()
    assert Memory("tg:1").get_history() == []
    assert Memory("tg:1").switch_session(first)
    assert Memory("tg:1").get_history()[0]["content"] == "first"
    assert not Memory("tg:2").switch_session(first)


def test_old_json_memory_is_imported(tmp_path):
    old = [{"role": "user", "content": "পুরনো কথা"}, {"role": "assistant", "content": "হ্যাঁ"}]
    (tmp_path / "memory_77.json").write_text(json.dumps(old), encoding="utf-8")
    assert Memory("tg:77").get_history() == old
    assert Memory("tg:77").get_history() == old  # only once


def test_access_rules(monkeypatch):
    assert users.is_allowed("tg:1")
    assert not users.is_allowed("wa:919800000000")  # contacts of the owner
    users.set_owner("wa:919800000000")
    assert users.is_admin("wa:919800000000")
    users.set_owner("wa:919811111111")  # another phone was linked
    assert not users.is_allowed("wa:919800000000")

    monkeypatch.setattr(settings, "allowed_users", "123, wa:+91 98222 22222")
    assert users.is_allowed("tg:123")
    assert users.is_allowed("wa:919822222222")
    assert not users.is_allowed("tg:1")
