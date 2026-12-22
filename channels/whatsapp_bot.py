"""
WhatsApp channel (stub).

Recommended approach for production:
1. Use a Node.js bridge with Baileys (https://github.com/WhiskeySockets/Baileys)
   or whatsapp-web.js
2. Bridge talks to this Python agent via HTTP / WebSocket
3. This file will become the Python-side receiver

For now this is a clear placeholder so other AIs know exactly what to implement.
"""

from config import settings
import logging

logger = logging.getLogger(__name__)


def run_whatsapp_bot():
    if not settings.whatsapp_enabled:
        logger.info("WhatsApp is disabled (WHATSAPP_ENABLED=false)")
        return

    logger.warning(
        "WhatsApp channel is not fully implemented yet.\n"
        "See docs/AI_CONTINUATION.md for the recommended implementation plan.\n"
        "Suggested stack: Baileys (Node) + HTTP bridge to this Python agent."
    )
    # Future: start HTTP server that receives messages from Node bridge
    # and calls Agent.chat(...)
