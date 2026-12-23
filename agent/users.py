"""User profiles, access control and rate limiting.

User ids carry their channel: `tg:<telegram id>`, `wa:<phone number>`, `web:admin`.
"""
import re
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Optional, Set
from zoneinfo import ZoneInfo

from agent import db
from config import settings

WEB_ADMIN = "web:admin"


def _parse_ids(raw: str) -> Set[str]:
    ids = set()
    for item in raw.split(","):
        item = re.sub(r"[\s+]", "", item)
        if item:
            ids.add(item if ":" in item else f"tg:{item}")
    return ids


def ensure(user_id: str, name: Optional[str] = None) -> None:
    db.execute(
        "INSERT INTO users (id, name, created_at, last_seen) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(id) DO UPDATE SET last_seen = excluded.last_seen,"
        " name = COALESCE(excluded.name, name)",
        user_id, name, db.now(), db.now(),
    )


def get(user_id: str) -> Dict[str, Any]:
    row = db.query_one("SELECT * FROM users WHERE id = ?", user_id)
    return dict(row) if row else {}


def set_owner(user_id: str) -> None:
    """Mark the person whose WhatsApp account is linked. Only one at a time."""
    ensure(user_id)
    db.execute("UPDATE users SET is_owner = (id = ?) WHERE id LIKE 'wa:%'", user_id)


def is_admin(user_id: str) -> bool:
    return (
        user_id == WEB_ADMIN
        or user_id in _parse_ids(settings.admin_users)
        or bool(get(user_id).get("is_owner"))
    )


def is_allowed(user_id: str) -> bool:
    if is_admin(user_id):
        return True
    allowed = _parse_ids(settings.allowed_users)
    if allowed:
        return user_id in allowed
    # With no list Telegram stays open, as people must look the bot up first.
    # WhatsApp is a personal number: never answer the owner's contacts by default.
    return user_id.startswith("tg:")


def set_language(user_id: str, language: Optional[str]) -> None:
    ensure(user_id)
    db.execute("UPDATE users SET language = ? WHERE id = ?", language, user_id)


def set_timezone(user_id: str, timezone: str) -> None:
    ZoneInfo(timezone)  # raises when unknown
    ensure(user_id)
    db.execute("UPDATE users SET timezone = ? WHERE id = ?", timezone, user_id)


def timezone_of(user_id: str) -> ZoneInfo:
    return ZoneInfo(get(user_id).get("timezone") or settings.timezone)


def ui_language(user_id: str) -> str:
    """Language for fixed texts (help, reminders): 'bn' or 'en'."""
    language = get(user_id).get("language") or settings.default_language
    return "bn" if language == "bn" else "en"


class RateLimiter:
    def __init__(self):
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True
