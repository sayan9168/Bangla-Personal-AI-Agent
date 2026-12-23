import json
import logging
from typing import Any, Callable, Dict, List

from agent import db, users, vector_store
from config import settings

logger = logging.getLogger(__name__)


class Memory:
    """Conversation memory of one user.

    A user has several sessions, one of them current. Recent messages go to the
    model as they are; `compact` folds older ones into the session summary and
    archives them in the vector store so they can still be recalled.
    """

    def __init__(self, user_id: str):
        self.user_id = str(user_id)
        users.ensure(self.user_id)
        self.session_id: int = users.get(self.user_id)["session_id"] or self._first_session()

    # --- sessions -------------------------------------------------------

    def _first_session(self) -> int:
        with db.transaction():
            session_id = self.new_session()
            self._import_legacy_file()
        return session_id

    def new_session(self, title: str = "") -> int:
        with db.transaction():
            self.session_id = db.execute(
                "INSERT INTO sessions (user_id, title, created_at) VALUES (?, ?, ?)",
                self.user_id, title.strip()[:80], db.now(),
            ).lastrowid
            self._set_current(self.session_id)
        return self.session_id

    def switch_session(self, session_id: int) -> bool:
        if not db.query_one(
            "SELECT 1 FROM sessions WHERE id = ? AND user_id = ?", session_id, self.user_id
        ):
            return False
        self._set_current(session_id)
        self.session_id = session_id
        return True

    def _set_current(self, session_id: int) -> None:
        db.execute("UPDATE users SET session_id = ? WHERE id = ?", session_id, self.user_id)

    def sessions(self) -> List[Dict[str, Any]]:
        rows = db.query(
            "SELECT s.id, s.title, s.created_at, COUNT(m.id) AS messages,"
            " COALESCE(MAX(m.created_at), s.created_at) AS updated_at"
            " FROM sessions s LEFT JOIN messages m ON m.session_id = s.id"
            " WHERE s.user_id = ? GROUP BY s.id ORDER BY updated_at DESC, s.id DESC",
            self.user_id,
        )
        return [{**dict(r), "current": r["id"] == self.session_id} for r in rows]

    # --- messages -------------------------------------------------------

    def add(self, role: str, content: str) -> None:
        with db.transaction():
            db.execute(
                "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                self.session_id, role, content, db.now(),
            )
            if role == "user":
                db.execute(
                    "UPDATE sessions SET title = ? WHERE id = ? AND title = ''",
                    " ".join(content.split())[:60], self.session_id,
                )

    def get_history(self) -> List[Dict[str, str]]:
        """Recent messages for the model, oldest first."""
        rows = db.query(
            "SELECT role, content FROM messages WHERE session_id = ? AND archived = 0"
            " ORDER BY id DESC LIMIT ?",
            self.session_id, settings.max_memory_messages,
        )
        return [dict(r) for r in reversed(rows)]

    def transcript(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Messages for display, including the ones already summarized."""
        rows = db.query(
            "SELECT id, role, content, created_at FROM messages WHERE session_id = ?"
            " ORDER BY id DESC LIMIT ?",
            self.session_id, limit,
        )
        return [dict(r) for r in reversed(rows)]

    @property
    def summary(self) -> str:
        row = db.query_one("SELECT summary FROM sessions WHERE id = ?", self.session_id)
        return row["summary"] if row else ""

    def clear(self) -> None:
        """Erase the current conversation. Saved facts stay."""
        vector_store.delete_session(self.user_id, self.session_id)
        with db.transaction():
            db.execute("DELETE FROM messages WHERE session_id = ?", self.session_id)
            db.execute(
                "UPDATE sessions SET summary = '', title = '' WHERE id = ?", self.session_id
            )

    def compact(self, summarize: Callable[[str, str], str]) -> bool:
        """Summarize and archive old messages once the window is full.

        `summarize(previous_summary, conversation)` returns the new summary. If
        it raises, nothing changes and the next call tries again.
        """
        rows = db.query(
            "SELECT id, role, content FROM messages WHERE session_id = ? AND archived = 0"
            " ORDER BY id",
            self.session_id,
        )
        if len(rows) <= settings.max_memory_messages:
            return False
        old = rows[: len(rows) - settings.max_memory_messages // 2]
        lines = [f"{'User' if r['role'] == 'user' else 'Agent'}: {r['content']}" for r in old]
        summary = summarize(self.summary, "\n".join(lines)[-24000:])

        chunks = ["\n".join(lines[i : i + 2])[:2000] for i in range(0, len(lines), 2)]
        vector_store.add_many(self.user_id, chunks, kind="chat", session_id=self.session_id)
        with db.transaction():
            db.execute("UPDATE sessions SET summary = ? WHERE id = ?", summary, self.session_id)
            db.execute(
                "UPDATE messages SET archived = 1 WHERE session_id = ? AND id <= ?",
                self.session_id, old[-1]["id"],
            )
        return True

    # --- migration ------------------------------------------------------

    def _import_legacy_file(self) -> None:
        """Import data/memory_<telegram id>.json written by the first version."""
        path = db.data_dir() / f"memory_{self.user_id.removeprefix('tg:')}.json"
        if not self.user_id.startswith("tg:") or not path.exists():
            return
        try:
            messages = json.loads(path.read_text(encoding="utf-8"))
            for message in messages:
                self.add(message["role"], message["content"])
            path.rename(path.with_suffix(".json.imported"))
            logger.info("Imported %d old messages from %s", len(messages), path.name)
        except (OSError, ValueError, KeyError, TypeError):
            logger.exception("Could not import %s", path)


def deliver_to_history(user_id: str, text: str) -> None:
    """Record a proactive message so the agent knows it sent it."""
    Memory(users.resolve(user_id)).add("assistant", text)
