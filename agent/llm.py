import json
import logging
import re
from typing import Any, Dict, List, Optional

import httpx
from openai import BadRequestError, OpenAI

from config import DEFAULT_MODELS, settings

logger = logging.getLogger(__name__)


class LLMConfigError(RuntimeError):
    """The provider is not configured (missing key)."""


class LLMClient:
    """The configured model, with the fallback provider behind it."""

    def __init__(self):
        self.clients: List[ProviderClient] = []
        problem = None
        fallback = settings.fallback_provider
        for provider, model in (
            (settings.llm_provider, settings.model),
            (fallback, settings.fallback_model or DEFAULT_MODELS.get(fallback, "")),
        ):
            if not provider:
                continue
            try:
                # With a fallback behind it, the main model need not be waited for.
                retries = 0 if fallback and not self.clients else 2
                self.clients.append(ProviderClient(provider, model, retries))
            except LLMConfigError as exc:
                problem = problem or exc
        if not self.clients:
            raise problem

    def chat(
        self, messages: List[Dict[str, Any]], tools: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        for client in self.clients[:-1]:
            try:
                return client.chat(messages, tools)
            except Exception as exc:
                logger.warning("%s failed (%s), using the fallback", client.provider, exc)
        return self.clients[-1].chat(messages, tools)


class ProviderClient:
    """One interface over OpenAI, Groq and Ollama.

    `chat` returns {"content": str, "tool_calls": [{"id", "name", "arguments"}]}
    with `arguments` always a dict.
    """

    def __init__(self, provider: str, model: str, retries: int = 2):
        self.provider = provider
        self.model = model
        self.client: Optional[OpenAI] = None
        if self.provider == "ollama":
            return

        key = settings.api_key(provider)
        if not key:
            raise LLMConfigError(f"{self.provider.upper()}_API_KEY is not set in .env")
        base_url = "https://api.groq.com/openai/v1" if self.provider == "groq" else None
        self.client = OpenAI(api_key=key, base_url=base_url, timeout=120.0)

    def _reasoning_effort(self) -> str:
        if settings.reasoning_effort:
            return settings.reasoning_effort
        # These models reject tools on Chat Completions unless reasoning is off.
        if self.provider == "openai" and re.match(r"gpt-6-(luna|sol)", self.model):
            return "none"
        return ""

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict]] = None,
    ) -> Dict[str, Any]:
        if self.client is None:
            return self._ollama_chat(messages, tools)

        # `name` on tool results is only for Ollama; it is not part of this API.
        messages = [
            {k: v for k, v in m.items() if k != "name"} if m["role"] == "tool" else m
            for m in messages
        ]
        kwargs: Dict[str, Any] = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
        if effort := self._reasoning_effort():
            kwargs["reasoning_effort"] = effort

        try:
            response = self.client.chat.completions.create(**kwargs)
        except BadRequestError as exc:
            # Groq answers this when the model wrote a malformed tool call. Usually
            # the next attempt is fine.
            if exc.code != "tool_use_failed":
                raise
            response = self.client.chat.completions.create(**kwargs)
        if not response.choices:
            return {"content": "", "tool_calls": []}
        msg = response.choices[0].message
        return {
            "content": _visible(msg.content),
            "tool_calls": [
                {
                    "id": call.id,
                    "name": call.function.name,
                    "arguments": _parse_arguments(call.function.arguments),
                }
                for call in msg.tool_calls or []
            ],
        }

    def _ollama_chat(
        self, messages: List[Dict[str, Any]], tools: Optional[List[Dict]]
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [_to_ollama(m) for m in messages],
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
        url = f"{settings.ollama_base_url.rstrip('/')}/api/chat"
        with httpx.Client(timeout=300.0) as client:
            r = client.post(url, json=payload)
            if r.status_code == 400 and tools and "does not support tools" in r.text:
                payload.pop("tools")
                r = client.post(url, json=payload)
            r.raise_for_status()
            message = r.json().get("message", {})
        return {
            "content": _visible(message.get("content")),
            "tool_calls": [
                {
                    "id": f"call_{i}",
                    "name": call["function"]["name"],
                    "arguments": _parse_arguments(call["function"].get("arguments")),
                }
                for i, call in enumerate(message.get("tool_calls") or [])
            ],
        }


def _visible(content: Optional[str]) -> str:
    """Drop the reasoning that some open models put in front of the answer."""
    return re.sub(r"(?s)^\s*<think>.*?</think>\s*", "", content or "")


def _parse_arguments(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _to_ollama(message: Dict[str, Any]) -> Dict[str, Any]:
    """Ollama takes tool arguments as objects and names tools with `tool_name`."""
    if message["role"] == "tool":
        return {
            "role": "tool",
            "tool_name": message["name"],
            "content": message["content"],
        }
    if message.get("tool_calls"):
        return {
            "role": "assistant",
            "content": message.get("content") or "",
            "tool_calls": [
                {
                    "function": {
                        "name": call["function"]["name"],
                        "arguments": _parse_arguments(call["function"]["arguments"]),
                    }
                }
                for call in message["tool_calls"]
            ],
        }
    if isinstance(message["content"], list):  # text and images
        parts = message["content"]
        return {
            "role": message["role"],
            "content": "\n".join(p["text"] for p in parts if p["type"] == "text"),
            "images": [
                p["image_url"]["url"].partition(",")[2] for p in parts if p["type"] == "image_url"
            ],
        }
    return message
