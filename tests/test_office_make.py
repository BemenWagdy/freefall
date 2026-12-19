"""`deck` and `doc` lines build a new PowerPoint or Word file from a one-line
outline instead of clicking slides together. Only new files, never an
overwrite; nothing opens in a dry run; a one-app session stays in its app."""

import asyncio
from datetime import datetime

import pytest

from freefall.act import office
from freefall.commands import parse_line

from test_brain import make

PITCH = (
    "Bean There: a neighborhood coffee shop | The problem: Chains feel impersonal; Locals want a third place "
    "| Our solution: Single-origin coffee; Cozy workspace | The ask: 150k to open in 6 months"
)


def test_outline_parsing():
    o = office.parse_outline(PITCH)
    assert (o.title, o.subtitle) == ("Bean There", "a neighborhood coffee shop")
    assert [s.heading for s in o.sections] == ["The problem", "Our solution", "The ask"]
    assert o.sections[0].points == ["Chains feel impersonal", "Locals want a third place"]
    assert o.sections[2].points == ["150k to open in 6 months"]
    with pytest.raises(office.OfficeError):
        office.parse_outline(" | ")


def test_lines_parse_and_bad_ones_are_refused():
    assert parse_line(f'deck "{PITCH}"').verb == "deck"
    assert parse_line('doc "Notes | Plan: ship it"').verb == "doc"
    empty = parse_line('deck ""')
    assert getattr(empty, "verb", None) != "deck"  # refused


def test_new_path_never_overwrites(tmp_path):
    now = datetime(2026, 12, 19, 11, 30)
    first = office.new_path("Bean There", ".pptx", folder=tmp_path, now=now)
    first.write_bytes(b"x")
    second = office.new_path("Bean There", ".pptx", folder=tmp_path, now=now)
    assert first.name == "Bean There 2026-12-19 11-30.pptx" and second.name.endswith("(2).pptx")
    assert office.new_path("a/b: ../c", ".pptx", folder=tmp_path).parent == tmp_path  # no path tricks


def test_builds_a_real_deck_and_doc(tmp_path):
    pytest.importorskip("pptx")
    pytest.importorskip("docx")
    from pptx import Presentation

    o = office.parse_outline(PITCH)
    p = office.new_path(o.title, ".pptx", folder=tmp_path)
    assert office.build_deck(o, p) == 4
    texts = [sh.text_frame.text for s in Presentation(str(p)).slides for sh in s.shapes if sh.has_text_frame]
    assert "Bean There" in texts and any("Locals want a third place" in t for t in texts)
    d = office.new_path(o.title, ".docx", folder=tmp_path)
    assert office.build_doc(o, d) == 3 and d.exists()


def test_a_dry_run_makes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(office, "OUT_DIR", tmp_path)
    brain, provider, backend, _ = make([f'deck "{PITCH}"\ndone "made"\n'], dry_run=True)
    asyncio.run(brain.run("make a pitch deck"))
    assert list(tmp_path.iterdir()) == []
    assert any("would make 'Bean There'" in f for f in brain.feedback)


def test_a_one_app_session_does_not_open_another_app(monkeypatch, tmp_path):
    monkeypatch.setattr(office, "OUT_DIR", tmp_path)
    monkeypatch.setattr(office, "pick_app", lambda kind: "Keynote")
    brain, *_ = make([f'deck "{PITCH}"\ndone "made"\n'], dry_run=False)
    opened = []

    async def fake_open(path, app, background):
        opened.append(app)

    monkeypatch.setattr(office, "open_file", fake_open)
    brain.locked_app = lambda: "Safari"
    asyncio.run(brain.run("make a pitch deck"))
    assert list(tmp_path.iterdir()) == [] and opened == []


def test_makes_and_opens_in_acting_modes(monkeypatch, tmp_path):
    pytest.importorskip("pptx")
    monkeypatch.setattr(office, "OUT_DIR", tmp_path)
    monkeypatch.setattr(office, "pick_app", lambda kind: "Keynote")
    opened = []

    async def fake_open(path, app, background):
        opened.append((path.suffix, app, background))

    monkeypatch.setattr(office, "open_file", fake_open)
    brain, *_ = make([f'deck "{PITCH}"\ndone "made"\n'], dry_run=False, background=True)
    asyncio.run(brain.run("make a pitch deck"))
    assert opened == [(".pptx", "Keynote", True)]  # Background mode never brings it forward
    assert len(list(tmp_path.glob("*.pptx"))) == 1
    assert any("Made Bean There" in f and "4 slides" in f for f in brain.feedback)
