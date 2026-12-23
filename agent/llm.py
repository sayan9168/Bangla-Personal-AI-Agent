import json
import re
from typing import Any, Dict, List, Optional

import httpx
from openai import OpenAI

from config import settings


class LLMConfigError(RuntimeError):
    """The provider is not configured (missing key)."""


class LLMClient:
    """One interface over OpenAI, Groq and Ollama.

    `chat` returns {"content": str, "tool_calls": [{"id", "name", "arguments"}]}
    with `arguments` always a dict.
    """

    def __init__(self):
        self.provider = settings.llm_provider
        self.model = settings.model
        self.client: Optional[OpenAI] = None
        if self.provider == "ollama":
            return

        key = settings.openai_api_key if self.provider == "openai" else settings.groq_api_key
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

        msg = self.client.chat.completions.create(**kwargs).choices[0].message
        return {
            "content": msg.content or "",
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
            "content": message.get("content") or "",
            "tool_calls": [
                {
                    "id": f"call_{i}",
                    "name": call["function"]["name"],
                    "arguments": _parse_arguments(call["function"].get("arguments")),
                }
                for i, call in enumerate(message.get("tool_calls") or [])
            ],
        }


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
    return message
