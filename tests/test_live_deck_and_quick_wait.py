"""Decks built live in PowerPoint (office_live), and long waits that end once
the screen is still. No PowerPoint or desktop: the script runner and frames
are fakes."""

import asyncio
import time

import pytest

from freefall.act import office, office_live
from freefall.brain import loop as brain_loop

from test_brain import make
from test_office_make import PITCH


def test_slide_text_travels_as_arguments_never_inside_the_script(tmp_path):
    o = office.parse_outline('Evil" & do shell script "x | Sec: a"; b')
    args = office_live.arguments(o, tmp_path / "Evil.pptx", "")
    assert args[:2] == ["Evil.pptx", ""]
    assert 'do shell script "x' not in office_live.SCRIPT
    assert "on run argv" in office_live.SCRIPT and args[4:] == ["Sec", 'a"\nb']


def test_theme_is_stable_and_only_installed_ones(tmp_path):
    assert office_live.theme_for("Brew Better", themes_dir=tmp_path) == ""
    (tmp_path / "Facet.thmx").write_bytes(b"x")
    assert office_live.theme_for("Brew Better", themes_dir=tmp_path).endswith("Facet.thmx")


def _live(monkeypatch, tmp_path, result):
    pytest.importorskip("pptx")
    monkeypatch.setattr(office, "OUT_DIR", tmp_path)
    monkeypatch.setattr(office, "pick_app", lambda kind: "Microsoft PowerPoint")
    opened, ran = [], []

    async def fake_open(path, app, background):
        opened.append(path.name)

    async def fake_fill(outline, path, runner=None):
        ran.append(path.name)
        return result

    monkeypatch.setattr(office, "open_file", fake_open)
    monkeypatch.setattr(office_live, "fill_deck", fake_fill)
    brain, *_ = make([f'deck "{PITCH}"\ndone "made"\n'], dry_run=False, live_files=True)
    asyncio.run(brain.run("make a pitch deck"))
    return brain, opened, ran


def test_live_deck_opens_the_title_slide_then_fills_it(monkeypatch, tmp_path):
    brain, opened, ran = _live(monkeypatch, tmp_path, (4, None))
    assert opened == ran and len(opened) == 1
    from pptx import Presentation

    (f,) = tmp_path.glob("*.pptx")
    assert len(Presentation(str(f)).slides) == 1  # the seed; PowerPoint adds the rest on screen
    assert any("live in Microsoft PowerPoint" in x for x in brain.feedback)


def test_a_failed_live_build_reports_it(monkeypatch, tmp_path):
    brain, opened, ran = _live(monkeypatch, tmp_path, (None, "PowerPoint did not finish in time"))
    assert any("stopped: PowerPoint did not finish in time" in x for x in brain.feedback)


def test_a_long_wait_ends_once_the_screen_is_still(monkeypatch):
    monkeypatch.setattr(brain_loop, "QUICK_WAIT_QUIET_S", 0.3)
    monkeypatch.setattr(brain_loop, "QUICK_WAIT_FLOOR_S", 0.2)
    brain, *_ = make(['wait 8000\ndone "waited"\n'], dry_run=False)
    t0 = time.monotonic()
    asyncio.run(brain.run("wait for the page"))
    assert time.monotonic() - t0 < 4
    assert any("ended after" in f and "stopped changing" in f for f in brain.feedback)


def test_a_short_wait_is_left_alone(monkeypatch):
    brain, *_ = make(['wait 500\ndone "waited"\n'], dry_run=False)
    asyncio.run(brain.run("wait a moment"))
    assert not any("ended after" in f for f in brain.feedback)
