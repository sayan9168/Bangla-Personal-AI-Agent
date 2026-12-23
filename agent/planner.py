"""Reminders, recurring agent tasks and calendar events."""
import datetime as dt
import re
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from croniter import croniter

from agent import db, users
from agent.language import BANGLA_DIGITS

MAX_ACTIVE_JOBS = 50
MIN_TASK_INTERVAL = 5 * 60  # every task run costs LLM calls
MAX_ATTEMPTS = 6
MAX_YEAR = 2200  # far enough, and always printable


def parse_time(value: str, tz: ZoneInfo) -> int:
    """'2026-01-31 18:30' in the user's timezone (or with an offset) -> epoch."""
    try:
        parsed = dt.datetime.fromisoformat(value.strip().translate(BANGLA_DIGITS))
    except ValueError:
        raise ValueError(f"cannot read time {value!r}, use YYYY-MM-DD HH:MM") from None
    if not 1970 < parsed.year < MAX_YEAR:
        raise ValueError(f"the year must be between 1971 and {MAX_YEAR - 1}")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return int(parsed.timestamp())


def format_time(epoch: int, tz: ZoneInfo) -> str:
    return dt.datetime.fromtimestamp(epoch, tz).strftime("%Y-%m-%d %H:%M (%a)")


def next_cron(cron: str, tz: ZoneInfo, after: Optional[int] = None) -> int:
    base = dt.datetime.fromtimestamp(db.now() if after is None else after, tz)
    return int(croniter(cron, base).get_next(dt.datetime).timestamp())


def _check_cron(cron: str, kind: str, tz: ZoneInfo) -> None:
    if len(cron.split()) != 5 or not croniter.is_valid(cron):
        raise ValueError(f"invalid cron {cron!r}, use 5 fields: minute hour day month weekday")
    if kind == "task":
        previous = next_cron(cron, tz)
        for _ in range(12):
            current = next_cron(cron, tz, previous)
            if current - previous < MIN_TASK_INTERVAL:
                raise ValueError("a task may run at most once every 5 minutes")
            previous = current


# --- jobs ---------------------------------------------------------------


def create_job(
    user_id: str,
    kind: str,
    text: str,
    at: Optional[str] = None,
    in_minutes: Optional[float] = None,
    cron: Optional[str] = None,
) -> Dict[str, Any]:
    if kind not in ("reminder", "task"):
        raise ValueError("kind must be reminder or task")
    if not (text := (text or "").strip()):
        raise ValueError("text is empty")
    if sum(bool(v) for v in (at, in_minutes, cron)) != 1:
        raise ValueError("give exactly one of: at, in_minutes, cron")

    tz = users.timezone_of(user_id)
    if cron:
        cron = " ".join(cron.translate(BANGLA_DIGITS).split())
        _check_cron(cron, kind, tz)
        next_run = next_cron(cron, tz)
    elif in_minutes:
        minutes = float(in_minutes)
        if not 0 < minutes <= 10 * 366 * 24 * 60:  # also refuses nan
            raise ValueError("in_minutes must be more than 0 and at most 10 years")
        next_run = db.now() + max(1, int(minutes * 60))
    else:
        next_run = parse_time(at, tz)
    if next_run <= db.now():
        raise ValueError(f"{format_time(next_run, tz)} is in the past")
    return _insert_job(user_id, kind, text, next_run, cron)


def _insert_job(
    user_id: str, kind: str, text: str, next_run: int, cron: Optional[str] = None
) -> Dict[str, Any]:
    with db.transaction():
        active = db.query_one(
            "SELECT COUNT(*) AS n FROM jobs WHERE user_id = ? AND status = 'active'", user_id
        )["n"]
        if active >= MAX_ACTIVE_JOBS:
            raise ValueError(f"too many active reminders and tasks (limit {MAX_ACTIVE_JOBS})")
        job_id = db.execute(
            "INSERT INTO jobs (user_id, kind, text, cron, next_run, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            user_id, kind, text, cron or None, next_run, db.now(),
        ).lastrowid
    return dict(db.query_one("SELECT * FROM jobs WHERE id = ?", job_id))


def list_jobs(user_id: str) -> List[Dict[str, Any]]:
    return [
        dict(r)
        for r in db.query(
            "SELECT * FROM jobs WHERE user_id = ? AND status = 'active' ORDER BY next_run", user_id
        )
    ]


def failed_jobs(user_id: str) -> List[Dict[str, Any]]:
    return [
        dict(r)
        for r in db.query(
            "SELECT * FROM jobs WHERE user_id = ? AND status = 'failed' ORDER BY id DESC LIMIT 10",
            user_id,
        )
    ]


def cancel_job(user_id: str, job_id: int) -> bool:
    return (
        db.execute(
            "UPDATE jobs SET status = 'cancelled' WHERE id = ? AND user_id = ?"
            " AND status IN ('active', 'failed')",
            job_id, user_id,
        ).rowcount
        > 0
    )


def due_jobs() -> List[Dict[str, Any]]:
    return [
        dict(r)
        for r in db.query(
            "SELECT * FROM jobs WHERE status = 'active' AND next_run <= ? ORDER BY next_run",
            db.now(),
        )
    ]


