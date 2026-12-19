"""Browser lane (#135): read the active tab of a Chromium browser through its
DevTools protocol, opt-in.

The user starts the browser with remote debugging on a profile made for
Freefall, for example

    open -na "Google Chrome" --args --remote-debugging-port=9222 \\
        --user-data-dir="$HOME/.freefall/chrome-profile"

and sets `browser_lane = "127.0.0.1:9222"` in their own config. Freefall
never launches a browser or connects to a port by itself, and refuses any
address that is not loopback.

What the lane gives the planner while such a browser is in front:
- the page's visible interactive elements (role, name, value), so it can
  read real button labels, prices and field values even where the
  accessibility tree is thin. Password, hidden and payment-card fields are
  left out, and text goes through the same redaction as everything else;
- a settle wait after each action: until the page has loaded and its
  network has been quiet briefly (capped), so the next screenshot is not
  taken mid-load.

Frames still come from screen capture and actions still go through the
normal command path and safety gate: the lane only reads.
"""

from __future__ import annotations

import asyncio
import itertools
import json
from dataclasses import dataclass
from typing import Any

from ..redact import redact

LOOPBACK = ("127.0.0.1", "localhost", "::1", "[::1]")
CHROMIUM = ("google chrome", "chromium", "brave browser", "microsoft edge", "arc", "vivaldi", "opera")
MAX_PAGE_ELEMENTS = 80
CONNECT_TIMEOUT_S = 1.0
CALL_TIMEOUT_S = 2.0
SETTLE_CAP_S = 3.0


class PageLaneError(ValueError):
    pass


def parse_address(value: str) -> tuple[str, int]:
    """'127.0.0.1:9222' -> (host, port); refuses anything not on loopback."""
    value = value.strip()
    host, sep, port = value.rpartition(":")
    if not sep or not port.isdigit() or not 0 < int(port) < 65536:
        raise PageLaneError("browser_lane is host:port, such as 127.0.0.1:9222")
    if host not in LOOPBACK:
        raise PageLaneError("browser_lane must be a loopback address (127.0.0.1, localhost or ::1)")
    return host, int(port)


def is_chromium(app: str | None) -> bool:
    if not app:
        return False
    key = app.strip().lower().removesuffix(".app")
    return any(key == name or key.startswith(name + " ") for name in CHROMIUM)


# Runs in the page. Reads only; returns plain data.
ELEMENTS_JS = r"""
(() => {
  const SEL = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=checkbox],' +
    '[role=radio],[role=tab],[role=menuitem],[role=option],[role=switch],[contenteditable=""],[contenteditable=true]';
  const vw = innerWidth, vh = innerHeight, out = [];
  const clean = s => String(s || '').replace(/\s+/g, ' ').trim();
  for (const el of document.querySelectorAll(SEL)) {
    if (out.length >= %(max)d) break;
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom <= 0 || r.right <= 0 || r.top >= vh || r.left >= vw) continue;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || Number(st.opacity) === 0) continue;
    const type = (el.getAttribute('type') || '').toLowerCase();
    const ac = (el.getAttribute('autocomplete') || '').toLowerCase();
    if (type === 'password' || type === 'hidden' || /password|cc-|one-time-code|csc/.test(ac)) continue;
    const tag = el.tagName.toLowerCase();
    const role = el.getAttribute('role') || (tag === 'input' ? 'input:' + (type || 'text') : tag);
    const field = (tag === 'input' || tag === 'textarea' || tag === 'select');
    let name = clean(el.getAttribute('aria-label') || (field ? '' : el.innerText) ||
      (el.labels && el.labels[0] && el.labels[0].innerText) || el.getAttribute('placeholder') ||
      el.getAttribute('title') || el.getAttribute('alt') || (type === 'submit' || type === 'button' ? el.value : ''));
    let value = '';
    if (type === 'checkbox' || type === 'radio') value = el.checked ? 'checked' : 'unchecked';
    else if (tag === 'select') value = clean(el.selectedOptions[0] && el.selectedOptions[0].text);
    else if (field && type !== 'submit' && type !== 'button') value = clean(el.value);
    out.push({role, name: name.slice(0, 80), value: value.slice(0, 60), disabled: !!el.disabled,
              x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height)});
  }
  return {title: clean(document.title).slice(0, 120), visible: document.visibilityState === 'visible',
          focused: document.hasFocus(), items: out,
          win: {sx: screenX, sy: screenY, ow: outerWidth, oh: outerHeight, iw: innerWidth, ih: innerHeight,
                dpr: devicePixelRatio}};
})()
"""

