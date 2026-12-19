""" "continue" / "try again" picks up the last unfinished task with what
happened so far, instead of starting over or being read as a new request."""

import asyncio
from types import SimpleNamespace

import pytest

from freefall.audio.utterance import is_continue
from freefall.config import Config
from freefall.server.session import Session


@pytest.mark.parametrize("said", ["continue", "Keep going.", "try again", "okay, continue please", "كمل"])
def test_continue_words(said):
    assert is_continue(said)


@pytest.mark.parametrize("said", ["continue the email to Anna", "open Safari", "go"])
def test_other_requests_are_not_continue(said):
    assert not is_continue(said)


def _session_with_stub_brain(monkeypatch):
    s = Session(Config(provider="fake", decider="fake"))
    s.mode = "dry-run"
    made = []

    def brain(*a, **k):
        b = SimpleNamespace(
            cfg=SimpleNamespace(dry_run=True, guide=False, plan_preview_words=8), hints=[], recording=None
        )
        made.append(b)
        return b

    async def plan(b, t, routine=None):
        return None

    monkeypatch.setattr(s, "brain", brain)
    monkeypatch.setattr(s, "plan", plan)
    return s, made


def test_continue_resumes_with_the_reason_and_finished_lines(monkeypatch):
    async def go():
        s, made = _session_with_stub_brain(monkeypatch)
        try:
            s.resumable = {
                "title": "make the pitch deck",
                "why": "stopped at type: not confirmed",
                "done": ['open "Keynote"'],
            }
            task = await s.start("continue", user=True)
            await s.job
            assert task["title"] == "make the pitch deck"
            hint = made[-1].hints[-1]
            assert "not confirmed" in hint and 'open "Keynote"' in hint and "do not redo" in hint
            assert s.resumable is None  # used once
        finally:
            s.tasks.close()

    asyncio.run(go())


def test_continue_with_nothing_to_resume_is_an_ordinary_request(monkeypatch):
    async def go():
        s, made = _session_with_stub_brain(monkeypatch)
        try:
            task = await s.start("continue", user=True)
            await s.job
            assert task["title"] == "continue" and made[-1].hints == []
        finally:
            s.tasks.close()

    asyncio.run(go())
