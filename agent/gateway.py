"""The one door from channels to the agent.

Checks access and rate limits, runs commands, keeps each user's messages in
order, and turns failures into a readable reply.
"""
import asyncio
import logging
import time
from collections import defaultdict
from typing import Awaitable, Callable, Dict, Optional, Set

from openai import APIStatusError

from agent import commands, media, users
from agent.core import Agent
from agent.language import clean_text
from agent.llm import LLMConfigError
from agent.media import Attachment
from config import settings

logger = logging.getLogger(__name__)

MAX_MESSAGE_CHARS = 8000

Sender = Callable[[str, str], Awaitable[None]]


SUMMARY_RETRY_SECONDS = 600
FAILED = {
    True: "দুঃখিত, এখন উত্তর দিতে পারছি না। একটু পরে আবার চেষ্টা করো।",
    False: "Sorry, I cannot answer right now. Please try again in a moment.",
}


class Gateway:
    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._limiter = users.RateLimiter()
        self._senders: Dict[str, Sender] = {}
        self._background: Set[asyncio.Task] = set()
        self._no_summary_until: Dict[str, float] = {}

    # --- incoming -------------------------------------------------------

    async def handle(
        self,
        address: str,
        text: str,
        name: Optional[str] = None,
        attachment: Optional[Attachment] = None,
    ) -> Optional[str]:
        """Return the reply, or None when the message must be ignored."""
        text = clean_text(text).strip()
        if not text and not attachment:
            return None
        if not users.may_write(address):
            logger.info("Ignored message from %s (not in ALLOWED_USERS)", address)
            if address.startswith("wa:"):
                return None  # stay silent towards the owner's contacts
            return f"অনুমতি নেই। / Not allowed.\nID: {address}"

        user_id = users.touch(address)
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
                if text.startswith("/") and not attachment:
                    return await asyncio.to_thread(commands.handle, user_id, text, address)
                heard = ""
                if attachment:
                    if (attachment.size or 0) > media.MAX_BYTES:
                        raise media.too_large()
                    data = await attachment.load()
                    understood = await asyncio.to_thread(
                        media.understand, user_id, attachment, data, text
                    )
                    text, heard = clean_text(understood.text), understood.heard
                reply = await asyncio.to_thread(lambda: Agent(user_id).chat(text))
                if heard:
                    reply = f"🎤 “{heard}”\n\n{reply}"
            except media.MediaError as exc:
                return exc.bn if bn else exc.en
            except APIStatusError as exc:
                logger.error("The model refused the request of %s: %s", user_id, exc)
                if exc.status_code not in (413, 429):
                    return FAILED[bn]
                return (
                    "AI সার্ভিসের লিমিট শেষ। এক মিনিট পরে আবার লেখো; তাতেও না হলে /new দিয়ে নতুন আলাপ শুরু করো।"
                    if bn
                    else "The AI service's limit is reached. Try again in a minute; if that does not"
                    " help, start a new conversation with /new."
                )
            except LLMConfigError as exc:
                logger.error("LLM is not configured: %s", exc)
                return f"{'AI এখনও সেটআপ হয়নি' if bn else 'The AI is not set up yet'}: {exc}"
            except Exception:
                logger.exception("Could not answer %s", user_id)
                return FAILED[bn]
        self._spawn(self._compact(user_id))
        return reply

    async def run_task(self, user_id: str, instruction: str) -> str:
        # Without the lock: a long task must not block the user's chat.
        return await asyncio.to_thread(lambda: Agent(user_id).run_task(instruction))

    async def _compact(self, user_id: str) -> None:
        """Summarize old messages after the reply has been returned."""
        if time.monotonic() < self._no_summary_until.get(user_id, 0):
            return
        async with self._locks[user_id]:
            try:
                await asyncio.to_thread(lambda: Agent(user_id).compact_memory())
            except Exception:
                logger.exception("Could not summarize the conversation of %s", user_id)
                # Not after every message: each attempt costs a request.
                self._no_summary_until[user_id] = time.monotonic() + SUMMARY_RETRY_SECONDS

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    # --- outgoing -------------------------------------------------------

    def register_sender(self, prefix: str, sender: Sender) -> None:
        self._senders[prefix] = sender

    async def send(self, user_id: str, text: str) -> None:
        """Send a proactive message to the address the user used last.

        If that channel is down the user's other addresses are tried. The
        dashboard comes last, because it cannot notify anyone.
        """
        addresses = sorted(
            filter(users.may_write, users.addresses(user_id)), key=lambda a: a.startswith("web:")
        )
        error: Exception = RuntimeError(f"no active channel for {user_id}")
        for address in addresses:
            sender = self._senders.get(address.split(":")[0])
            if sender is None:
                continue
            try:
                return await sender(address, text)
            except Exception as exc:
                logger.warning("Could not send to %s: %s", address, exc)
                error = exc
        raise error
