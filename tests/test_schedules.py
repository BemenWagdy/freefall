"""Scheduled tasks (#140), with a fake clock and a fake app session: due,
missed, paused, locked and busy cases, the Dry-run first run, and the app's
mode restored after it. No real input, model or timer."""

import asyncio
from datetime import datetime, timedelta

import pytest

from freefall.schedules import GRACE, ScheduleError, ScheduleStore, due, parse_days, parse_time
from freefall.server.scheduler import run_one, tick

MON_0900 = datetime(2026, 12, 21, 9, 0)  # a Monday


@pytest.fixture
def store(tmp_path):
    return ScheduleStore.in_data_dir(tmp_path)


def test_parsing():
    assert parse_time("9:05") == "09:05"
    assert parse_days("weekdays") == [0, 1, 2, 3, 4]
    assert parse_days("Mon, friday") == [0, 4]
    for bad in ("24:00", "9", "9:5"):
        with pytest.raises(ScheduleError):
            parse_time(bad)
    with pytest.raises(ScheduleError):
        parse_days("someday")


def test_a_slot_is_due_on_time_and_only_on_its_days(store):
    s = store.add("export numbers", "09:00", "mon", MON_0900 - timedelta(days=3))
    got = due(store.all(), MON_0900 - timedelta(seconds=20), MON_0900 + timedelta(seconds=5))
    assert [(d.schedule.id, d.slot, d.missed) for d in got] == [(s.id, MON_0900, False)]
    tue = MON_0900 + timedelta(days=1)
    assert due(store.all(), tue - timedelta(seconds=20), tue + timedelta(seconds=5)) == []


def test_a_late_slot_is_missed_and_older_slots_too(store):
    store.add("daily thing", "09:00", "daily", MON_0900 - timedelta(days=3))
    # The brain was not running for two days (the Mac slept).
    since = MON_0900 - timedelta(days=2, hours=1)
    got = due(store.all(), since, MON_0900 + GRACE + timedelta(minutes=1))
    assert len(got) == 3 and all(d.missed for d in got)


def test_nothing_before_the_schedule_was_added_counts_as_missed(store):
    store.add("x", "09:00", "daily", MON_0900 + timedelta(hours=1))
    assert due(store.all(), MON_0900 - timedelta(days=5), MON_0900 + timedelta(hours=2)) == []


def test_paused_schedules_never_come_due(store):
    s = store.add("x", "09:00", "daily", MON_0900 - timedelta(days=1))
    store.change(s.id, paused=True)
    assert due(store.all(), MON_0900 - timedelta(minutes=1), MON_0900) == []


class FakeSession:
    def __init__(self, busy=False, mode="drive"):
        self.owner, self.ws, self.mode, self.busy, self.started, self.job = True, object(), mode, busy, [], None

    def turn_busy(self):
        return self.busy

    async def start(self, text, mode=None, user=False):
        assert user is False  # a schedule is not the user typing
        self.started.append((text, mode))
        self.mode = mode or self.mode

        async def job():
            await asyncio.sleep(0)

        self.job = asyncio.get_running_loop().create_task(job())
        return {"task_id": 7}


class FakeHub:
    def __init__(self, *sessions):
        self.sessions = set(sessions)


def one_due(store, approved=False):
    s = store.add("export numbers", "09:00", "mon", MON_0900 - timedelta(days=1))
    if approved:
        store.change(s.id, approved=True)
    return due(store.all(), MON_0900 - timedelta(seconds=20), MON_0900)[0]


def test_first_runs_are_dry_run_and_the_apps_mode_comes_back(store):
    async def go():
        session = FakeSession(mode="drive")
        result = await run_one(FakeHub(session), one_due(store), locked=lambda: False)
        assert session.started == [("export numbers", "dry-run")]
        assert "dry run" in result and "freefall schedule approve 1" in result
        await asyncio.sleep(0.01)
        assert session.mode == "drive"

    asyncio.run(go())


def test_an_approved_schedule_runs_in_the_apps_mode(store):
    async def go():
        session = FakeSession(mode="background")
        result = await run_one(FakeHub(session), one_due(store, approved=True), locked=lambda: False)
        assert session.started == [("export numbers", None)] and result.startswith("started")

    asyncio.run(go())


@pytest.mark.parametrize(
    "hub, locked, word",
    [
        (lambda: FakeHub(FakeSession()), True, "screen was locked"),
        (lambda: FakeHub(FakeSession(busy=True)), False, "another task"),
        (lambda: FakeHub(), False, "not connected"),
    ],
)
def test_skipped_when_locked_busy_or_no_app(store, hub, locked, word):
    h = hub()
    result = asyncio.run(run_one(h, one_due(store), locked=lambda: locked))
    assert word in result
    assert all(not s.started for s in h.sessions)


def test_a_session_that_is_not_the_apps_never_runs_schedules(store):
    stranger = FakeSession()
    stranger.owner = False
    assert "not connected" in asyncio.run(run_one(FakeHub(stranger), one_due(store), locked=lambda: False))


def test_tick_records_the_result_and_never_runs_a_slot_twice(store):
    async def go():
        session, said = FakeSession(), []

        async def say(msg):
            said.append(msg)

        store.add("export numbers", "09:00", "mon", MON_0900 - timedelta(days=1))
        await tick(FakeHub(session), store, MON_0900 - timedelta(seconds=20), MON_0900, lambda: False, say)
        await tick(
            FakeHub(session),
            store,
            MON_0900 - timedelta(seconds=20),
            MON_0900 + timedelta(seconds=20),
            lambda: False,
            say,
        )
        assert len(session.started) == 1 and len(said) == 1
        assert "dry run" in store.all()[0].last_result

    asyncio.run(go())


def test_missed_slots_are_reported_not_run(store):
    async def go():
        session, said = FakeSession(), []

        async def say(msg):
            said.append(msg)

        store.add("export numbers", "09:00", "mon", MON_0900 - timedelta(days=1))
        await tick(
            FakeHub(session), store, MON_0900 - timedelta(hours=1), MON_0900 + timedelta(hours=3), lambda: False, say
        )
        assert session.started == [] and "missed" in said[0]

    asyncio.run(go())


def test_the_json_command_the_app_reads(tmp_path, capsys):
    import json

    from freefall.cli import main

    cfg = tmp_path / "c.toml"
    cfg.write_text(f'data_dir = "{tmp_path}"\n')
    assert (
        main(["schedule", "--config", str(cfg), "--json", "add", "--at", "08:30", "--days", "mon", "check sales"]) == 0
    )
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["ok"] and out["schedules"][0]["text"] == "check sales" and out["schedules"][0]["approved"] is False
    assert main(["schedule", "--config", str(cfg), "--json", "approve", "9"]) == 1
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["error"] == "no schedule 9" and len(out["schedules"]) == 1
