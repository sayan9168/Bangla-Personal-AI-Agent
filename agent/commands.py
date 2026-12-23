"""Slash commands. They work the same on Telegram, WhatsApp and the dashboard."""
import re
from typing import Callable, Dict, Tuple

from agent import briefing, lists, planner, users, vector_store, weather, workspace
from agent.language import parse_id
from agent.memory import Memory
from agent.tools import ToolContext, describe_expenses, list_calendar_events, list_reminders
from config import settings

LANGUAGES = {"bn": "বাংলা", "en": "English", "banglish": "Banglish", "auto": "auto"}


def _start(user_id: str, arg: str, bn: bool) -> str:
    return (
        f"নমস্কার! আমি {settings.agent_name}।\n"
        "বাংলা, Banglish বা ইংরেজিতে কথা বলতে পারো।\n"
        "Hello! I am your personal AI agent.\n\n/help"
    )


def _help(user_id: str, arg: str, bn: bool) -> str:
    title = "যা যা করতে পারো:" if bn else "What you can do:"
    lines = [f"/{name} — {info[1] if bn else info[2]}" for name, info in COMMANDS.items()]
    tail = (
        "সাধারণ ভাষাতেও বলতে পারো, যেমন: “কাল সকাল ৮টায় ওষুধ খাওয়ার কথা মনে করিয়ে দিও”।"
        if bn
        else 'Plain sentences work too: "remind me tomorrow at 8 to take my medicine".'
    )
    return "\n".join([title, *lines, "", tail])


def _id(user_id: str, arg: str, bn: bool, address: str) -> str:
    text = f"{'তোমার' if bn else 'Your'} ID: {address}"
    others = [a for a in users.addresses(user_id) if a != address]
    if others:
        text += f"\n{'যুক্ত' if bn else 'Linked'}: {', '.join(others)}"
    return text


def _lang(user_id: str, arg: str, bn: bool) -> str:
    choice = arg.lower()
    if choice not in LANGUAGES:
        current = users.get(user_id).get("language") or "auto"
        return f"{'এখন' if bn else 'Current'}: {current}\n/lang bn | en | banglish | auto"
    users.set_language(user_id, None if choice == "auto" else choice)
    bn = users.ui_language(user_id) == "bn"
    return f"{'ভাষা ঠিক করা হয়েছে' if bn else 'Language set'}: {LANGUAGES[choice]}"


def _tz(user_id: str, arg: str, bn: bool) -> str:
    if arg:
        try:
            users.set_timezone(user_id, arg)
        except ValueError:
            hint = "/tz Asia/Kolkata, /tz Asia/Dhaka"
            return f"{'টাইমজোন চিনতে পারিনি। উদাহরণ' if bn else 'Unknown timezone. Try'}: {hint}"
    return f"{'টাইমজোন' if bn else 'Timezone'}: {users.timezone_of(user_id).key}"


def _new(user_id: str, arg: str, bn: bool) -> str:
    Memory(user_id).new_session(arg)
    return "নতুন আলাপ শুরু হলো।" if bn else "Started a new conversation."


def _sessions(user_id: str, arg: str, bn: bool) -> str:
    untitled = "নতুন আলাপ" if bn else "New conversation"
    lines = [
        f"{'▶' if s['current'] else '•'} {s['id']}: {s['title'] or untitled} ({s['messages']})"
        for s in Memory(user_id).sessions()[:20]
    ]
    return "\n".join([*lines, "", "/switch <id>"])


def _switch(user_id: str, arg: str, bn: bool) -> str:
    session_id = parse_id(arg)
    if session_id is not None and Memory(user_id).switch_session(session_id):
        return f"{'এখন আলাপ' if bn else 'Now in conversation'} {session_id}"
    return "এই ID-র কোনো আলাপ নেই। /sessions দেখো।" if bn else "No such conversation. See /sessions."


def _clear(user_id: str, arg: str, bn: bool) -> str:
    Memory(user_id).clear()
    return (
        "এই আলাপ মুছে ফেলা হয়েছে। সেভ করা তথ্য মুছতে: /forget all"
        if bn
        else "Conversation cleared. To erase saved facts too: /forget all"
    )


def _remember(user_id: str, arg: str, bn: bool) -> str:
    if not arg:
        return "/remember <text>"
    memory_id = vector_store.add(user_id, arg[:1000])
    return f"{'মনে রাখলাম' if bn else 'Saved'} (#{memory_id})"


def _memory(user_id: str, arg: str, bn: bool) -> str:
    facts = vector_store.list_facts(user_id)[:50]
    if not facts:
        return "এখনও কিছু সেভ করা নেই।" if bn else "Nothing saved yet."
    return "\n".join(f"#{f['id']} {f['content']}" for f in facts)