# Resolves once the page is loaded and no resource finished for 300 ms, or at the cap.
SETTLE_JS = r"""
new Promise(res => {
  try { performance.setResourceTimingBufferSize(5000); } catch (e) {}
  const t0 = performance.now(), cap = %(cap_ms)d;
  let last = performance.getEntriesByType('resource').length, quiet = 0;
  const tick = () => {
    const n = performance.getEntriesByType('resource').length;
    if (document.readyState === 'complete' && n === last) quiet += 100; else { quiet = 0; last = n; }
    if (quiet >= 300 || performance.now() - t0 > cap)
      requestAnimationFrame(() => requestAnimationFrame(() => res(Math.round(performance.now() - t0))));
    else setTimeout(tick, 100);
  };
  tick();
})
"""


@dataclass
class PageSnapshot:
    title: str
    elements: list[dict[str, Any]]
    window: dict[str, float] | None = None  # the tab's window, from the page (screen points / CSS px)

    def screen_points(self, el: dict[str, Any], backing_scale: float) -> tuple[float, float] | None:
        """The element's centre in global screen points (macOS, Y down), or
        None when the page did not say where its window is."""
        w = self.window
        if not w or backing_scale <= 0:
            return None
        zoom = w["dpr"] / backing_scale  # page zoom: 1.0 at 100 %
        if not 0.25 <= zoom <= 5:
            return None
        left = w["sx"] + (w["ow"] - w["iw"] * zoom)  # no side frame on macOS: the gap is 0
        top = w["sy"] + (w["oh"] - w["ih"] * zoom)  # tabs and toolbar above the page
        return left + (el["x"] + el["w"] / 2) * zoom, top + (el["y"] + el["h"] / 2) * zoom

    def lines(self, where=None) -> list[str]:
        """Prompt lines. `where(el)` -> "@X,Y" or "" puts each element's
        centre in the model's coordinates, so it can click exactly there."""
        out = []
        for n, el in enumerate(self.elements, 1):
            line = f"P{n} {el['role']}"
            if el["name"]:
                line += f' "{el["name"]}"'
            if el["value"] and el["value"] != el["name"]:
                line += f' = "{el["value"]}"'
            if el.get("disabled"):
                line += " (disabled)"
            at = where(el) if where else ""
            out.append(f"{line} {at}" if at else line)
        return out


