import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from agent.core import Agent
from config import settings

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"নমস্কার! আমি {settings.agent_name}।\n"
        "বাংলা বা ইংরেজিতে কথা বলতে পারো।\n"
        "Hello! I am your personal AI agent."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user_id = update.effective_user.id
    text = update.message.text.strip()

    # Simple language detection heuristic
    language = "bn" if any("\u0980" <= c <= "\u09FF" for c in text) else "en"

    agent = Agent(user_id=user_id, language=language)
    reply = agent.chat(text)

    await update.message.reply_text(reply)


async def clear_memory(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    agent = Agent(user_id=user_id)
    agent.memory.clear()
    await update.message.reply_text("Memory cleared. / মেমোরি মুছে ফেলা হয়েছে।")


def run_telegram_bot():
    if not settings.telegram_bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN is missing in .env")

    app = Application.builder().token(settings.telegram_bot_token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("clear", clear_memory))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Telegram bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