def _forget(user_id: str, arg: str, bn: bool) -> str:
    if arg.lower() == "all":
        count = vector_store.delete_all(user_id)
        return f"{count}টি স্মৃতি মুছে ফেলা হয়েছে।" if bn else f"Deleted {count} memories."
    memory_id = parse_id(arg)
    if memory_id is not None and vector_store.delete(user_id, memory_id):
        return "মুছে ফেলা হয়েছে।" if bn else "Deleted."
    return "/forget <id> | /forget all"


def _reminders(user_id: str, arg: str, bn: bool) -> str:
    return list_reminders(ToolContext(user_id)) if planner.list_jobs(user_id) else (
        "কোনো রিমাইন্ডার নেই।" if bn else "No reminders."
    )


def _cancel(user_id: str, arg: str, bn: bool) -> str:
    job_id = parse_id(arg)
    if job_id is not None and planner.cancel_job(user_id, job_id):
        return "বাতিল করা হয়েছে।" if bn else "Cancelled."
    return "/cancel <id> — /reminders"


def _calendar(user_id: str, arg: str, bn: bool) -> str:
    return list_calendar_events(ToolContext(user_id)) if planner.list_events(user_id) else (
        "সামনে কোনো ইভেন্ট নেই।" if bn else "No upcoming events."
    )


def _todo(user_id: str, arg: str, bn: bool) -> str:
    if arg:
        items = [i for i in re.split(r"[\n,;]", arg) if i.strip()]
        lists.add_todos(user_id, items)
    lines = [f"#{t['id']} {t['text']}" for t in lists.todos(user_id)]
    if not lines:
        return "তালিকা খালি। যোগ করো: /todo দুধ, ডিম" if bn else "The list is empty. Add: /todo milk, eggs"
    return "\n".join([*lines, "", "/done <id>"])


def _done(user_id: str, arg: str, bn: bool) -> str:
    todo_id = parse_id(arg)
    if todo_id is not None and lists.set_done(user_id, todo_id):
        return "✅ হয়ে গেছে!" if bn else "✅ Done!"
    return "/done <id> — /todo"


def _spent(user_id: str, arg: str, bn: bool) -> str:
    amount, _, rest = arg.partition(" ")
    value = lists.parse_amount(amount)
    if value is None:
        return "/spent 120 চা বিকেলে" if bn else "/spent 120 food lunch"
    category, _, note = rest.strip().partition(" ")
    e = lists.add_expense(user_id, value, category, note)
    total = lists.expense_report(user_id)["total"]
    month = "এই মাসে মোট" if bn else "This month"
    return f"💰 {lists.money(e['amount'])} {e['category']} (#{e['id']})\n{month}: {lists.money(total)}"


def _expenses(user_id: str, arg: str, bn: bool) -> str:
    start, end = lists.month_range(user_id, arg)
    return describe_expenses(lists.expense_report(user_id, start, end), entries=10)


def _snooze(user_id: str, arg: str, bn: bool) -> str:
    minutes = lists.parse_amount(arg or "10")
    if minutes is None:
        return "/snooze 10"
    job = planner.snooze(user_id, minutes)
    return f"⏰ {planner.format_time(job['next_run'], users.timezone_of(user_id))}: {job['text']}"


def _briefing(user_id: str, arg: str, bn: bool) -> str:
    time, _, city = arg.partition(" ")
    if time.lower() == "off":
        planner.cancel_briefing(user_id)
        return "ব্রিফিং বন্ধ করা হয়েছে।" if bn else "Briefing turned off."
    if time.lower() == "now":
        return briefing.compose(user_id, city.strip() or "Kolkata")
    if not time:
        return "/briefing 08:00 Kolkata | /briefing now Kolkata | /briefing off"
    job = planner.set_briefing(user_id, time, city)
    when = planner.format_time(job["next_run"], users.timezone_of(user_id))
    return f"{'প্রতিদিনের ব্রিফিং চালু। প্রথমবার' if bn else 'Daily briefing is on. First one'}: {when}"


def _weather(user_id: str, arg: str, bn: bool) -> str:
    return weather.as_text(weather.forecast(arg or "Kolkata"), bn)


def _link(user_id: str, arg: str, bn: bool, address: str) -> str:
    """Join two accounts: /link on one, /link CODE on the other."""
    if not arg:
        code = users.link_codes.create(user_id)
        return (
            f"তোমার অন্য অ্যাপ থেকে ১০ মিনিটের মধ্যে পাঠাও:\n/link {code}\n\n"
            "কোডটা কাউকে দেবে না: যে ব্যবহার করবে সে তোমার সব তথ্য দেখতে পাবে।"
            if bn
            else f"Send this from your other app within 10 minutes:\n/link {code}\n\n"
            "Do not share the code: whoever uses it can see all your data."
        )
    code, _, confirmation = arg.partition(" ")
    target = users.link_codes.owner(code)
    if target is None:
        return "কোডটা ভুল বা মেয়াদ শেষ। /link দিয়ে নতুন কোড নাও।" if bn else "Wrong or expired code. Get a new one with /link."
    if target == user_id:
        return "এই দুটো আগে থেকেই যুক্ত।" if bn else "These are already linked."
    if confirmation.strip().lower() not in ("yes", "হ্যাঁ", "ha"):
        owner = f"{users.get(target).get('name') or ''} ({', '.join(users.addresses(target))})".strip()
        return (
            f"এতে তোমার এই অ্যাকাউন্টের সব তথ্য এর সাথে মিলে যাবে: {owner}\n"
            f"এটা যদি তোমারই অ্যাকাউন্ট হয়, পাঠাও:\n/link {code} yes"
            if bn
            else f"This joins all data of this account with: {owner}\n"
            f"If that account is yours, send:\n/link {code} yes"
        )
    users.link_codes.use(code)
    workspace.move_all(user_id, target)
    users.merge(user_id, target)
    vector_store.forget_index(user_id, target)
    return "যুক্ত হয়েছে। এখন সব অ্যাপে একই স্মৃতি।" if bn else "Linked. All your apps now share one memory."


