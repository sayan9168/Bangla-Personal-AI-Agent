"""
Bangla Personal AI Agent - Entry point
"""
import logging
from config import settings
from channels.telegram_bot import run_telegram_bot
from channels.whatsapp_bot import run_whatsapp_bot

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main():
    logger.info(f"Starting {settings.agent_name}")
    logger.info(f"LLM Provider: {settings.llm_provider} | Model: {settings.model_name}")
    logger.info(f"Default language: {settings.default_language}")

    # Start Telegram (blocking for MVP)
    if settings.telegram_bot_token:
        run_telegram_bot()
    else:
        logger.warning("No TELEGRAM_BOT_TOKEN set. Telegram bot will not start.")

    # WhatsApp (non-blocking stub for now)
    if settings.whatsapp_enabled:
        run_whatsapp_bot()


if __name__ == "__main__":
    main()
