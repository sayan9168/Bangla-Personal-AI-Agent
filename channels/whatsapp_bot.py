"""WhatsApp channel, Python side.

WhatsApp Web is handled by the Node process in bridge/whatsapp (Baileys):

    WhatsApp <-> bridge/whatsapp/index.js <-> POST /bridge/whatsapp/incoming (web/app.py)
                                          <-- POST /send, GET /status, GET /media (this file)

Both directions carry the shared secret in the X-Bridge-Secret header.
"""
import asyncio
import logging
import os
import secrets
import shutil
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

from agent import db, users
from agent.gateway import Gateway
from agent.media import Attachment
from config import settings

logger = logging.getLogger(__name__)

BRIDGE_DIR = Path(__file__).resolve().parent.parent / "bridge" / "whatsapp"


class WhatsAppChannel:
    def __init__(self, gateway: Gateway):
        self.gateway = gateway
        self.managed = not settings.whatsapp_bridge_url
        self.url = (
            settings.whatsapp_bridge_url or f"http://127.0.0.1:{settings.whatsapp_bridge_port}"
        ).rstrip("/")
        self.secret = settings.bridge_secret or (secrets.token_hex(24) if self.managed else "")
        self.problem = ""

    async def run(self) -> None:
        if not settings.whatsapp_enabled:
            logger.info("WhatsApp is disabled (WHATSAPP_ENABLED=false)")
            return
        if not self.secret:
            self._fail("BRIDGE_SECRET is required together with WHATSAPP_BRIDGE_URL")
            return
        self.gateway.register_sender("wa", self.send)
        if self.managed:
            await self._supervise()

    async def _supervise(self) -> None:
        """Keep the local Node bridge running."""
        node = shutil.which("node")
        if not node:
            self._fail("Node.js 20+ is not installed")
            return
        if not (BRIDGE_DIR / "node_modules").is_dir():
            self._fail("run `npm ci` in bridge/whatsapp first")
            return
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": os.environ.get("HOME", ""),
            "BRIDGE_SECRET": self.secret,
            "BRIDGE_HOST": "127.0.0.1",
            "BRIDGE_PORT": str(settings.whatsapp_bridge_port),
            "AGENT_URL": f"http://127.0.0.1:{settings.web_port}",
            "SESSION_DIR": str((db.data_dir() / "whatsapp-session").resolve()),
        }
        delay = 2
        while True:
            started = asyncio.get_running_loop().time()
            process = await asyncio.create_subprocess_exec(node, "index.js", cwd=BRIDGE_DIR, env=env)
            try:
                code = await process.wait()
            finally:
                if process.returncode is None:
                    process.terminate()
                    await process.wait()
            if asyncio.get_running_loop().time() - started > 60:
                delay = 2
            logger.warning("WhatsApp bridge stopped (code %s), restarting in %ss", code, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120)

    def _fail(self, problem: str) -> None:
        self.problem = problem
        logger.error("WhatsApp is off: %s", problem)

    # --- incoming, called by web/app.py ---------------------------------

    def valid_secret(self, value: Optional[str]) -> bool:
        return bool(self.secret) and secrets.compare_digest(
            (value or "").encode(), self.secret.encode()
        )

    async def on_message(
        self,
        phone: str,
        text: str,
        is_self: bool,
        name: Optional[str],
        attachment: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        user_id = f"wa:{phone}"
        if is_self:  # the owner writing in their own "Message yourself" chat
            users.set_owner(user_id)
        file = None
        if attachment:

            async def load() -> bytes:
                return (await self._request("GET", f"/media/{attachment['id']}")).content

            file = Attachment(attachment["name"], attachment["mime"], load, attachment["size"])
        return await self.gateway.handle(user_id, text, name, file)

    # --- bridge API -----------------------------------------------------

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.request(
                method, self.url + path, headers={"X-Bridge-Secret": self.secret}, **kwargs
            )
        if r.is_error:
            raise RuntimeError(f"WhatsApp bridge: {r.status_code} {r.text[:200]}")
        return r

    async def send(self, user_id: str, text: str) -> None:
        await self._request("POST", "/send", json={"to": user_id.removeprefix("wa:"), "text": text})

    async def status(self) -> Dict[str, Any]:
        """{"state": disabled|error|starting|qr|connected|..., "qr", "me", "error"}"""
        if not settings.whatsapp_enabled:
            return {"state": "disabled"}
        if self.problem:
            return {"state": "error", "error": self.problem}
        try:
            return (await self._request("GET", "/status")).json()
        except (httpx.HTTPError, RuntimeError) as exc:
            return {"state": "starting", "error": str(exc) or type(exc).__name__}

    async def logout(self) -> None:
        await self._request("POST", "/logout")
