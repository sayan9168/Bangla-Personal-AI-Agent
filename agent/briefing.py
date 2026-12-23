"""The daily briefing. Built without the LLM, so it is cheap and always correct."""
import datetime as dt
import logging

from agent import lists, planner, users, weather

logger = logging.getLogger(__name__)


def compose(user_id: str, city: str) -> str:
    bn = users.ui_language(user_id) == "bn"
    tz = users.timezone_of(user_id)
    today = lists.today(user_id)
    start, end = f"{today} 00:00", f"{today + dt.timedelta(days=1)} 00:00"
    parts = [f"{'সুপ্রভাত! আজ' if bn else 'Good morning! Today is'} {today:%d-%m-%Y}"]

    try:
        parts.append("🌤 " + weather.as_text(weather.forecast(city, days=1), bn))
    except Exception:  # the rest is still useful
        logger.exception("No weather for the briefing")

    def section(title: str, lines) -> None:
        lines = list(lines)
        if lines:
            parts.append("\n".join([title, *(f"• {line}" for line in lines)]))

    def clock(epoch: int) -> str:
        return dt.datetime.fromtimestamp(epoch, tz).strftime("%H:%M")

    section(
        "📅 আজকের ইভেন্ট" if bn else "📅 Events today",
        (
            f"{clock(e['starts_at'])} {e['title']}" + (f" @ {e['location']}" if e["location"] else "")
            for e in planner.list_events(user_id, start, end)
        ),
    )
    until = planner.parse_time(end, tz)
    section(
        "⏰ আজকের রিমাইন্ডার" if bn else "⏰ Reminders today",
        (
            f"{clock(j['next_run'])} {j['text']}"
            for j in planner.list_jobs(user_id)
            if j["kind"] == "reminder" and j["next_run"] < until
        ),
    )
    todos = lists.todos(user_id)
    section(
        "✅ বাকি কাজ" if bn else "✅ To do",
        [t["text"] for t in todos[:10]] + ([f"+{len(todos) - 10}"] if len(todos) > 10 else []),
    )
    yesterday = (today - dt.timedelta(days=1)).isoformat()
    spent = lists.expense_report(user_id, yesterday, yesterday)["total"]
    if spent:
        parts.append(f"💰 {'গতকালের খরচ' if bn else 'Spent yesterday'}: {lists.money(spent)}")
    return "\n\n".join(parts)
