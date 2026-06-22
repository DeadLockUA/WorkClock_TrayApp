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
