from datetime import datetime
from types import SimpleNamespace

from tray_app import build_status_text, status_text_from_status, build_clockout_label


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


from tray_app import toggle_label, build_clockout_label


def test_build_clockout_label_returns_expected_time():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    assert build_clockout_label(clock_in, 510) == "Rec. clock-out: 17:30"


def test_build_clockout_label_midnight_overflow():
    clock_in = datetime(2026, 6, 22, 22, 0, 0)
    assert build_clockout_label(clock_in, 510) == "Rec. clock-out: 06:30"


def test_build_clockout_label_none_when_no_clock_in():
    assert build_clockout_label(None, 510) is None


def test_toggle_label_when_in_shows_clock_out():
    assert toggle_label("IN") == "Clock Out"


def test_toggle_label_when_out_shows_clock_in():
    assert toggle_label("OUT") == "Clock In"


def test_toggle_label_when_unknown_defaults_to_clock_in():
    assert toggle_label(None) == "Clock In"


# ----- menu refresh regression tests -----
# On Windows, pystray bakes dynamic (callable) menu labels into the native menu
# and only re-evaluates them when icon.update_menu() is called. If the app
# mutates state (clock in/out, status poll) without refreshing, the tray keeps
# showing the stale "Clock In" / "Status: clocked OUT" labels even though the
# action succeeded. These tests guard against that regression.
import tray_app
from clock_client import ClockResult, ClockStatus


class _FakeIcon:
    """Records update_menu() calls; stands in for a real pystray.Icon."""

    def __init__(self, *args, **kwargs):
        self.menu = None
        self.update_menu_calls = 0

    def update_menu(self):
        self.update_menu_calls += 1

    def run(self):  # pragma: no cover - never started in tests
        pass

    def stop(self):  # pragma: no cover
        pass


class _FakeReminder:
    """No-op reminder so no real Timer threads are started during tests."""

    def __init__(self, *args, **kwargs):
        pass

    def schedule(self, *args, **kwargs):
        pass

    def cancel(self):
        pass


def _make_app(monkeypatch):
    monkeypatch.setattr(tray_app.pystray, "Icon", _FakeIcon)
    monkeypatch.setattr(tray_app, "ReminderScheduler", _FakeReminder)
    monkeypatch.setattr(tray_app, "append_event", lambda *a, **k: None)
    monkeypatch.setattr(tray_app, "notify", lambda *a, **k: None)
    return tray_app.WorkClockApp()


def test_do_toggle_refreshes_menu_after_clock_in(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(True, "IN", True, "Clocked in"),
    )
    app = _make_app(monkeypatch)

    app._do_toggle()

    assert app._last_status.state == "IN"          # model updated
    assert app.icon.update_menu_calls >= 1          # and the menu was refreshed


def test_do_toggle_does_not_refresh_when_toggle_fails(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(False, None, False, "Login failed"),
    )
    app = _make_app(monkeypatch)

    app._do_toggle()

    assert app.icon.update_menu_calls == 0          # nothing changed -> no refresh


def test_poll_status_refreshes_menu(monkeypatch):
    monkeypatch.setattr(
        tray_app, "read_status",
        lambda cfg: ClockStatus(True, "IN", None, "Clocked in"),
    )
    monkeypatch.setattr(tray_app, "current_state", lambda path: "OUT")
    app = _make_app(monkeypatch)

    assert app._poll_status() is True
    assert app.icon.update_menu_calls >= 1


# ----- auto clock-out label / checked helpers -----
from datetime import datetime as _dt


def test_auto_clockout_label_when_not_armed(monkeypatch):
    app = _make_app(monkeypatch)
    assert app._auto_clockout_label(None) == "Auto Clock Out"


def test_auto_clockout_label_when_armed(monkeypatch):
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)
    assert app._auto_clockout_label(None) == "Auto Clock Out 17:45"


def test_auto_clockout_checked_when_not_armed(monkeypatch):
    app = _make_app(monkeypatch)
    assert app._auto_clockout_checked(None) is False


def test_auto_clockout_checked_when_armed(monkeypatch):
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)
    assert app._auto_clockout_checked(None) is True


# ----- auto clock-out timer management -----
from types import SimpleNamespace as _SN


def test_disarm_cancels_timer_and_clears_state(monkeypatch):
    app = _make_app(monkeypatch)
    cancelled = []
    app._auto_clockout_timer = _SN(cancel=lambda: cancelled.append(True))
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._disarm_auto_clockout()

    assert cancelled, "cancel() was not called on the timer"
    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None


def test_do_auto_clockout_success_disarms(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(True, "OUT", True, "Clocked out"),
    )
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._do_auto_clockout()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None


def test_do_auto_clockout_failure_disarms(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(False, None, False, "Login failed"),
    )
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._do_auto_clockout()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None


def test_do_auto_clockout_wrong_direction_disarms(monkeypatch):
    # If perform_toggle returns IN (user was already out), disarm without recording event
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(True, "IN", True, "Clocked in"),
    )
    app = _make_app(monkeypatch)
    # Patch notify after _make_app so this wins
    notified = []
    monkeypatch.setattr(tray_app, "notify", lambda *a, **k: notified.append(a))
    app._auto_clockout_time = datetime(2026, 7, 2, 17, 45, 0)

    app._do_auto_clockout()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None
    # Should have notified twice: "Auto clocking out..." + error
    assert any("cancelled" in str(a).lower() or "already" in str(a).lower() for a in notified)


def test_manual_clockout_disarms_auto(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(True, "OUT", True, "Clocked out"),
    )
    app = _make_app(monkeypatch)
    cancelled = []
    app._auto_clockout_timer = _SN(cancel=lambda: cancelled.append(True))
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._do_toggle()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None
