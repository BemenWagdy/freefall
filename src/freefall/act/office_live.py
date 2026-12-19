"""Build a deck live in PowerPoint, where the user watches it.

The file is written first (a title slide, by python-pptx, in
Documents/Freefall) and opened with `open`, which also gives sandboxed
PowerPoint access to it. An AppleScript then applies a built-in theme and
adds each slide while the user watches, and saves the file in place (no
new path, so PowerPoint asks for no folder access). Slide text travels as
script arguments, never inside the script source, so no text can change
what the script does.
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from pathlib import Path

from .office import Outline

THEMES_DIR = Path("/Applications/Microsoft PowerPoint.app/Contents/Resources/Office Themes")
THEMES = ("Ion Boardroom", "Facet", "Integral", "Retrospect", "Slice", "Wisp", "Dividend", "Celestial")
SLIDE_PAUSE_S = 0.35  # between slides: quick, but each one can be seen arriving
POINT_PAUSE_S = 0.12  # between bullet points on a slide
TIMEOUT_S = 120

# argv: file name, theme path ("" = keep), slide pause, point pause, then
# title/points pairs (points joined with linefeeds).
SCRIPT = r"""
on run argv
	set fileName to item 1 of argv
	set themePath to item 2 of argv
	set slidePause to (item 3 of argv) as real
	set pointPause to (item 4 of argv) as real
	tell application "Microsoft PowerPoint"
		set p to missing value
		repeat 60 times
			repeat with q in presentations
				if name of q is fileName then set p to contents of q
			end repeat
			if p is not missing value then exit repeat
			delay 0.25
		end repeat
		if p is missing value then error "the file did not open in PowerPoint"
		if themePath is not "" then
			try
				apply theme p file name themePath
			end try
		end if
		set AppleScript's text item delimiters to linefeed
		set i to 5
		repeat while i < (count of argv)
			set heading to item i of argv
			set pts to text items of (item (i + 1) of argv)
			set s to make new slide at end of p with properties {layout:slide layout text slide}
			try
				go to slide (view of document window 1) number (slide index of s)
			end try
			set content of text range of text frame of shape 1 of s to heading
			set body to ""
			repeat with pt in pts
				if body is "" then
					set body to (contents of pt)
				else
					set body to body & return & (contents of pt)
				end if
				set content of text range of text frame of shape 2 of s to body
				delay pointPause
			end repeat
			delay slidePause
			set i to i + 2
		end repeat
		try
			go to slide (view of document window 1) number 1
		end try
		save p
		return (count of slides of p) as text
	end tell
end run
"""


def theme_for(title: str, themes_dir: Path = THEMES_DIR) -> str:
    """A built-in theme that exists here, picked from the title (the same
    title gets the same look); "" when none is installed."""
    have = [t for t in THEMES if (themes_dir / f"{t}.thmx").exists()]
    if not have:
        return ""
    n = int(hashlib.sha256(title.encode()).hexdigest(), 16) % len(have)
    return str(themes_dir / f"{have[n]}.thmx")


def arguments(outline: Outline, path: Path, theme: str) -> list[str]:
    args = [path.name, theme, str(SLIDE_PAUSE_S), str(POINT_PAUSE_S)]
    for s in outline.sections:
        args += [s.heading, "\n".join(s.points) or " "]
    return args


async def fill_deck(outline: Outline, path: Path, runner=None) -> tuple[int | None, str | None]:
    """Add the slides live; returns (slide count, error)."""
    if sys.platform != "darwin":
        return None, "live building is macOS only"
    argv = ["/usr/bin/osascript", "-", *arguments(outline, path, theme_for(outline.title))]
    if runner is not None:
        return await runner(argv, SCRIPT)
    proc = await asyncio.create_subprocess_exec(
        *argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        async with asyncio.timeout(TIMEOUT_S):
            out, err = await proc.communicate(SCRIPT.encode())
    except TimeoutError:
        proc.kill()
        return None, "PowerPoint did not finish in time"
    if proc.returncode != 0:
        return None, (err.decode(errors="replace").strip()[-200:] or "the PowerPoint script failed")
    try:
        return int(out.decode().strip()), None
    except ValueError:
        return None, None
