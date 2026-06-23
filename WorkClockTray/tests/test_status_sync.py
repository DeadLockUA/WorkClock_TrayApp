from datetime import datetime

from status_sync import reconcile, SyncDecision

NOW = datetime(2026, 6, 23, 12, 0, 0)
CLOCK_IN = datetime(2026, 6, 23, 8, 0, 0)


def test_out_to_in_appends_in_and_schedules():
    d = reconcile("OUT", "IN", CLOCK_IN, NOW)
    assert d.append_event is not None
    assert d.append_event.action == "IN"
    assert d.append_event.timestamp == CLOCK_IN
    assert d.schedule_reminder_from == CLOCK_IN
    assert d.cancel_reminder is False


def test_in_to_out_appends_out_and_cancels():
    d = reconcile("IN", "OUT", None, NOW)
    assert d.append_event is not None
    assert d.append_event.action == "OUT"
    assert d.append_event.timestamp == NOW
    assert d.cancel_reminder is True
    assert d.schedule_reminder_from is None


def test_unchanged_in_keeps_reminder_aligned_no_append():
    d = reconcile("IN", "IN", CLOCK_IN, NOW)
    assert d.append_event is None
    assert d.schedule_reminder_from == CLOCK_IN  # re-aligned each poll
    assert d.cancel_reminder is False


def test_unchanged_out_no_append_cancels():
    d = reconcile("OUT", "OUT", None, NOW)
    assert d.append_event is None
    assert d.cancel_reminder is True
    assert d.schedule_reminder_from is None


def test_in_without_clock_in_time_uses_now():
    d = reconcile("OUT", "IN", None, NOW)
    assert d.append_event.timestamp == NOW
    assert d.schedule_reminder_from == NOW
    assert d.append_event.action == "IN"
    assert d.cancel_reminder is False


def test_unreadable_state_is_noop():
    d = reconcile("IN", None, None, NOW)
    assert d == SyncDecision(None, None, False)
