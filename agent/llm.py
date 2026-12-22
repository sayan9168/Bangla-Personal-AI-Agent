from typing import List, Dict, Any, Optional
import httpx
from openai import OpenAI
from config import settings


class LLMClient:
    def __init__(self):
        self.provider = settings.llm_provider
        self.model = settings.model_name

        if self.provider == "openai":
            self.client = OpenAI(api_key=settings.openai_api_key)
        elif self.provider == "groq":
            self.client = OpenAI(
                api_key=settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
            )
        else:
            self.client = None  # Ollama via httpx

    def chat(
        self,
        messages: List[Dict[str, str]],
        tools: Optional[List[Dict]] = None,
        temperature: float = 0.7,
    ) -> Dict[str, Any]:
        if self.provider in ("openai", "groq"):
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"

            response = self.client.chat.completions.create(**kwargs)
            msg = response.choices[0].message
            return {
                "content": msg.content or "",
                "tool_calls": getattr(msg, "tool_calls", None),
            }

        # Ollama
        return self._ollama_chat(messages)

    def _ollama_chat(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        url = f"{settings.ollama_base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        with httpx.Client(timeout=120.0) as client:
            r = client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
            return {
                "content": data.get("message", {}).get("content", ""),
                "tool_calls": None,
            }
