"""The one door from channels to the agent.

Checks access and rate limits, runs commands, keeps each user's messages in
order, and turns failures into a readable reply.
"""
import asyncio
import logging
from collections import defaultdict
from typing import Awaitable, Callable, Dict, Optional, Set

from agent import commands, users
from agent.core import Agent
from agent.llm import LLMConfigError
from config import settings

logger = logging.getLogger(__name__)

MAX_MESSAGE_CHARS = 8000

Sender = Callable[[str, str], Awaitable[None]]


class Gateway:
    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._limiter = users.RateLimiter()
        self._senders: Dict[str, Sender] = {}
        self._background: Set[asyncio.Task] = set()

    # --- incoming -------------------------------------------------------

    async def handle(self, user_id: str, text: str, name: Optional[str] = None) -> Optional[str]:
        """Return the reply, or None when the message must be ignored."""
        text = text.strip()
        if not text:
            return None
        if not users.is_allowed(user_id):
            logger.info("Ignored message from %s (not in ALLOWED_USERS)", user_id)
            if user_id.startswith("wa:"):
                return None  # stay silent towards the owner's contacts
            return f"অনুমতি নেই। / Not allowed.\nID: {user_id}"

        users.ensure(user_id, name)
        bn = users.ui_language(user_id) == "bn"
        if not self._limiter.allow(user_id, settings.rate_limit_per_minute):
            return "একটু আস্তে! এক মিনিট পরে আবার লেখো।" if bn else "Too fast! Try again in a minute."
        if len(text) > MAX_MESSAGE_CHARS:
            return (
                f"মেসেজ খুব বড় (সর্বোচ্চ {MAX_MESSAGE_CHARS} অক্ষর)।"
                if bn
                else f"Message too long (maximum {MAX_MESSAGE_CHARS} characters)."
            )

        async with self._locks[user_id]:
            try:
                if text.startswith("/"):
                    return await asyncio.to_thread(commands.handle, user_id, text)
                reply = await asyncio.to_thread(lambda: Agent(user_id).chat(text))
            except LLMConfigError as exc:
                logger.error("LLM is not configured: %s", exc)
                return f"{'AI এখনও সেটআপ হয়নি' if bn else 'The AI is not set up yet'}: {exc}"
            except Exception:
                logger.exception("Could not answer %s", user_id)
                return (
                    "দুঃখিত, এখন উত্তর দিতে পারছি না। একটু পরে আবার চেষ্টা করো।"
                    if bn
                    else "Sorry, I cannot answer right now. Please try again in a moment."
                )
        self._spawn(self._compact(user_id))
        return reply

    async def run_task(self, user_id: str, instruction: str) -> str:
        # Without the lock: a long task must not block the user's chat.
        return await asyncio.to_thread(lambda: Agent(user_id).run_task(instruction))

    async def _compact(self, user_id: str) -> None:
        """Summarize old messages after the reply has been returned."""
        async with self._locks[user_id]:
            try:
                await asyncio.to_thread(lambda: Agent(user_id).compact_memory())
            except Exception:
                logger.exception("Could not summarize the conversation of %s", user_id)

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    # --- outgoing -------------------------------------------------------

    def register_sender(self, prefix: str, sender: Sender) -> None:
        self._senders[prefix] = sender

    async def send(self, user_id: str, text: str) -> None:
        """Send a proactive message through the user's own channel."""
        sender = self._senders.get(user_id.split(":")[0])
        if sender is None:
            raise RuntimeError(f"no active channel for {user_id}")
        await sender(user_id, text)
