"""Make documents directly instead of clicking through an office app.

`deck "Title: subtitle | Heading: point; point | Heading: point"` builds a
PowerPoint file from that outline in ~/Documents/Freefall, then opens it in
PowerPoint (or Keynote, or the default app). `doc "Title | Heading: text;
text"` does the same for a Word document. Clicking a deck together slide by
slide took dozens of model turns and often failed; this is one line.

Safety: only ever creates a new file in that folder (never overwrites, never
reads anything), posts no input, and opens the file without bringing the app
forward in Background mode. A session limited to one app opens it only when
that app is the one it would open in.
"""

from __future__ import annotations

import asyncio
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

MAX_SLIDES = 25
MAX_POINTS = 8
MAX_HEADING = 120
MAX_POINT = 240
OUT_DIR = Path.home() / "Documents" / "Freefall"

PRESENTATION_APPS = ("Microsoft PowerPoint", "Keynote")
WORD_APPS = ("Microsoft Word", "Pages")

# A calm, readable look: dark title band, accent rule, large type.
INK = (0x1F, 0x23, 0x2B)
ACCENT = (0x2F, 0x6F, 0xEB)
MUTED = (0x5B, 0x63, 0x70)
FONT = "Helvetica Neue"  # on every Mac; PowerPoint and Keynote both have it


class OfficeError(ValueError):
    pass


@dataclass
class Section:
    heading: str
    points: list[str] = field(default_factory=list)


@dataclass
class Outline:
    title: str
    subtitle: str
    sections: list[Section]


def parse_outline(text: str, max_sections: int = MAX_SLIDES) -> Outline:
    """'Title: subtitle | Heading: a; b | Heading: c' -> Outline."""
    parts = [p.strip() for p in text.split("|")]
    parts = [p for p in parts if p]
    if not parts:
        raise OfficeError("needs a title, then sections separated by |")
    head, _, sub = parts[0].partition(":")
    title, subtitle = head.strip()[:MAX_HEADING], sub.strip()[:MAX_POINT]
    if not title:
        raise OfficeError("needs a title before the first |")
    sections = []
    for part in parts[1:]:
        heading, sep, body = part.partition(":")
        points = [" ".join(p.split())[:MAX_POINT] for p in body.split(";")] if sep else []
        points = [p for p in points if p][:MAX_POINTS]
        heading = " ".join(heading.split())[:MAX_HEADING]
        if heading:
            sections.append(Section(heading, points))
    if len(sections) > max_sections:
        raise OfficeError(f"at most {max_sections} sections")
    return Outline(title, subtitle, sections)


def _slug(title: str) -> str:
    s = re.sub(r"[^\w\s-]", "", title, flags=re.UNICODE).strip()
    return re.sub(r"\s+", " ", s)[:60] or "Untitled"


def new_path(title: str, suffix: str, folder: Path | None = None, now: datetime | None = None) -> Path:
    """A path that does not exist yet: never overwrites a file."""
    folder = folder or OUT_DIR
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H-%M")
    base = folder / f"{_slug(title)} {stamp}"
    path = Path(f"{base}{suffix}")
    n = 2
    while path.exists():
        path = Path(f"{base} ({n}){suffix}")
        n += 1
    return path


def available() -> dict[str, bool]:
    out = {}
    for name, module in (("deck", "pptx"), ("doc", "docx")):
        try:
            __import__(module)
            out[name] = True
        except ImportError:
            out[name] = False
    return out


def build_seed(outline: Outline, path: Path) -> int:
    """The title slide only, in the template's own placeholders, for
    office_live to theme and fill on screen. Returns 1."""
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)  # 16:9
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = outline.title
    if len(s.placeholders) > 1:
        s.placeholders[1].text = outline.subtitle
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(path))
    return 1


def build_deck(outline: Outline, path: Path) -> int:
    """Write the .pptx; returns the number of slides."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)  # 16:9

    def band(slide, height):
        shape = slide.shapes.add_shape(1, 0, 0, prs.slide_width, height)  # rectangle
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(*INK)
        shape.line.fill.background()
        return shape

    def text_box(slide, left, top, width, height, text, size, color, bold=False):
        box = slide.shapes.add_textbox(left, top, width, height)
        tf = box.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = text
        p.font.size, p.font.bold, p.font.name = Pt(size), bold, FONT
        p.font.color.rgb = RGBColor(*color)
        return tf

    blank = prs.slide_layouts[6]
    # Title slide
    s = prs.slides.add_slide(blank)
    band(s, prs.slide_height)
    text_box(s, Inches(0.9), Inches(2.5), Inches(11.5), Inches(1.6), outline.title, 48, (0xFF, 0xFF, 0xFF), True)
    rule = s.shapes.add_shape(1, Inches(0.9), Inches(4.15), Inches(1.6), Inches(0.08))
    rule.fill.solid()
    rule.fill.fore_color.rgb = RGBColor(*ACCENT)
    rule.line.fill.background()
    if outline.subtitle:
        text_box(s, Inches(0.9), Inches(4.4), Inches(11.5), Inches(1.2), outline.subtitle, 24, (0xC9, 0xD1, 0xDD))
    # Content slides
    for n, sec in enumerate(outline.sections, 2):
        s = prs.slides.add_slide(blank)
        band(s, Inches(1.35))
        text_box(s, Inches(0.7), Inches(0.3), Inches(12), Inches(0.9), sec.heading, 32, (0xFF, 0xFF, 0xFF), True)
        if sec.points:
            tf = text_box(s, Inches(0.9), Inches(1.9), Inches(11.6), Inches(5), "", 22, INK)
            for i, point in enumerate(sec.points):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.text = f"•  {point}"
                p.font.size = Pt(24 if len(sec.points) <= 4 else 20)
                p.font.name = FONT
                p.font.color.rgb = RGBColor(*INK)
                p.space_after = Pt(14)
        text_box(s, Inches(12.2), Inches(6.9), Inches(1), Inches(0.4), str(n), 12, MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(path))
    return len(prs.slides)


def build_doc(outline: Outline, path: Path) -> int:
    """Write the .docx; returns the number of sections."""
    from docx import Document

    d = Document()
    d.add_heading(outline.title, 0)
    if outline.subtitle:
        d.add_paragraph(outline.subtitle).italic = True
    for sec in outline.sections:
        d.add_heading(sec.heading, 1)
        for point in sec.points:
            d.add_paragraph(point)
    path.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(path))
    return len(outline.sections)


def pick_app(kind: str, apps_dir: Path = Path("/Applications")) -> str | None:
    for name in PRESENTATION_APPS if kind == "deck" else WORD_APPS:
        if (apps_dir / f"{name}.app").exists():
            return name
    return None


async def open_file(path: Path, app: str | None, background: bool) -> str | None:
    """Open with `open` (macOS); returns an error or None."""
    if sys.platform != "darwin":
        return "opening files is macOS only for now"
    args = ["/usr/bin/open"] + (["-g"] if background else []) + (["-a", app] if app else []) + [str(path)]
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
    )
    try:
        async with asyncio.timeout(15):
            _, err = await proc.communicate()
    except TimeoutError:
        return "the app did not open the file in time"
    return None if proc.returncode == 0 else (err.decode(errors="replace").strip()[:200] or "open failed")
