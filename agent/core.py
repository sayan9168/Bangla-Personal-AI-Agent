from typing import List, Dict, Any, Optional
import json
from agent.llm import LLMClient
from agent.memory import Memory
from agent.tools import TOOL_DEFINITIONS, run_tool
from prompts.system import get_system_prompt
from config import settings


class Agent:
    def __init__(self, user_id: str, language: Optional[str] = None):
        self.user_id = str(user_id)
        self.language = language or settings.default_language
        self.memory = Memory(self.user_id)
        self.llm = LLMClient()

    def _build_messages(self, user_message: str) -> List[Dict[str, str]]:
        system = get_system_prompt(self.language, settings.agent_name)
        messages = [{"role": "system", "content": system}]
        messages.extend(self.memory.get_history())
        messages.append({"role": "user", "content": user_message})
        return messages

    def chat(self, user_message: str) -> str:
        messages = self._build_messages(user_message)

        # First LLM call (may request tools)
        response = self.llm.chat(messages, tools=TOOL_DEFINITIONS)

        # Handle tool calls (simple one-round for MVP)
        if response.get("tool_calls"):
            tool_results = []
            for tc in response["tool_calls"]:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    args = {}
                result = run_tool(name, args)
                tool_results.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": name,
                        "content": result,
                    }
                )

            # Append assistant tool call + tool results and ask again
            messages.append(
                {
                    "role": "assistant",
                    "content": response.get("content") or None,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in response["tool_calls"]
                    ],
                }
            )
            messages.extend(tool_results)
            response = self.llm.chat(messages)

        reply = response.get("content") or "(no response)"

        # Save to memory
        self.memory.add("user", user_message)
        self.memory.add("assistant", reply)

        return reply
