import asyncio
import contextlib
import logging
from typing import List, Optional

from telegram import BotCommand, Message, Update
from telegram.constants import ChatAction, MessageLimit
from telegram.error import InvalidToken, TelegramError
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from agent.commands import COMMANDS
from agent.gateway import Gateway
from agent.media import MAX_BYTES, Attachment
from config import settings

logger = logging.getLogger(__name__)


CONTENT = (
    filters.TEXT | filters.VOICE | filters.AUDIO | filters.PHOTO | filters.Document.ALL
)


def attachment_of(message: Message) -> Optional[Attachment]:
    if message.photo:
        fitting = [p for p in message.photo if (p.file_size or 0) <= MAX_BYTES]
        file, name, mime = (fitting or message.photo)[-1], "photo.jpg", "image/jpeg"
    elif message.voice:
        file, name, mime = message.voice, "voice.ogg", message.voice.mime_type or "audio/ogg"
    elif message.audio or message.document:
        file = message.audio or message.document
        name, mime = file.file_name or "file", file.mime_type or ""
    else:
        return None

    async def load() -> bytes:
        return bytes(await (await file.get_file()).download_as_bytearray())

    return Attachment(name, mime, load, file.file_size)


def split_message(text: str, limit: int = MessageLimit.MAX_TEXT_LENGTH) -> List[str]:
    """Split long text at line or word ends to fit Telegram's limit."""
    parts = []
    while len(text) > limit:
        cut = max(text.rfind("\n", 0, limit), 0) or max(text.rfind(" ", 0, limit), 0) or limit
        parts.append(text[:cut])
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts


class TelegramChannel:
    def __init__(self, gateway: Gateway):
        self.gateway = gateway
        self.app: Optional[Application] = None
        self.state = "disabled"

    async def run(self) -> None:
        """Connect, retrying while the network is down, then poll until cancelled."""
        if not settings.telegram_bot_token:
            logger.warning("No TELEGRAM_BOT_TOKEN set. Telegram is off.")
            return
        self.state = "connecting"
        delay = 5
        while True:
            app = (
                Application.builder()
                .token(settings.telegram_bot_token)
                .concurrent_updates(True)  # one slow answer must not block other users
                .build()
            )
            # Private chats only: replies can contain the user's personal data.
            app.add_handler(
                MessageHandler(
                    CONTENT & filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE,
                    self._on_message,
                )
            )
            try:
                await app.initialize()
                break
            except InvalidToken:
                logger.error("Telegram rejected TELEGRAM_BOT_TOKEN. Telegram is off.")
                self.state = "invalid token"
                return
            except TelegramError as exc:
                logger.warning("Telegram is not reachable (%s), retrying in %ss", exc, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 300)

        self.app = app
        try:
            with contextlib.suppress(TelegramError):
                await app.bot.set_my_commands(
                    [BotCommand(name, info[2]) for name, info in COMMANDS.items()]
                )
            await app.start()
            await app.updater.start_polling(
                allowed_updates=[Update.MESSAGE], bootstrap_retries=-1
            )
            self.gateway.register_sender("tg", self.send)
            self.state = "connected"
            logger.info("Telegram bot @%s is running", app.bot.username)
            await asyncio.Event().wait()
        finally:
            self.state = "stopped"
            if app.updater.running:
                await app.updater.stop()
            if app.running:
                await app.stop()
            await app.shutdown()

    async def send(self, user_id: str, text: str) -> None:
        for part in split_message(text):
            await self.app.bot.send_message(int(user_id.removeprefix("tg:")), part)

    async def _on_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        user = update.effective_user
        typing = asyncio.create_task(self._typing(context, update.effective_chat.id))
        try:
            message = update.message
            reply = await self.gateway.handle(
                f"tg:{user.id}",
                message.text or message.caption or "",
                user.full_name,
                attachment_of(message),
            )
        finally:
            typing.cancel()
        for part in split_message(reply or ""):
            await update.message.reply_text(part)

    @staticmethod
    async def _typing(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
        with contextlib.suppress(TelegramError):
            while True:
                await context.bot.send_chat_action(chat_id, ChatAction.TYPING)
                await asyncio.sleep(4.5)
