"""
Bangla Personal AI Agent - Entry point

One process runs the web server, Telegram, the WhatsApp bridge and the scheduler.
"""
import asyncio
import logging
import signal

import uvicorn

from agent.gateway import Gateway
from agent.scheduler import Scheduler
from channels.telegram_bot import TelegramChannel
from channels.whatsapp_bot import WhatsAppChannel
from config import settings
from web.app import create_app

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
# httpx logs full URLs, and Telegram URLs contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("main")


async def supervised(name: str, coro) -> None:
    """A crash in one part is logged and leaves the others running."""
    try:
        await coro
    except Exception:
        logger.exception("%s stopped because of an error", name)


async def run() -> None:
    logger.info("Starting %s", settings.agent_name)
    logger.info("LLM: %s | %s", settings.llm_provider, settings.model)
    if settings.telegram_bot_token and not settings.allowed_users:
        logger.warning("ALLOWED_USERS is empty: anyone on Telegram can use this bot and your LLM key")

    gateway = Gateway()
    telegram = TelegramChannel(gateway)
    whatsapp = WhatsAppChannel(gateway)
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(gateway, telegram, whatsapp),
            host=settings.web_host,
            port=settings.web_port,
            log_level="warning",
            timeout_graceful_shutdown=10,
        )
    )
    background = [
        asyncio.create_task(supervised("Telegram", telegram.run())),
        asyncio.create_task(supervised("WhatsApp", whatsapp.run())),
        asyncio.create_task(supervised("Scheduler", Scheduler(gateway).run())),
    ]
    logger.info("Dashboard: http://%s:%s", settings.web_host, settings.web_port)
    try:
        await server.serve()  # returns on Ctrl+C or SIGTERM
    finally:
        for task in background:
            task.cancel()
        await asyncio.gather(*background, return_exceptions=True)


if __name__ == "__main__":
    # uvicorn handles these signals, then raises them again for the previous
    # handler. The default one would kill us before the bridge is stopped.
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: None)
    asyncio.run(run())
