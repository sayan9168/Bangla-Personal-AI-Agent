"""Runs due reminders and tasks. Jobs live in SQLite, so restarts lose nothing."""
import asyncio
import logging
from typing import Any, Dict, Set

from agent import briefing, planner, users
from agent.gateway import Gateway
from agent.memory import deliver_to_history

logger = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, gateway: Gateway, interval: float = 5.0):
        self.gateway = gateway
        self.interval = interval
        self._running: Dict[int, asyncio.Task] = {}
        self._unsent: Dict[int, str] = {}  # task results waiting for a delivery retry

    async def run(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:
                logger.exception("Scheduler tick failed")
            await asyncio.sleep(self.interval)

    def tick(self) -> Set[asyncio.Task]:
        """Start every due job that is not already running."""
        for job in planner.due_jobs():
            if job["id"] not in self._running:
                task = asyncio.create_task(self._run_job(job))
                self._running[job["id"]] = task
                task.add_done_callback(lambda _, id=job["id"]: self._running.pop(id, None))
        return set(self._running.values())

    async def _run_job(self, job: Dict[str, Any]) -> None:
        user_id = job["user_id"]
        try:
            if not users.is_allowed(user_id):
                planner.cancel_job(user_id, job["id"])
                logger.info("Cancelled job %s: %s is no longer allowed", job["id"], user_id)
                return
            if job["kind"] == "reminder":
                label = "রিমাইন্ডার" if users.ui_language(user_id) == "bn" else "Reminder"
                text = f"⏰ {label}: {job['text']}"
            elif job["kind"] == "briefing":
                text = await asyncio.to_thread(briefing.compose, user_id, job["text"])
            else:
                text = self._unsent.pop(job["id"], None)
                if text is None:
                    text = await self.gateway.run_task(user_id, job["text"])
            if text:
                try:
                    await self.gateway.send(user_id, text)
                except Exception:
                    if job["kind"] == "task":
                        self._unsent[job["id"]] = text
                    raise
        except Exception as exc:
            logger.warning("Job %s failed: %s", job["id"], exc)
            if not planner.fail_job(job, f"{type(exc).__name__}: {exc}"):
                self._unsent.pop(job["id"], None)
            return
        # Delivered: close the job before anything else so it is not sent twice.
        planner.finish_job(job, sent=bool(text))
        if text:
            deliver_to_history(user_id, text)
