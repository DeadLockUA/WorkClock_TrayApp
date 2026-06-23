from pathlib import Path

import pytest

from config import AppConfig
from clock_client import perform_clock, ClockResult, classify_color

MOCK_SELECTORS = {
    "username": "#user",
    "password": "#pass",
    "login": "#login-btn",
    "time_tracking_button": "#tt-btn",
    "ok_button": "#ok-btn",
}


def _mock_cfg(initial: str = "out") -> AppConfig:
    """Mock config. `initial` sets the starting clock state via the URL hash."""
    page = Path(__file__).parent / "mock_page.html"
    hash_ = "#in" if initial == "in" else "#out"
    return AppConfig(
        url=page.as_uri() + hash_,
        username="alice",
        password="secret",
        work_duration_minutes=480,
        reminder_lead_minutes=0,
        snooze_minutes=10,
        status_refresh_minutes=60,
        headless=True,
    )


# ---- classify_color (pure) ----

@pytest.mark.parametrize("color,expected", [
    ("rgb(0, 160, 0)", "IN"),
    ("rgb(220, 0, 0)", "OUT"),
    ("rgba(0, 128, 0, 1)", "IN"),
    ("rgba(255, 0, 0, 0.5)", "OUT"),
    ("rgb(100, 100, 100)", None),  # ambiguous
    ("", None),
    ("transparent", None),
])
def test_classify_color(color, expected):
    assert classify_color(color) == expected


# ---- perform_clock against the mock page ----

def test_clock_in_from_out_toggles_and_confirms():
    result = perform_clock(_mock_cfg("out"), "IN", selectors=MOCK_SELECTORS)
    assert isinstance(result, ClockResult)
    assert result.success is True
    assert result.action == "IN"
    assert result.changed is True


def test_clock_out_from_in_toggles_and_confirms():
    result = perform_clock(_mock_cfg("in"), "OUT", selectors=MOCK_SELECTORS)
    assert result.success is True
    assert result.action == "OUT"
    assert result.changed is True


def test_clock_in_when_already_in_is_a_noop():
    result = perform_clock(_mock_cfg("in"), "IN", selectors=MOCK_SELECTORS)
    assert result.success is True
    assert result.action == "IN"
    assert result.changed is False
    assert "already" in result.detail.lower()


def test_clock_out_when_already_out_is_a_noop():
    result = perform_clock(_mock_cfg("out"), "OUT", selectors=MOCK_SELECTORS)
    assert result.success is True
    assert result.changed is False
    assert "already" in result.detail.lower()


def test_login_failure_is_reported():
    cfg = _mock_cfg("out")
    cfg.username = ""  # mock page will not reveal the clock panel
    cfg.password = ""
    result = perform_clock(cfg, "IN", selectors=MOCK_SELECTORS)
    assert result.success is False
    assert result.changed is False
    assert "login" in result.detail.lower()


# ---- parse_tile_time (pure) ----

from datetime import datetime
from clock_client import parse_tile_time, read_status, ClockStatus


@pytest.mark.parametrize("text,expected", [
    ("Time Tracking\n8:00", (8, 0)),
    ("Time Tracking 16:42", (16, 42)),
    ("Time Tracking", None),
    ("no digits here", None),
    ("Time Tracking 99:99", None),  # invalid clock value
])
def test_parse_tile_time(text, expected):
    now = datetime(2026, 6, 23, 12, 30, 0)
    result = parse_tile_time(text, now)
    if expected is None:
        assert result is None
    else:
        h, m = expected
        assert result == datetime(2026, 6, 23, h, m, 0)


def test_read_status_in_returns_state_and_time():
    status = read_status(_mock_cfg("in"), selectors=MOCK_SELECTORS)
    assert isinstance(status, ClockStatus)
    assert status.success is True
    assert status.state == "IN"
    assert status.clock_in_time is not None
    assert (status.clock_in_time.hour, status.clock_in_time.minute) == (16, 23)


def test_read_status_out_has_no_clock_in_time():
    status = read_status(_mock_cfg("out"), selectors=MOCK_SELECTORS)
    assert status.success is True
    assert status.state == "OUT"
    assert status.clock_in_time is None


def test_read_status_login_failure():
    cfg = _mock_cfg("out")
    cfg.username = ""
    cfg.password = ""
    status = read_status(cfg, selectors=MOCK_SELECTORS)
    assert status.success is False
    assert status.state is None
