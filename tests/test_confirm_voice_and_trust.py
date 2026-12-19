"""Smarter confirmations: a spoken yes or no answers a pending confirmation,
and typing approved once in an app is not asked again in the same task,
while sends, deletes, payments and passwords always ask."""

import asyncio

import pytest

from freefall.audio.utterance import confirm_answer
from freefall.commands import parse_line
from freefall.config import Config
from freefall.safety.gate import Verdict
from freefall.server.dispatch import WireGate
from freefall.server.session import Session


@pytest.mark.parametrize("said", ["Yes.", "yes do it", "Go ahead!", "okay, do it please", "confirm", "نعم", "oui"])
def test_spoken_yes(said):
    assert confirm_answer(said) is True


@pytest.mark.parametrize("said", ["No.", "cancel", "don't", "stop", "لا", "non"])
def test_spoken_no(said):
    assert confirm_answer(said) is False


@pytest.mark.parametrize("said", ["yes send it to Anna", "open Safari", "maybe", ""])
def test_anything_else_is_not_an_answer(said):
    assert confirm_answer(said) is None


def test_a_spoken_yes_resolves_the_pending_confirmation_and_closes_the_pill():
    async def go():
        s = Session(Config(decider="fake"))
        sent = []

        async def emit(kind, **data):
            sent.append((kind, data))

        s.emit = emit
        try:
            s.cmd_id, s.confirm_key = "c1", "k1"
            fut = s.pending["k1"] = asyncio.get_running_loop().create_future()
            assert await s.answer_by_voice("open Safari") is False and not fut.done()
            assert await s.answer_by_voice("yes") is True
            assert fut.result() is True
            assert sent[-1][0] == "computer.safety.finished" and sent[-1][1]["reason"] == "approved by voice"
        finally:
            s.tasks.close()

    asyncio.run(go())


def test_no_answer_without_a_pending_confirmation():
    async def go():
        s = Session(Config(decider="fake"))
        try:
            assert await s.answer_by_voice("yes") is False  # then it is an ordinary request
        finally:
            s.tasks.close()

    asyncio.run(go())


def _gate_with_front(app):
    s = Session(Config(decider="fake"))
    s.state["frontmost_app"] = app
    return s, WireGate(s, None)


def test_typing_approved_once_is_not_asked_again_in_that_app():
    async def go():
        s, g = _gate_with_front("Microsoft PowerPoint")
        asked = []

        async def ask(cmd, verdict):
            asked.append(cmd.raw)
            return True

        g._ask = ask
        try:
            v = Verdict("confirm", "typing into the document")
            assert await g.ask(parse_line('type "Market size"'), v)
            assert await g.ask(parse_line('type "Our team"'), v)
            assert asked == ['type "Market size"']
            s.state["frontmost_app"] = "Mail"  # another app asks again
            assert await g.ask(parse_line('type "hello"'), v)
            assert len(asked) == 2
        finally:
            s.tasks.close()

    asyncio.run(go())


@pytest.mark.parametrize("reason", ["send the email", "password field", "payment form", "delete selected"])
def test_sensitive_lines_always_ask(reason):
    async def go():
        s, g = _gate_with_front("Safari")
        asked = []

        async def ask(cmd, verdict):
            asked.append(cmd.raw)
            return True

        g._ask = ask
        try:
            v = Verdict("confirm", reason)
            await g.ask(parse_line('type "x"'), v)
            await g.ask(parse_line('type "y"'), v)
            assert len(asked) == 2
        finally:
            s.tasks.close()

    asyncio.run(go())


def test_a_declined_line_is_not_trusted():
    async def go():
        s, g = _gate_with_front("Notes")
        answers = iter([False, True])

        async def ask(cmd, verdict):
            return next(answers)

        g._ask = ask
        try:
            v = Verdict("confirm", "typing")
            assert await g.ask(parse_line('type "a"'), v) is False
            assert await g.ask(parse_line('type "b"'), v) is True  # asked again, not trusted
        finally:
            s.tasks.close()

    asyncio.run(go())
