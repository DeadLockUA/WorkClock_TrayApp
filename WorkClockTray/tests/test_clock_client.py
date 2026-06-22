from pathlib import Path

import pytest

from config import AppConfig
from clock_client import perform_clock, ClockResult

MOCK_SELECTORS = {
    "username": "#user",
    "password": "#pass",
    "login": "#login-btn",
    "login_confirm": "#clock-panel",
    "clock_in": "#clock-in-btn",
    "clock_out": "#clock-out-btn",
    "confirm_in": "#status:has-text('Clocked IN')",
    "confirm_out": "#status:has-text('Clocked OUT')",
}


def _mock_cfg() -> AppConfig:
    page = Path(__file__).parent / "mock_page.html"
    return AppConfig(
        url=page.as_uri(),
        username="alice",
        password="secret",
        work_duration_minutes=480,
        reminder_lead_minutes=0,
        snooze_minutes=10,
        headless=True,
    )


@pytest.mark.parametrize("action,detail_text", [("IN", "Clocked IN"), ("OUT", "Clocked OUT")])
def test_perform_clock_success(action, detail_text):
    result = perform_clock(_mock_cfg(), action, selectors=MOCK_SELECTORS)
    assert isinstance(result, ClockResult)
    assert result.success is True
    assert result.action == action


def test_perform_clock_login_failure_is_reported():
    cfg = _mock_cfg()
    cfg.username = ""  # mock page will not reveal the clock panel
    cfg.password = ""
    result = perform_clock(cfg, "IN", selectors=MOCK_SELECTORS)
    assert result.success is False
    assert "login" in result.detail.lower()
