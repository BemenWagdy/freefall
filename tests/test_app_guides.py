"""Built-in app guides reach the prompt for their app only."""

import asyncio

from freefall import app_guides
from freefall.brain.prompt import build_context
from freefall.types import Frame

from test_brain import make


def test_zoho_guide_matches_the_app_or_a_task_naming_it():
    assert app_guides.for_context("Zoho Mail - Desktop")[0] == "Zoho Mail"
    assert app_guides.for_context(None, "open zoho and reply to Mike")[0] == "Zoho Mail"
    assert app_guides.for_context("Mail", "reply to Mike") is None
    app, lines = app_guides.for_context("Zoho Mail - Desktop")
    assert sum(map(len, lines)) <= app_guides.MAX_GUIDE_CHARS and any("New Mail" in x for x in lines)


def test_the_guide_is_in_the_context():
    frame = Frame(b"\xff\xd8jpeg", 1280, 800, 0.0)
    ctx = build_context(
        task="reply",
        frame=frame,
        turn=1,
        max_turns=3,
        held="none",
        confirmed=[],
        feedback=[],
        app_guide=app_guides.for_context("Zoho Mail - Desktop"),
    )
    assert "How Zoho Mail works" in ctx and "Send" in ctx


def test_the_brain_sends_it_when_the_task_names_zoho():
    brain, provider, *_ = make(['done "ok"\n'], dry_run=True)
    asyncio.run(brain.run("check my zoho inbox for invoices"))
    assert "How Zoho Mail works" in str(provider.calls[0]["messages"])