def _clean_item(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    role, name, value = (str(item.get(k) or "")[:80] for k in ("role", "name", "value"))
    if not role.isprintable() or not name.isprintable() or not value.isprintable():
        return None
    box = [item.get(k) for k in ("x", "y", "w", "h")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in box):
        box = [0, 0, 0, 0]
    return {
        "role": role[:32],
        "name": redact(name).replace('"', "'"),
        "value": redact(value).replace('"', "'"),
        "disabled": item.get("disabled") is True,
        "x": box[0],
        "y": box[1],
        "w": box[2],
        "h": box[3],
    }


def _window(data: Any) -> dict[str, float] | None:
    keys = ("sx", "sy", "ow", "oh", "iw", "ih", "dpr")
    if not isinstance(data, dict) or not all(
        isinstance(data.get(k), (int, float)) and not isinstance(data.get(k), bool) for k in keys
    ):
        return None
    w = {k: float(data[k]) for k in keys}
    return w if w["iw"] > 0 and w["ih"] > 0 and w["dpr"] > 0 else None


class PageLane:
    """One browser's DevTools endpoint. `targets` and `connect` are seams for
    tests: by default httpx reads /json/list and websockets opens a tab."""

    def __init__(self, address: str, targets=None, connect=None):
        self.host, self.port = parse_address(address)
        self._targets = targets or self._http_targets
        self._connect = connect or self._ws_connect
        self._ids = itertools.count(1)

    @classmethod
    def from_config(cls, cfg) -> PageLane | None:
        address = getattr(cfg, "browser_lane", "") or ""
        return cls(address) if address else None

    # -------------------------------------------------------------- transport
    async def _http_targets(self) -> list[dict]:
        import httpx

        host = f"[{self.host.strip('[]')}]" if ":" in self.host.strip("[]") else self.host
        async with httpx.AsyncClient(timeout=CONNECT_TIMEOUT_S, trust_env=False) as client:
            r = await client.get(f"http://{host}:{self.port}/json/list")
            r.raise_for_status()
            data = r.json()
        return data if isinstance(data, list) else []

    async def _ws_connect(self, url: str):
        from websockets.asyncio.client import connect

        async with asyncio.timeout(CONNECT_TIMEOUT_S):
            return await connect(url, max_size=4 << 20, proxy=None)

    def _page_urls(self, targets: list[dict]) -> list[str]:
        out = []
        for t in targets:
            url = t.get("webSocketDebuggerUrl") if isinstance(t, dict) else None
            if t.get("type") == "page" and isinstance(url, str) and url.startswith("ws://"):
                host = url[5:].split("/", 1)[0].rpartition(":")[0]
                if host in LOOPBACK:  # the browser's own answer must stay on loopback too
                    out.append(url)
        return out[:6]

    async def _evaluate(self, ws, expression: str, await_promise: bool = False, timeout: float = CALL_TIMEOUT_S):
        mid = next(self._ids)
        params = {"expression": expression, "returnByValue": True, "awaitPromise": await_promise}
        await ws.send(json.dumps({"id": mid, "method": "Runtime.evaluate", "params": params}))

        async def answer():
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == mid:
                    return msg

        async with asyncio.timeout(timeout):
            msg = await answer()
        result = (msg.get("result") or {}).get("result") or {}
        return result.get("value")

    async def _active(self):
        """(open connection, snapshot data) for the tab the user is looking at."""
        for url in self._page_urls(await self._targets()):
            ws = await self._connect(url)
            try:
                data = await self._evaluate(ws, ELEMENTS_JS % {"max": MAX_PAGE_ELEMENTS})
            except Exception:
                await ws.close()
                continue
            if isinstance(data, dict) and data.get("visible"):
                return ws, data
            await ws.close()
        return None, None

    # -------------------------------------------------------------------- API
    async def snapshot(self) -> PageSnapshot | None:
        """The active tab's elements, or None when the browser is unreachable
        or no tab is visible. Never raises."""
        try:
            ws, data = await self._active()
        except Exception:
            return None
        if ws is None:
            return None
        await ws.close()
        items = [c for c in map(_clean_item, data.get("items") or []) if c]
        return PageSnapshot(
            redact(str(data.get("title") or ""))[:120], items[:MAX_PAGE_ELEMENTS], _window(data.get("win"))
        )

    async def settle(self, cap_s: float = SETTLE_CAP_S) -> float | None:
        """Wait until the active tab has loaded and gone quiet; returns the ms
        waited, or None when it could not tell. Never raises."""
        try:
            ws, _ = await self._active()
            if ws is None:
                return None
            try:
                ms = await self._evaluate(
                    ws, SETTLE_JS % {"cap_ms": int(cap_s * 1000)}, await_promise=True, timeout=cap_s + 1.0
                )
            finally:
                await ws.close()
            return float(ms) if isinstance(ms, (int, float)) else None
        except Exception:
            return None
