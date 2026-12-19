"""Runs due schedules (see freefall.schedules) in the app's session."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime

from .session import log
from ..schedules import Due, ScheduleError, ScheduleStore, due, screen_locked

INTERVAL_S = 20.0


def _app_session(hub):
    """The session of the app that started this brain (connected, owner), or
    None. Schedules never run in an MCP client's or a stranger's session."""
    for s in hub.sessions:
        if getattr(s, "owner", False) and getattr(s, "ws", None) is not None:
            return s
    return None


async def notify(message: str) -> None:
    """A macOS notification; elsewhere, only the log."""
    log(f"schedule: {message}")
    if sys.platform != "darwin":
        return
    script = f"display notification {json.dumps(message)} with title \"Freefall schedule\""
    try:
        proc = await asyncio.create_subprocess_exec(
            "/usr/bin/osascript", "-e", script, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        await asyncio.wait_for(proc.wait(), 5)
    except Exception:
        pass


async def _restore_mode(session, previous: str) -> None:
    """A Dry-run first run must not leave the app in Dry-run."""
    job = session.job
    if job is not None:
        try:
            await asyncio.shield(job)
        except BaseException:
            pass
    if session.mode == "dry-run" and previous != "dry-run":
        session.mode = previous


async def run_one(hub, d: Due, locked=screen_locked) -> str:
    """Start one due schedule; returns what happened, in plain words."""
    s = d.schedule
    when = d.slot.strftime("%a %H:%M")
    if d.missed:
        return f"missed {when} (the Mac was asleep or Freefall was closed); not run late"
    if locked():
        return f"skipped {when}: the screen was locked"
    session = _app_session(hub)
    if session is None:
        return f"skipped {when}: the Freefall app was not connected"
    if session.turn_busy():
        return f"skipped {when}: another task was running"
    mode = None if s.approved else "dry-run"
    previous = session.mode
    try:
        task = await session.start(s.text, mode=mode, user=False)
    except Exception as exc:
        return f"refused {when}: {exc}"
    tid = task.get("task_id") if isinstance(task, dict) else None
    if mode == "dry-run":
        asyncio.get_running_loop().create_task(_restore_mode(session, previous))
        return f"ran {when} as a dry run (task {tid}); to let it act: freefall schedule approve {s.id}"
    return f"started {when} (task {tid})"


async def tick(hub, store: ScheduleStore, since: datetime, now: datetime, locked=screen_locked, say=notify) -> None:
    try:
        schedules = store.all()
    except ScheduleError as exc:
        log(f"schedule: {exc}")
        return
    for d in due(schedules, since, now):
        result = await run_one(hub, d, locked=locked)
        try:
            store.change(
                d.schedule.id, last_slot=d.slot.isoformat(timespec="seconds"), last_result=result
            )
        except ScheduleError:
            pass  # removed meanwhile
        await say(f"{d.schedule.text!r}: {result}")


async def run_scheduler(hub, clock=datetime.now, interval=INTERVAL_S) -> None:
    store = ScheduleStore.in_data_dir(hub.cfg.data_dir)
    since = clock()
    while True:
        await asyncio.sleep(interval)
        now = clock()
        try:
            await tick(hub, store, since, now)
        except Exception as exc:  # never take the brain down
            log(f"schedule: tick failed: {exc}")
        since = now
