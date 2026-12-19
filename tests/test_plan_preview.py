"""Plan preview: a longer task the user typed or said shows a short outline
first; declined means nothing runs, approved means the outline guides every
turn. Short tasks, dry runs and tasks without a preview run as before."""

import asyncio

from freefall.brain.prompt import build_context
from freefall.types import Frame

from test_brain import make

OUTLINE = "1. Open PowerPoint\n2. Make a new blank deck\n3. Add the title slide\n"
LONG = "make a three slide pitch deck about our coffee shop"


def test_a_declined_plan_runs_nothing():
    brain, provider, backend, _ = make([OUTLINE, 'click 10 10\ndone "ok"\n'], dry_run=False)
    shown = []

    async def decline(steps):
        shown.append(steps)
        return False

    brain.approve_plan = decline
    result = asyncio.run(brain.run(LONG))
    assert shown == [["Open PowerPoint", "Make a new blank deck", "Add the title slide"]]
    assert result.status == "stopped" and result.summary == "plan not approved"
    assert backend.posted == []


def test_an_approved_plan_runs_and_guides_each_turn():
    brain, provider, backend, _ = make([OUTLINE, 'done "ok"\n'], dry_run=False)

    async def approve(steps):
        return True

    brain.approve_plan = approve
    result = asyncio.run(brain.run(LONG))
    assert result.status == "done"
    assert brain.plan_outline[0] == "Open PowerPoint"


def test_short_tasks_skip_the_preview():
    brain, provider, backend, _ = make(['done "ok"\n'], dry_run=False)
    asked = []

    async def approve(steps):
        asked.append(steps)
        return True

    brain.approve_plan = approve
    assert asyncio.run(brain.run("scroll down")).status == "done"
    assert asked == []


def test_dry_run_never_previews():
    brain, *_ = make(['done "ok"\n'], dry_run=True)
    asked = []

    async def approve(steps):
        asked.append(steps)
        return True

    brain.approve_plan = approve
    asyncio.run(brain.run(LONG))
    assert asked == []


def test_no_outline_from_the_model_means_the_task_runs_as_before():
    brain, provider, backend, _ = make(["I will just do it.\n", 'done "ok"\n'], dry_run=False)
    asked = []

    async def approve(steps):
        asked.append(steps)
        return True

    brain.approve_plan = approve
    assert asyncio.run(brain.run(LONG)).status == "done"
    assert asked == []


def test_the_outline_reaches_the_prompt():
    frame = Frame(b"\xff\xd8jpeg", 1280, 800, 0.0)
    ctx = build_context(
        task="x",
        frame=frame,
        turn=1,
        max_turns=3,
        held="none",
        confirmed=[],
        feedback=[],
        plan_outline=["Open PowerPoint", "Add the title slide"],
    )
    assert "Plan the user approved" in ctx and "2. Add the title slide" in ctx


def test_a_plan_not_approved_in_time_says_how_to_run_it():
    from types import SimpleNamespace

    from freefall.server.session import PLAN_NOT_APPROVED, failure_message

    msg = failure_message(SimpleNamespace(status="stopped", summary=PLAN_NOT_APPROVED, error=None))
    assert "not approved in time" in msg and "continue" in msg
