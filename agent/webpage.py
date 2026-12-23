"""Fetch a public web page as text, without giving access to our own network."""
import ipaddress
import re
import socket
from typing import Any, Dict, Iterable, Set
from urllib.parse import urljoin, urlsplit

import httpx

from agent.documents import extract_text, html_to_text

MAX_BYTES = 3_000_000
MAX_REDIRECTS = 5
_URL = re.compile(
    r"(?:https?://)?(?:[\w-]+\.)+[^\W\d_]{2,}(?::\d+)?(?:[/?#][^\s<>\"'`]*)?", re.IGNORECASE
)
# IPv6 ranges that can carry a private IPv4 address inside.
_TUNNELS = [ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32")]


def urls_in(texts: Iterable[str]) -> Set[str]:
    """Normalized URLs that appear in the texts."""
    return {normalize(m) for text in texts for m in _URL.findall(text or "")}


def normalize(url: str) -> str:
    url = url.strip().rstrip(".,;:!?)]}।*_")
    url = re.sub(r"^https?://", "", url, flags=re.IGNORECASE)
    host, slash, path = url.partition("/")
    return (host.lower().removeprefix("www.") + slash + path).rstrip("/")


def fetch(url: str) -> str:
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = "https://" + url
    for _ in range(MAX_REDIRECTS + 1):
        with httpx.Client(timeout=20.0, trust_env=False) as client:
            with client.stream("GET", **_pinned(url)) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                if response.is_error:
                    raise ValueError(f"the site answered with status {response.status_code}")
                data = bytearray()
                for chunk in response.iter_bytes():
                    data += chunk
                    if len(data) > MAX_BYTES:
                        break
                return _to_text(url, response, bytes(data[:MAX_BYTES]))
    raise ValueError("too many redirects")


def _pinned(url: str) -> Dict[str, Any]:
    """Connect to the address we checked, so DNS cannot change in between."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("only http and https addresses are supported")
    if parts.port not in (None, 80, 443) or parts.username is not None:
        raise ValueError("this address is not allowed")
    address = _public_address(parts.hostname)
    host = f"[{address}]" if ":" in address else address
    port = f":{parts.port}" if parts.port else ""
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    return {
        "url": f"{parts.scheme}://{host}{port}{path}",
        "headers": {
            "Host": parts.netloc,
            "User-Agent": "Mozilla/5.0 (compatible; BanglaAgent/1.0)",
            "Accept": "text/html,application/pdf,text/*;q=0.9,*/*;q=0.5",
        },
        "extensions": {"sni_hostname": parts.hostname},  # also used to verify the certificate
    }


def _public_address(host: str) -> str:
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise ValueError(f"cannot find the site {host}") from None
    addresses = [info[4][0].partition("%")[0] for info in infos]
    for address in addresses:
        ip = ipaddress.ip_address(address)
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast or any(
            ip.version == net.version and ip in net for net in _TUNNELS
        ):
            raise ValueError("this address is not public")
    return addresses[0]


def _to_text(url: str, response: httpx.Response, data: bytes) -> str:
    kind = response.headers.get("content-type", "").partition(";")[0].strip().lower()
    if kind == "application/pdf":
        return extract_text("page.pdf", data)
    if kind and not (kind.startswith("text/") or kind.endswith(("json", "xml"))):
        raise ValueError(f"cannot read this kind of page ({kind})")
    try:
        text = data.decode(response.charset_encoding or "utf-8", errors="replace")
    except LookupError:
        text = data.decode("utf-8", errors="replace")
    if kind in ("text/html", "application/xhtml+xml", ""):
        text = html_to_text(text)
    return text or "The page has no readable text."
