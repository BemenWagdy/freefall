"""Scheduled tasks (#140): "every Monday at 9:00, export last week's numbers".

Schedules live in data_dir/schedules.json. The brain checks them while it
runs (so only while the app runs and the Mac is awake) and starts a due one
in the app's session like any other task, through the same safety gate.

Safety, as the issue asks:
- A new schedule's runs are Dry-run until the user approves it
  (`freefall schedule approve <id>`), so its first run only shows the plan.
- A run is skipped while the screen is locked or another task is busy.
- A slot missed while the Mac slept or the app was closed is reported, never
  run late without asking.
- Confirmations in a scheduled run time out to "no" like any other.
- Esc twice or taking over the mouse stops it like any other task.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

FILE_NAME = "schedules.json"
MAX_SCHEDULES = 20
MAX_TEXT = 500
# A slot counts as on time when the brain sees it within this long; later
# (the Mac slept, the app was closed) it is a missed slot and is not run.
GRACE = timedelta(minutes=2)

DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_ALIASES = {
    "daily": tuple(range(7)),
    "everyday": tuple(range(7)),
    "weekdays": (0, 1, 2, 3, 4),
    "weekends": (5, 6),
}
_TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


class ScheduleError(ValueError):
    pass


def parse_time(value: str) -> str:
    m = _TIME.match(value.strip())
    if not m:
        raise ScheduleError("time is HH:MM on a 24-hour clock, such as 09:00 or 17:30")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def parse_days(value: str) -> list[int]:
    """'mon,wed', 'weekdays', 'daily' -> sorted weekday numbers (Monday 0)."""
    days: set[int] = set()
    for part in re.split(r"[,\s]+", value.strip().lower()):
        if not part:
            continue
        if part in _ALIASES:
            days.update(_ALIASES[part])
        elif part[:3] in DAY_NAMES:
            days.add(DAY_NAMES.index(part[:3]))
        else:
            raise ScheduleError(f"unknown day {part!r}: use mon..sun, weekdays, weekends or daily")
    if not days:
        raise ScheduleError("no days given")
    return sorted(days)


def describe_days(days: list[int]) -> str:
    for name, group in _ALIASES.items():
        if name != "everyday" and tuple(days) == group:
            return name
    return ",".join(DAY_NAMES[d] for d in days)


@dataclass
class Schedule:
    id: int
    text: str
    at: str  # HH:MM local time
    days: list[int]
    paused: bool = False
    approved: bool = False  # until approved, runs are Dry-run
    last_slot: str | None = None  # ISO local time of the last slot handled
    last_result: str | None = None  # what happened then, in plain words

    def slots_between(self, start: datetime, end: datetime) -> list[datetime]:
        """Slots in (start, end], oldest first."""
        hour, minute = map(int, self.at.split(":"))
        out = []
        day = start.replace(hour=0, minute=0, second=0, microsecond=0)
        while day <= end:
            slot = day.replace(hour=hour, minute=minute)
            if start < slot <= end and slot.weekday() in self.days:
                out.append(slot)
            day += timedelta(days=1)
        return out

    def next_slot(self, now: datetime) -> datetime | None:
        slots = self.slots_between(now, now + timedelta(days=8))
        return slots[0] if slots else None


@dataclass
class Due:
    schedule: Schedule
    slot: datetime
    missed: bool  # True: report it, do not run it


def due(schedules: list[Schedule], since: datetime, now: datetime) -> list[Due]:
    """What to do for slots in (since, now]. A schedule with several slots in
    the window (a long sleep) gets its older ones reported as missed, and its
    newest run only when it is within GRACE of now."""
    out = []
    for s in schedules:
        if s.paused:
            continue
        handled = datetime.fromisoformat(s.last_slot) if s.last_slot else None
        start = max(since, handled) if handled else since
        for slot in s.slots_between(start, now):
            out.append(Due(s, slot, missed=now - slot > GRACE))
    return out


@dataclass
class ScheduleStore:
    path: Path
    _cache: list[Schedule] = field(default_factory=list, repr=False)

    @classmethod
    def in_data_dir(cls, data_dir: str | Path) -> ScheduleStore:
        return cls(Path(data_dir).expanduser() / FILE_NAME)

    def all(self) -> list[Schedule]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as exc:
            raise ScheduleError(f"cannot read {self.path}: {exc}") from exc
        out = []
        for item in raw.get("schedules", []) if isinstance(raw, dict) else []:
            try:
                s = Schedule(**item)
                parse_time(s.at)
                if not s.days or any(type(d) is not int or not 0 <= d <= 6 for d in s.days):
                    continue
                out.append(s)
            except (TypeError, ScheduleError):
                continue  # a hand-edited entry this build cannot read
        return out[:MAX_SCHEDULES]

    def save(self, schedules: list[Schedule]) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=self.path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "schedules": [asdict(s) for s in schedules]}, fh, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def add(self, text: str, at: str, days: str, now: datetime) -> Schedule:
        text = " ".join(text.split())
        if not text or len(text) > MAX_TEXT or not text.isprintable():
            raise ScheduleError(f"the task is one line of at most {MAX_TEXT} characters")
        schedules = self.all()
        if len(schedules) >= MAX_SCHEDULES:
            raise ScheduleError(f"at most {MAX_SCHEDULES} schedules; remove one first")
        s = Schedule(
            id=max((x.id for x in schedules), default=0) + 1,
            text=text,
            at=parse_time(at),
            days=parse_days(days),
            last_slot=now.isoformat(timespec="seconds"),  # nothing before now is "missed"
        )
        self.save([*schedules, s])
        return s

    def change(self, sid: int, **fields) -> Schedule:
        schedules = self.all()
        for s in schedules:
            if s.id == sid:
                for k, v in fields.items():
                    setattr(s, k, v)
                self.save(schedules)
                return s
        raise ScheduleError(f"no schedule {sid}")

    def remove(self, sid: int) -> None:
        schedules = self.all()
        kept = [s for s in schedules if s.id != sid]
        if len(kept) == len(schedules):
            raise ScheduleError(f"no schedule {sid}")
        self.save(kept)


def screen_locked() -> bool:
    """True while the Mac's screen is locked (never run then). Off macOS, or
    when it cannot tell, False: the session's own checks still apply."""
    try:
        import Quartz  # type: ignore[import-not-found]

        info = Quartz.CGSessionCopyCurrentDictionary() or {}
        return bool(info.get("CGSSessionScreenIsLocked", False))
    except Exception:
        return False