def snooze(user_id: str, minutes: float) -> Dict[str, Any]:
    """Send the reminder that was delivered last once more."""
    last = db.query_one(
        "SELECT text FROM jobs WHERE user_id = ? AND kind = 'reminder' AND last_sent > ?"
        " ORDER BY last_sent DESC, id DESC LIMIT 1",
        user_id, db.now() - 24 * 3600,
    )
    if not last:
        raise ValueError("no reminder was sent in the last 24 hours")
    return create_job(user_id, "reminder", last["text"], in_minutes=minutes)


def set_briefing(user_id: str, at: str, city: str) -> Dict[str, Any]:
    """One daily briefing per user; a new one replaces the old one."""
    match = re.fullmatch(r"(\d{1,2})[:.](\d{2})", at.strip().translate(BANGLA_DIGITS))
    if not match or int(match[1]) > 23 or int(match[2]) > 59:
        raise ValueError("the time must look like 08:00")
    cron = f"{int(match[2])} {int(match[1])} * * *"
    with db.transaction():
        cancel_briefing(user_id)
        return _insert_job(
            user_id, "briefing", city.strip()[:80] or "Kolkata",
            next_cron(cron, users.timezone_of(user_id)), cron,
        )


def cancel_briefing(user_id: str) -> bool:
    return (
        db.execute(
            "UPDATE jobs SET status = 'cancelled'"
            " WHERE user_id = ? AND kind = 'briefing' AND status = 'active'",
            user_id,
        ).rowcount
        > 0
    )


def finish_job(job: Dict[str, Any], sent: bool = True) -> None:
    """Schedule the next run, or close a one-off job.

    Runs missed while the agent was off are not replayed one by one.
    """
    if sent:
        db.execute("UPDATE jobs SET last_sent = ? WHERE id = ?", db.now(), job["id"])
    if job["cron"]:
        db.execute(
            "UPDATE jobs SET next_run = ?, attempts = 0, last_error = NULL WHERE id = ?",
            next_cron(job["cron"], users.timezone_of(job["user_id"])), job["id"],
        )
    else:
        db.execute(
            "UPDATE jobs SET status = 'done', last_error = NULL WHERE id = ? AND status = 'active'",
            job["id"],
        )


def fail_job(job: Dict[str, Any], error: str) -> bool:
    """Retry with backoff. Returns False once this run is given up."""
    attempts = job["attempts"] + 1
    if attempts < MAX_ATTEMPTS:
        db.execute(
            "UPDATE jobs SET attempts = ?, last_error = ?, next_run = ? WHERE id = ?",
            attempts, error[:300], db.now() + 60 * 2 ** (attempts - 1), job["id"],
        )
        return True
    if job["cron"]:
        finish_job(job, sent=False)
        db.execute("UPDATE jobs SET last_error = ? WHERE id = ?", error[:300], job["id"])
    else:
        db.execute(
            "UPDATE jobs SET status = 'failed', attempts = ?, last_error = ?"
            " WHERE id = ? AND status = 'active'",
            attempts, error[:300], job["id"],
        )
    return False


# --- calendar -----------------------------------------------------------


def add_event(
    user_id: str,
    title: str,
    start: str,
    end: Optional[str] = None,
    location: str = "",
    notes: str = "",
    remind_minutes_before: Optional[int] = None,
) -> Dict[str, Any]:
    if not (title := (title or "").strip()):
        raise ValueError("title is empty")
    tz = users.timezone_of(user_id)
    starts_at = parse_time(start, tz)
    ends_at = parse_time(end, tz) if end else None
    if ends_at is not None and ends_at < starts_at:
        raise ValueError("the event ends before it starts")

    with db.transaction():
        job_id = None
        if remind_minutes_before is not None:
            if not 0 <= int(remind_minutes_before) <= 366 * 24 * 60:
                raise ValueError("remind_minutes_before must be between 0 and one year")
            remind_at = starts_at - int(remind_minutes_before) * 60
            if remind_at <= db.now():
                raise ValueError("the reminder time is already past")
            text = f"{title} — {format_time(starts_at, tz)}"
            if location:
                text += f" @ {location}"
            job_id = _insert_job(user_id, "reminder", text, remind_at)["id"]
        event_id = db.execute(
            "INSERT INTO events (user_id, title, starts_at, ends_at, location, notes, job_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            user_id, title, starts_at, ends_at, location or "", notes or "", job_id,
        ).lastrowid
    return dict(db.query_one("SELECT * FROM events WHERE id = ?", event_id))


def list_events(
    user_id: str, start: Optional[str] = None, end: Optional[str] = None, limit: int = 50
) -> List[Dict[str, Any]]:
    """Events that overlap [start, end). Without `start`: from now on."""
    tz = users.timezone_of(user_id)
    since = parse_time(start, tz) if start else db.now()
    until = parse_time(end, tz) if end else 2**53
    return [
        dict(r)
        for r in db.query(
            "SELECT * FROM events WHERE user_id = ? AND COALESCE(ends_at, starts_at) >= ?"
            " AND starts_at < ? ORDER BY starts_at LIMIT ?",
            user_id, since, until, limit,
        )
    ]


def delete_event(user_id: str, event_id: int) -> bool:
    with db.transaction():
        row = db.query_one(
            "SELECT job_id FROM events WHERE id = ? AND user_id = ?", event_id, user_id
        )
        if not row:
            return False
        if row["job_id"]:
            cancel_job(user_id, row["job_id"])
        db.execute("DELETE FROM events WHERE id = ?", event_id)
    return True
