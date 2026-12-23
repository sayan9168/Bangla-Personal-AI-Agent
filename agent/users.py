"""User profiles, access control and rate limiting.

User ids carry their channel: `tg:<telegram id>`, `wa:<phone number>`, `web:admin`.
"""
import re
import secrets
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Set, Tuple
from zoneinfo import ZoneInfo, available_timezones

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


# --- linked addresses -----------------------------------------------------
#
# A person may write from several addresses (Telegram, WhatsApp, dashboard).
# All data belongs to one user id; the other addresses point to it.


def resolve(address: str) -> str:
    """The user id behind an address."""
    row = db.query_one("SELECT user_id FROM channels WHERE id = ?", address)
    return row["user_id"] if row else address


def touch(address: str) -> str:
    """Note that an address was used just now. Returns its user id."""
    db.execute(
        "INSERT INTO channels (id, user_id, last_used) VALUES (?, ?, ?)"
        " ON CONFLICT(id) DO UPDATE SET last_used = excluded.last_used",
        address, address, db.now(),
    )
    return resolve(address)


def addresses(user_id: str) -> List[str]:
    """All addresses of a user, the most recently used first."""
    rows = db.query(
        "SELECT id FROM channels WHERE user_id = ? ORDER BY last_used DESC, id", user_id
    )
    found = [r["id"] for r in rows]
    return found if user_id in found else [*found, user_id]


class LinkCodes:
    """One-time codes that prove two addresses belong to the same person."""

    TTL = 600
    _ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

    def __init__(self):
        self._codes: Dict[str, Tuple[str, float]] = {}

    def create(self, user_id: str) -> str:
        now = time.monotonic()
        self._codes = {
            c: v for c, v in self._codes.items() if v[1] > now and v[0] != user_id
        }
        code = "".join(secrets.choice(self._ALPHABET) for _ in range(8))
        self._codes[code] = (user_id, now + self.TTL)
        return code

    def owner(self, code: str) -> Optional[str]:
        user_id, expires = self._codes.get(code.upper(), ("", 0.0))
        return user_id if expires > time.monotonic() else None

    def use(self, code: str) -> None:
        self._codes.pop(code.upper(), None)


link_codes = LinkCodes()


def merge(source: str, target: str) -> None:
    """Give all data and addresses of `source` to `target`."""
    with db.transaction():
        # One daily briefing is enough.
        db.execute(
            "UPDATE jobs SET status = 'cancelled' WHERE user_id = ? AND kind = 'briefing'"
            " AND EXISTS (SELECT 1 FROM jobs WHERE user_id = ? AND kind = 'briefing'"
            " AND status = 'active')",
            source, target,
        )
        for table in db.USER_TABLES:
            db.execute(f"UPDATE {table} SET user_id = ? WHERE user_id = ?", target, source)
        db.execute("UPDATE channels SET user_id = ? WHERE user_id = ?", target, source)
        db.execute("UPDATE users SET session_id = NULL WHERE id = ?", source)


def unlink(address: str) -> bool:
    """Make an address independent again. The data stays with the main user."""
    return (
        db.execute(
            "UPDATE channels SET user_id = id WHERE id = ? AND user_id != id", address
        ).rowcount
        > 0
    )


# --- access ---------------------------------------------------------------


def is_admin(user_id: str) -> bool:
    admins = _parse_ids(settings.admin_users)
    return any(
        a == WEB_ADMIN or a in admins or bool(get(a).get("is_owner")) for a in addresses(user_id)
    )


def is_allowed(user_id: str) -> bool:
    """Whether a user may use the agent through any of their addresses."""
    return is_admin(user_id) or any(_is_listed(a) for a in addresses(user_id))


def may_write(address: str) -> bool:
    """Whether messages from this address are accepted.

    Being linked does not help an address that was removed from the list.
    """
    return (
        address == WEB_ADMIN
        or address in _parse_ids(settings.admin_users)
        or bool(get(address).get("is_owner"))
        or _is_listed(address)
    )


def _is_listed(user_id: str) -> bool:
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
    """Accepts any case and also just the city: 'dhaka'. Raises ValueError."""
    wanted = timezone.strip().replace(" ", "_").lower()
    names = sorted(available_timezones())
    timezone = next((n for n in names if n.lower() == wanted), None) or next(
        (n for n in names if "/" in n and n.lower().rsplit("/", 1)[1] == wanted), None
    )
    if timezone is None:
        raise ValueError("unknown timezone")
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
