from datetime import datetime

from tray_app import build_status_text


def test_status_text_clocked_in():
    text = build_status_text("IN", datetime(2026, 6, 22, 9, 5, 0))
    assert text.startswith("Status:")
    assert "IN" in text
    assert "09:05" in text


def test_status_text_clocked_out():
    text = build_status_text("OUT", None)
    assert text.startswith("Status:")
    assert "OUT" in text
