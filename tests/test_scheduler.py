import asyncio
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from agent import db, planner, users
from agent.gateway import Gateway
from agent.memory import Memory
from agent.scheduler import Scheduler

IST = ZoneInfo("Asia/Kolkata")


def make_due(job):
    db.execute("UPDATE jobs SET next_run = ? WHERE id = ?", db.now() - 1, job["id"])


def get(job):
    return dict(db.query_one("SELECT * FROM jobs WHERE id = ?", job["id"]))


class Outbox:
    def __init__(self, scheduler_gateway):
        self.sent, self.broken = [], False
        scheduler_gateway.register_sender("tg", self)

    async def __call__(self, user_id, text):
        if self.broken:
            raise ConnectionError("offline")
        self.sent.append((user_id, text))


def run(scheduler):
    async def once():
        await asyncio.gather(*scheduler.tick())

    asyncio.run(once())


def test_times_use_the_user_timezone():
    expected = int(dt.datetime(2099, 1, 2, 3, 30, tzinfo=dt.timezone.utc).timestamp())
    assert planner.create_job("tg:1", "reminder", "x", at="2099-01-02 09:00")["next_run"] == expected
    assert planner.create_job("tg:1", "reminder", "x", at="২০৯৯-০১-০২ ০৯:০০")["next_run"] == expected
    users.set_timezone("tg:2", "Asia/Dhaka")
    assert planner.create_job("tg:2", "reminder", "x", at="2099-01-02 09:30")["next_run"] == expected

    after = int(dt.datetime(2030, 1, 1, 7, 0, tzinfo=IST).timestamp())
    assert planner.next_cron("0 8 * * *", IST, after) == after + 3600


@pytest.mark.parametrize(
    "kind, when",
    [
        ("reminder", {}),
        ("reminder", {"at": "2020-01-01 10:00"}),
        ("reminder", {"at": "tomorrow"}),
        ("reminder", {"at": "2099-01-01 10:00", "in_minutes": 5}),
        ("reminder", {"cron": "61 * * * *"}),
        ("reminder", {"cron": "* * * * * *"}),
        ("task", {"cron": "* * * * *"}),
        ("task", {"cron": "0,1 9 * * *"}),
    ],
)
def test_bad_schedules_are_refused(kind, when):
    with pytest.raises(ValueError):
        planner.create_job("tg:1", kind, "x", **when)


def test_reminder_is_sent_once():
    gateway = Gateway()
    outbox = Outbox(gateway)
    job = planner.create_job("tg:1", "reminder", "ওষুধ খাও", in_minutes=5)
    scheduler = Scheduler(gateway)
    run(scheduler)
    assert outbox.sent == []
    make_due(job)
    run(scheduler)
    run(scheduler)
    assert outbox.sent == [("tg:1", "⏰ রিমাইন্ডার: ওষুধ খাও")]
    assert get(job)["status"] == "done"
    assert Memory("tg:1").get_history()[-1]["content"].endswith("ওষুধ খাও")


def test_failed_delivery_is_retried_without_running_the_task_again(llm):
    gateway = Gateway()
    outbox = Outbox(gateway)
    outbox.broken = True
    llm.replies = ["news summary"]
    job = planner.create_job("tg:1", "task", "news", cron="0 8 * * *")
    scheduler = Scheduler(gateway)
    make_due(job)
    run(scheduler)
    assert get(job)["attempts"] == 1 and "offline" in get(job)["last_error"]

    outbox.broken = False
    make_due(job)
    run(scheduler)
    assert outbox.sent == [("tg:1", "news summary")]
    assert len(llm.requests) == 1
    after = get(job)
    assert after["status"] == "active" and after["next_run"] > db.now() and after["attempts"] == 0


def test_one_off_gives_up_after_the_last_attempt():
    job = planner.create_job("tg:1", "reminder", "x", in_minutes=1)
    for _ in range(planner.MAX_ATTEMPTS):
        make_due(job)
        run(Scheduler(Gateway()))  # no channel registered
    assert get(job)["status"] == "failed"


def test_task_with_nothing_to_report_is_silent(llm):
    gateway = Gateway()
    outbox = Outbox(gateway)
    llm.replies = ["NO_UPDATE"]
    make_due(planner.create_job("tg:1", "task", "tell me if there is new mail", in_minutes=5))
    run(Scheduler(gateway))
    assert outbox.sent == [] and planner.list_jobs("tg:1") == []


def test_jobs_of_removed_users_stop(monkeypatch):
    from config import settings

    gateway = Gateway()
    outbox = Outbox(gateway)
    job = planner.create_job("tg:1", "reminder", "x", in_minutes=1)
    make_due(job)
    monkeypatch.setattr(settings, "allowed_users", "tg:2")
    run(Scheduler(gateway))
    assert outbox.sent == [] and get(job)["status"] == "cancelled"
