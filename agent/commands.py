"""Slash commands. They work the same on Telegram, WhatsApp and the dashboard."""
from typing import Callable, Dict, Tuple

from agent import planner, users, vector_store
from agent.memory import Memory
from agent.tools import ToolContext, list_calendar_events, list_reminders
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


def _id(user_id: str, arg: str, bn: bool) -> str:
    return f"{'তোমার' if bn else 'Your'} ID: {user_id}"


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
        except Exception:  # zoneinfo raises several types for bad names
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
    if arg.isdigit() and Memory(user_id).switch_session(int(arg)):
        return f"{'এখন আলাপ' if bn else 'Now in conversation'} {int(arg)}"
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
    arg = arg.lstrip("#")
    if arg.lower() == "all":
        count = vector_store.delete_all(user_id)
        return f"{count}টি স্মৃতি মুছে ফেলা হয়েছে।" if bn else f"Deleted {count} memories."
    if arg.isdigit() and vector_store.delete(user_id, int(arg)):
        return "মুছে ফেলা হয়েছে।" if bn else "Deleted."
    return "/forget <id> | /forget all"


def _reminders(user_id: str, arg: str, bn: bool) -> str:
    return list_reminders(ToolContext(user_id)) if planner.list_jobs(user_id) else (
        "কোনো রিমাইন্ডার নেই।" if bn else "No reminders."
    )


def _cancel(user_id: str, arg: str, bn: bool) -> str:
    arg = arg.lstrip("#")
    if arg.isdigit() and planner.cancel_job(user_id, int(arg)):
        return "বাতিল করা হয়েছে।" if bn else "Cancelled."
    return "/cancel <id> — /reminders"


def _calendar(user_id: str, arg: str, bn: bool) -> str:
    return list_calendar_events(ToolContext(user_id)) if planner.list_events(user_id) else (
        "সামনে কোনো ইভেন্ট নেই।" if bn else "No upcoming events."
    )


COMMANDS: Dict[str, Tuple[Callable[[str, str, bool], str], str, str]] = {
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
    "lang": (_lang, "ভাষা: bn, en, banglish, auto", "Language: bn, en, banglish, auto"),
    "tz": (_tz, "টাইমজোন: /tz Asia/Dhaka", "Timezone: /tz Asia/Dhaka"),
    "id": (_id, "তোমার ID", "Show your ID"),
}


def handle(user_id: str, text: str) -> str:
    """Run a message that starts with '/'."""
    name, _, arg = text[1:].partition(" ")
    name = name.split("@")[0].lower()  # Telegram sends /help@botname in some clients
    bn = users.ui_language(user_id) == "bn"
    if name == "start":
        return _start(user_id, arg, bn)
    if name not in COMMANDS:
        return "এই কমান্ড চিনি না। /help দেখো।" if bn else "Unknown command. See /help."
    return COMMANDS[name][0](user_id, arg.strip(), bn)
