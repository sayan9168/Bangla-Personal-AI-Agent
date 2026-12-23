"""Read-only IMAP access. Messages are never marked as read."""
import email
import email.policy
import html
import imaplib
import re
from typing import Dict, List

from config import settings


def fetch(limit: int = 5, unread_only: bool = True) -> List[Dict[str, str]]:
    """Newest messages first."""
    limit = max(1, min(int(limit), 20))
    with imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port, timeout=30) as client:
        client.login(settings.imap_user, settings.imap_password)
        folder = settings.imap_folder.replace("\\", "\\\\").replace('"', '\\"')
        status, data = client.select(f'"{folder}"', readonly=True)
        if status != "OK":
            raise RuntimeError(f"cannot open mail folder {settings.imap_folder}")
        _, data = client.uid("SEARCH", "UNSEEN" if unread_only else "ALL")
        messages = []
        for uid in reversed((data[0] or b"").split()[-limit:]):
            # Partial fetch: enough for headers and text, not for attachments.
            _, parts = client.uid("FETCH", uid.decode(), "(BODY.PEEK[]<0.100000>)")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if raw:
                messages.append(parse(raw))
        return messages


def parse(raw: bytes) -> Dict[str, str]:
    message = email.message_from_bytes(raw, policy=email.policy.default)
    body = message.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        try:
            text = body.get_content()
        except (LookupError, ValueError):  # unknown or broken charset
            text = (body.get_payload(decode=True) or b"").decode("utf-8", errors="replace")
        if body.get_content_type() == "text/html":
            text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
            text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return {
        "from": str(message.get("From", "")),
        "subject": str(message.get("Subject", "")),
        "date": str(message.get("Date", "")),
        "text": " ".join(text.split())[:1000],
    }
