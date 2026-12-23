import datetime
import json
import logging
from typing import Any, Dict, List, Optional

from agent import users, vector_store
from agent.language import detect_language
from agent.llm import LLMClient
from agent.memory import Memory
from agent.tools import ToolContext, run_tool, tool_definitions
from config import settings
from prompts.system import SUMMARY_PROMPT, TASK_PROMPT, get_system_prompt

logger = logging.getLogger(__name__)

NO_UPDATE = "NO_UPDATE"


class Agent:
    """Conversation logic for one user. Channels reach it through agent.gateway."""

    def __init__(self, user_id: str, language: Optional[str] = None):
        self.user_id = str(user_id)
        self.memory = Memory(self.user_id)
        self.language = language or users.get(self.user_id)["language"]
        self.llm = LLMClient()

    def chat(self, user_message: str) -> str:
        messages = [
            {"role": "system", "content": self._system_prompt(user_message)},
            *self.memory.get_history(),
            {"role": "user", "content": user_message},
        ]
        ctx = ToolContext(self.user_id)
        ctx.allow_urls(m["content"] for m in messages if m["role"] == "user")
        reply = self._run(messages, ctx) or (
            "উত্তরটা ফাঁকা এল। আবার বলো।" if ctx.bn else "The answer came back empty. Please ask again."
        )
        self.memory.add("user", user_message)
        self.memory.add("assistant", reply)
        return reply

    def run_task(self, instruction: str) -> str:
        """Run a scheduled task. Returns '' when there is nothing to report."""
        messages = [
            {"role": "system", "content": self._system_prompt(instruction)},
            {"role": "user", "content": TASK_PROMPT + instruction},
        ]
        ctx = ToolContext(self.user_id, unattended=True)
        ctx.allow_urls([instruction])
        reply = self._run(messages, ctx).strip()
        return "" if reply.strip("`*. ") == NO_UPDATE else reply

    def compact_memory(self) -> bool:
        return self.memory.compact(self._summarize)

    def _run(self, messages: List[Dict[str, Any]], ctx: ToolContext) -> str:
        """Let the model call tools until it answers."""
        tools = tool_definitions(ctx)
        for _ in range(settings.max_tool_rounds):
            response = self.llm.chat(messages, tools=tools)
            calls = response["tool_calls"]
            if not calls:
                return response["content"]
            messages.append(
                {
                    "role": "assistant",
                    "content": response["content"] or None,
                    "tool_calls": [
                        {
                            "id": call["id"],
                            "type": "function",
                            "function": {
                                "name": call["name"],
                                "arguments": json.dumps(call["arguments"], ensure_ascii=False),
                            },
                        }
                        for call in calls
                    ],
                }
            )
            for call in calls:
                logger.info("Tool call by %s: %s", self.user_id, call["name"])
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "name": call["name"],
                        "content": run_tool(call["name"], call["arguments"], ctx),
                    }
                )
        messages.append(
            {"role": "system", "content": "Tool limit reached. Answer now with what you have."}
        )
        return self.llm.chat(messages)["content"]

    def _system_prompt(self, user_message: str) -> str:
        language = self.language or detect_language(user_message, settings.default_language)
        tz = users.timezone_of(self.user_id)
        now = datetime.datetime.now(tz)
        parts = [
            get_system_prompt(language, settings.agent_name),
            f"Current time: {now:%Y-%m-%d %H:%M %A} ({tz.key})",
        ]
        if self.memory.summary:
            parts.append(f"Summary of the earlier conversation:\n{self.memory.summary}")
        try:
            memories = vector_store.search(self.user_id, user_message)
        except Exception:  # an embedding outage must not stop the chat
            logger.exception("Memory search failed")
            memories = []
        if memories:
            lines = "\n".join(f"- {m['content']}" for m in memories)
            parts.append(f"Possibly relevant memories about this user:\n{lines}")
        return "\n\n".join(parts)

    def _summarize(self, previous: str, conversation: str) -> str:
        summary = self.llm.chat(
            [
                {"role": "system", "content": SUMMARY_PROMPT},
                {
                    "role": "user",
                    "content": f"Current summary:\n{previous or '(none)'}\n\n"
                    f"New messages:\n{conversation}",
                },
            ]
        )["content"].strip()
        if not summary:
            raise RuntimeError("the model returned an empty summary")
        return summary
