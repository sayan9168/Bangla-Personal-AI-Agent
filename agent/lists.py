"""To-do list and expense book."""
import datetime as dt
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from agent import db, users
from agent.language import BANGLA_DIGITS
from config import settings

MAX_OPEN_TODOS = 200

# --- to-do ----------------------------------------------------------------


def add_todos(user_id: str, items: List[str]) -> List[int]:
    items = [" ".join(i.split())[:500] for i in items if i.strip()]
    if not items:
        raise ValueError("nothing to add")
    with db.transaction():
        if len(todos(user_id)) + len(items) > MAX_OPEN_TODOS:
            raise ValueError(f"the list is full (limit {MAX_OPEN_TODOS} open items)")
        return [
            db.execute(
                "INSERT INTO todos (user_id, text, created_at) VALUES (?, ?, ?)",
                user_id, item, db.now(),
            ).lastrowid
            for item in items
        ]


def todos(user_id: str) -> List[Dict[str, Any]]:
    """Open items, oldest first."""
    return [
        dict(r)
        for r in db.query(
            "SELECT * FROM todos WHERE user_id = ? AND done_at IS NULL ORDER BY id", user_id
        )
    ]


def set_done(user_id: str, todo_id: int) -> bool:
    return (
        db.execute(
            "UPDATE todos SET done_at = ? WHERE id = ? AND user_id = ? AND done_at IS NULL",
            db.now(), todo_id, user_id,
        ).rowcount
        > 0
    )


# --- expenses -------------------------------------------------------------


def today(user_id: str) -> dt.date:
    return dt.datetime.now(users.timezone_of(user_id)).date()


def parse_day(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value.strip().translate(BANGLA_DIGITS)[:10])
    except ValueError:
        raise ValueError(f"cannot read date {value!r}, use YYYY-MM-DD") from None


def parse_amount(value: str) -> Optional[float]:
    """'120', '১,২০০.৫০' or '₹120' -> number; None when it is not an amount."""
    text = re.sub(r"[৳₹$,]|(?i:rs\.?|tk\.?|taka)", "", value.translate(BANGLA_DIGITS)).strip()
    return float(text) if re.fullmatch(r"\d{1,12}(\.\d+)?", text) else None


def money(amount: int) -> str:
    """1234567 -> ₹12,345.67 with South Asian grouping (1,00,000)."""
    whole, cents = divmod(abs(amount), 100)
    digits = str(whole)
    head, tail = digits[:-3], digits[-3:]
    head = re.sub(r"(?<=\d)(?=(\d{2})+$)", ",", head)
    text = f"{head},{tail}" if head else tail
    return f"{'-' if amount < 0 else ''}{settings.currency}{text}" + (f".{cents:02d}" if cents else "")


def add_expense(
    user_id: str, amount: float, category: str = "", note: str = "", day: str = ""
) -> Dict[str, Any]:
    amount = float(amount)
    if not (math.isfinite(amount) and 0.01 <= amount <= 1e11):
        raise ValueError("the amount must be more than 0")
    date = parse_day(day) if day else today(user_id)
    expense_id = db.execute(
        "INSERT INTO expenses (user_id, amount, category, note, day, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        user_id, round(amount * 100), " ".join(category.lower().split())[:40] or "other",
        " ".join(note.split())[:200], date.isoformat(), db.now(),
    ).lastrowid
    return dict(db.query_one("SELECT * FROM expenses WHERE id = ?", expense_id))


def month_range(user_id: str, month: str = "") -> Tuple[str, str]:
    """First and last day of 'YYYY-MM', default this month."""
    first = parse_day(f"{month.strip()}-01") if month else today(user_id).replace(day=1)
    last = (first + dt.timedelta(days=31)).replace(day=1) - dt.timedelta(days=1)
    return first.isoformat(), last.isoformat()


def expense_report(user_id: str, start: str = "", end: str = "") -> Dict[str, Any]:
    """Total, sums per category and entries between two days (both included)."""
    default_start, default_end = month_range(user_id)
    start = parse_day(start).isoformat() if start else default_start
    end = parse_day(end).isoformat() if end else max(default_end, start)
    where = "FROM expenses WHERE user_id = ? AND day BETWEEN ? AND ?"
    params = (user_id, start, end)
    categories = db.query(
        f"SELECT category, SUM(amount) AS amount, COUNT(*) AS count {where}"
        " GROUP BY category ORDER BY amount DESC",
        *params,
    )
    entries = db.query(f"SELECT * {where} ORDER BY day DESC, id DESC", *params)
    return {
        "start": start,
        "end": end,
        "total": sum(c["amount"] for c in categories),
        "categories": [dict(c) for c in categories],
        "entries": [dict(e) for e in entries],
    }


def delete_expense(user_id: str, expense_id: int) -> bool:
    return (
        db.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?", expense_id, user_id
        ).rowcount
        > 0
    )
