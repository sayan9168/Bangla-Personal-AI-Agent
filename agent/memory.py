import json
from pathlib import Path
from typing import List, Dict
from config import settings

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)


class Memory:
    """Simple file-based conversation memory per user."""

    def __init__(self, user_id: str):
        self.user_id = str(user_id)
        self.path = DATA_DIR / f"memory_{self.user_id}.json"
        self.messages: List[Dict[str, str]] = []
        self._load()

    def _load(self):
        if self.path.exists():
            try:
                self.messages = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                self.messages = []

    def _save(self):
        self.path.write_text(
            json.dumps(self.messages, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add(self, role: str, content: str):
        self.messages.append({"role": role, "content": content})
        # Keep only last N messages
        max_n = settings.max_memory_messages
        if len(self.messages) > max_n:
            self.messages = self.messages[-max_n:]
        self._save()

    def get_history(self) -> List[Dict[str, str]]:
        return list(self.messages)

    def clear(self):
        self.messages = []
        self._save()
