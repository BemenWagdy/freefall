"""#928: a refused line that stops the task names the line and the reason.

It used to be the fixed string "command failed or denied", so neither the
user nor brain.log could tell which step stopped the run, or why.
"""

from freefall.commands import Command
from freefall.server.dispatch import refusal_reason


def test_names_the_line_and_the_gates_reason():
    cmd = Command("press", {"key": "return"}, "press return")
    msg = refusal_reason(cmd, None, "Return after type (not confirmed)")
    assert msg == "stopped at `press return`: the safety check denied it (Return after type (not confirmed))"


def test_names_a_client_refusal():
    cmd = Command("click", {"x": 10, "y": 20}, "click 10 20")
    assert refusal_reason(cmd, "stale_target") == "stopped at `click 10 20`: the Mac refused it (stale_target)"


def test_never_includes_typed_text():
    cmd = Command("type", {"text": "hunter2 my secret"}, 'type "hunter2 my secret"')
    msg = refusal_reason(cmd, None, "secure field")
    assert "hunter2" not in msg
    assert msg.startswith("stopped at `type (17 characters)`")


def test_long_lines_are_shortened_and_unknown_causes_still_read():
    cmd = Command("open", {}, "open " + "x" * 200)
    msg = refusal_reason(cmd, None)
    assert "..." in msg and len(msg) < 140
    assert msg.endswith("it was denied")
