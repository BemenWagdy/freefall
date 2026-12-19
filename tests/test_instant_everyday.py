"""More everyday requests run without a model call: web search, editing keys,
top and bottom of the page, and window keys. Each is still an ordinary
command line that goes through the safety gate."""

import pytest

from freefall import instant


@pytest.mark.parametrize(
    "said, url",
    [
        ("google cats", "https://www.google.com/search?q=cats"),
        ("Google best pizza in Paris.", "https://www.google.com/search?q=best+pizza+in+Paris"),
        ("search the web for flights to Rome", "https://www.google.com/search?q=flights+to+Rome"),
        ("search google for 1 + 1", "https://www.google.com/search?q=1+%2B+1"),
        ("look up the weather online", "https://www.google.com/search?q=the+weather"),
    ],
)
def test_web_search_opens_a_search_page(said, url):
    got = instant.match(said, platform="macos")
    assert got is not None and got.kind == "open" and got.text == url


@pytest.mark.parametrize(
    "said",
    ["search for cats", "google", "look up Anna", "search my mail for invoices", "google " + "x" * 300],
)
def test_ambiguous_searches_still_go_to_the_model(said):
    # "search for X" often means the search field of the app in front.
    assert instant.match(said, platform="macos") is None


@pytest.mark.parametrize(
    "said, mac, other",
    [
        ("copy", ("cmd", "c"), ("control", "c")),
        ("paste that", ("cmd", "v"), ("control", "v")),
        ("select all", ("cmd", "a"), ("control", "a")),
        ("scroll to the top", ("cmd", "up"), ("control", "home")),
        ("go to the bottom of the page", ("cmd", "down"), ("control", "end")),
        ("new window", ("cmd", "n"), ("control", "n")),
    ],
)
def test_everyday_keys(said, mac, other):
    assert instant.match(said, platform="macos").keys == mac
    assert instant.match(said, platform="linux").keys == other


@pytest.mark.parametrize("said, keys", [("minimize", ("cmd", "m")), ("full screen", ("control", "cmd", "f"))])
def test_mac_only_window_keys(said, keys):
    assert instant.match(said, platform="macos").keys == keys
    assert instant.match(said, platform="windows") is None


def test_longer_requests_are_not_mistaken_for_a_key():
    for said in ["copy this paragraph into Notes", "paste it in the email to Anna", "select all the photos from May"]:
        assert instant.match(said, platform="macos") is None