def _unlink(user_id: str, arg: str, bn: bool, address: str) -> str:
    if users.unlink(address):
        return "আলাদা করা হয়েছে। আগের তথ্য মূল অ্যাকাউন্টে আছে।" if bn else "Unlinked. Your data stays with the main account."
    if len(users.addresses(user_id)) > 1:
        return "এটাই মূল অ্যাকাউন্ট। অন্য অ্যাপ থেকে /unlink পাঠাও।" if bn else "This is the main account. Send /unlink from the other app."
    return "এই অ্যাপটা অন্য কিছুর সাথে যুক্ত নয়।" if bn else "This app is not linked to another account."


COMMANDS: Dict[str, Tuple[Callable[..., str], str, str]] = {
    "help": (_help, "সাহায্য", "Show this help"),
    "new": (_new, "নতুন আলাপ শুরু", "Start a new conversation"),
    "sessions": (_sessions, "সব আলাপের তালিকা", "List conversations"),
    "switch": (_switch, "অন্য আলাপে যাও: /switch 3", "Go to another: /switch 3"),
    "clear": (_clear, "এই আলাপ মুছে ফেলো", "Erase this conversation"),
    "remember": (_remember, "কিছু মনে রাখাও", "Save a fact"),
    "memory": (_memory, "সেভ করা তথ্য", "Show saved facts"),
    "forget": (_forget, "তথ্য মোছো: /forget 5 বা all", "Delete facts: /forget 5 or all"),
    "reminders": (_reminders, "রিমাইন্ডার ও টাস্ক", "Reminders and tasks"),
    "cancel": (_cancel, "রিমাইন্ডার বাতিল: /cancel 2", "Cancel one: /cancel 2"),
    "calendar": (_calendar, "সামনের ইভেন্ট", "Upcoming events"),
    "snooze": (_snooze, "শেষ রিমাইন্ডার আবার: /snooze 10", "Last reminder again: /snooze 10"),
    "briefing": (_briefing, "রোজকার ব্রিফিং: /briefing 08:00 Kolkata", "Daily briefing: /briefing 08:00 Kolkata"),
    "weather": (_weather, "আবহাওয়া: /weather Kolkata", "Weather: /weather Kolkata"),
    "todo": (_todo, "কাজের তালিকা: /todo দুধ, ডিম", "To-do list: /todo milk, eggs"),
    "done": (_done, "কাজ শেষ: /done 4", "Finish an item: /done 4"),
    "spent": (_spent, "খরচ লেখো: /spent 120 চা", "Record spending: /spent 120 food"),
    "expenses": (_expenses, "মাসের খরচ: /expenses 2026-12", "Monthly spending: /expenses 2026-12"),
    "link": (_link, "Telegram, WhatsApp ও ড্যাশবোর্ড যুক্ত করো", "Join Telegram, WhatsApp and dashboard"),
    "unlink": (_unlink, "এই অ্যাপ আলাদা করো", "Separate this app"),
    "lang": (_lang, "ভাষা: bn, en, banglish, auto", "Language: bn, en, banglish, auto"),
    "tz": (_tz, "টাইমজোন: /tz Asia/Dhaka", "Timezone: /tz Asia/Dhaka"),
    "id": (_id, "তোমার ID", "Show your ID"),
}


NEED_ADDRESS = {"id", "link", "unlink"}


def handle(user_id: str, text: str, address: str = "") -> str:
    """Run a message that starts with '/'. `address` is where it came from."""
    name, arg = [*text[1:].split(None, 1), "", ""][:2]
    name = name.split("@")[0].lower()  # Telegram sends /help@botname in some clients
    bn = users.ui_language(user_id) == "bn"
    if name == "start":
        return _start(user_id, arg, bn)
    if name not in COMMANDS:
        return "এই কমান্ড চিনি না। /help দেখো।" if bn else "Unknown command. See /help."
    extra = (address or user_id,) if name in NEED_ADDRESS else ()
    try:
        return COMMANDS[name][0](user_id, arg.strip(), bn, *extra)
    except ValueError as exc:
        return f"⚠️ {exc}"
