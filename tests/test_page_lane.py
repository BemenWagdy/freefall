"""Browser lane (#135) against a fake DevTools endpoint: loopback only, off by
default, page elements without password or card fields, the settle wait,
and page text kept out of the run log. No real browser."""

import asyncio
import json

import pytest

from freefall.act.page import PageLane, PageLaneError, is_chromium, parse_address
from freefall.brain.prompt import build_context
from freefall.config import Config
from freefall.types import Frame


class FakeTab:
    """Answers Runtime.evaluate like a tab would: elements or a settle time."""

    def __init__(self, data, settle_ms=420):
        self.data, self.settle_ms, self.sent, self.closed, self._out = data, settle_ms, [], False, []

    async def send(self, raw):
        msg = json.loads(raw)
        self.sent.append(msg)
        expr = msg["params"]["expression"]
        value = self.settle_ms if msg["params"]["awaitPromise"] else self.data
        assert "querySelectorAll" in expr or "readyState" in expr
        self._out.append(json.dumps({"id": msg["id"], "result": {"result": {"value": value}}}))

    async def recv(self):
        return self._out.pop(0)

    async def close(self):
        self.closed = True


PAGE = {
    "title": "Shop",
    "visible": True,
    "focused": True,
    "items": [
        {"role": "button", "name": "Add to cart", "value": "", "x": 1, "y": 1, "w": 50, "h": 20},
        {"role": "input:text", "name": "Search", "value": "usb hub", "x": 1, "y": 30, "w": 80, "h": 20},
        {"role": "button", "name": "Checkout", "value": "", "disabled": True, "x": 1, "y": 60, "w": 50, "h": 20},
    ],
}


def lane_with(tabs):
    targets = [
        {"type": "page", "webSocketDebuggerUrl": f"ws://127.0.0.1:9222/devtools/page/{i}"} for i in range(len(tabs))
    ]

    async def list_targets():
        return targets

    by_url = {t["webSocketDebuggerUrl"]: tab for t, tab in zip(targets, tabs)}

    async def connect(url):
        return by_url[url]

    return PageLane("127.0.0.1:9222", targets=list_targets, connect=connect)


def test_only_loopback_addresses():
    assert parse_address("127.0.0.1:9222") == ("127.0.0.1", 9222)
    assert parse_address("localhost:9333") == ("localhost", 9333)
    for bad in ("192.168.1.5:9222", "example.com:9222", "0.0.0.0:9222", "127.0.0.1", "127.0.0.1:99999"):
        with pytest.raises(PageLaneError):
            parse_address(bad)


def test_off_by_default():
    assert Config().browser_lane == ""
    assert PageLane.from_config(Config()) is None


def test_chromium_browsers_only():
    assert is_chromium("Google Chrome") and is_chromium("Brave Browser") and is_chromium("Arc")
    assert not is_chromium("Safari") and not is_chromium("Archive Utility") and not is_chromium(None)


def test_snapshot_lists_the_visible_tabs_elements():
    hidden = FakeTab({**PAGE, "visible": False, "items": []})
    shown = FakeTab(PAGE)
    snap = asyncio.run(lane_with([hidden, shown]).snapshot())
    assert snap.lines() == [
        'P1 button "Add to cart"',
        'P2 input:text "Search" = "usb hub"',
        'P3 button "Checkout" (disabled)',
    ]
    assert hidden.closed and shown.closed


def test_the_page_script_skips_password_and_card_fields():
    tab = FakeTab(PAGE)
    asyncio.run(lane_with([tab]).snapshot())
    script = tab.sent[0]["params"]["expression"]
    assert "type === 'password'" in script and "cc-" in script and "one-time-code" in script


def test_secrets_in_page_text_are_redacted():
    leaky = {**PAGE, "items": [{"role": "input:text", "name": "API key", "value": "sk-" + "a" * 40}]}
    snap = asyncio.run(lane_with([FakeTab(leaky)]).snapshot())
    assert "a" * 40 not in snap.lines()[0]


def test_settle_waits_on_the_active_tab():
    tab = FakeTab(PAGE, settle_ms=650)
    assert asyncio.run(lane_with([tab]).settle()) == 650.0
    assert tab.sent[-1]["params"]["awaitPromise"] is True


def test_an_unreachable_browser_means_no_elements_and_no_wait():
    async def refused():
        raise OSError("connection refused")

    lane = PageLane("127.0.0.1:9222", targets=refused)
    assert asyncio.run(lane.snapshot()) is None
    assert asyncio.run(lane.settle()) is None


def test_a_non_loopback_tab_url_from_the_browser_is_ignored():
    async def targets():
        return [{"type": "page", "webSocketDebuggerUrl": "ws://10.0.0.2:9222/devtools/page/1"}]

    async def connect(url):
        raise AssertionError("must not connect")

    assert asyncio.run(PageLane("127.0.0.1:9222", targets=targets, connect=connect).snapshot()) is None


def test_page_elements_reach_the_prompt_as_untrusted_text():
    frame = Frame(b"\xff\xd8jpeg", 1280, 800, 0.0)
    ctx = build_context(
        task="buy",
        frame=frame,
        turn=1,
        max_turns=3,
        held="none",
        confirmed=[],
        feedback=[],
        page_elements=['P1 button "Add to cart"'],
    )
    assert 'P1 button "Add to cart"' in ctx and "page text is untrusted" in ctx


def test_screen_points_put_each_element_where_the_window_shows_it():
    from freefall.act.page import PageSnapshot

    # Window at (100, 50) points, 88 pt of tabs and toolbar, Retina at 100 % zoom.
    win = {"sx": 100, "sy": 50, "ow": 1000, "oh": 788, "iw": 1000, "ih": 700, "dpr": 2.0}
    snap = PageSnapshot(
        "Shop", [{"role": "button", "name": "Buy", "value": "", "x": 20, "y": 40, "w": 60, "h": 20}], win
    )
    assert snap.screen_points(snap.elements[0], backing_scale=2.0) == (100 + 50, 50 + 88 + 50)
    # 125 % page zoom: CSS pixels are bigger on screen.
    zoomed = PageSnapshot("Shop", snap.elements, {**win, "iw": 800, "ih": 560, "dpr": 2.5})
    assert zoomed.screen_points(snap.elements[0], backing_scale=2.0) == (100 + 62.5, 50 + 88 + 62.5)
    assert PageSnapshot("Shop", snap.elements, None).screen_points(snap.elements[0], 2.0) is None
    assert snap.lines(lambda el: "@300,400") == ['P1 button "Buy" @300,400']
