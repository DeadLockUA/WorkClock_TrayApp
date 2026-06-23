from datetime import datetime
from types import SimpleNamespace

from tray_app import build_status_text, status_text_from_status


def test_status_text_clocked_in():
    text = build_status_text("IN", datetime(2026, 6, 22, 9, 5, 0))
    assert text.startswith("Status:")
    assert "IN" in text
    assert "09:05" in text


def test_status_text_clocked_out():
    text = build_status_text("OUT", None)
    assert text.startswith("Status:")
    assert "OUT" in text


def _status(success, state, clock_in_time):
    return SimpleNamespace(success=success, state=state, clock_in_time=clock_in_time)


def test_status_text_from_status_in():
    s = _status(True, "IN", datetime(2026, 6, 23, 8, 0, 0))
    assert status_text_from_status(s) == "Status: clocked IN since 08:00"


def test_status_text_from_status_in_unknown_time():
    s = _status(True, "IN", None)
    assert status_text_from_status(s) == "Status: clocked IN since ?"


def test_status_text_from_status_out():
    s = _status(True, "OUT", None)
    assert status_text_from_status(s) == "Status: clocked OUT"


def test_status_text_from_status_none_when_unusable():
    assert status_text_from_status(None) is None
    assert status_text_from_status(_status(False, None, None)) is None
