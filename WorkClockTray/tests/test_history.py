from datetime import datetime

from history import ClockEvent, append_event, read_last_event, current_state, clocked_in_today


def test_no_history_returns_none_and_out(tmp_path):
    path = tmp_path / "history.csv"
    assert read_last_event(path) is None
    assert current_state(path) == "OUT"


def test_append_and_read_last(tmp_path):
    path = tmp_path / "history.csv"
    t1 = datetime(2026, 6, 22, 9, 0, 0)
    t2 = datetime(2026, 6, 22, 17, 30, 0)
    append_event(path, ClockEvent(t1, "IN", "success"))
    append_event(path, ClockEvent(t2, "OUT", "success"))

    last = read_last_event(path)
    assert last.timestamp == t2
    assert last.action == "OUT"
    assert last.status == "success"


def test_current_state_reflects_last_action(tmp_path):
    path = tmp_path / "history.csv"
    append_event(path, ClockEvent(datetime(2026, 6, 22, 9, 0, 0), "IN", "success"))
    assert current_state(path) == "IN"
    append_event(path, ClockEvent(datetime(2026, 6, 22, 17, 0, 0), "OUT", "success"))
    assert current_state(path) == "OUT"


def test_clocked_in_today_true_when_in_today(tmp_path):
    path = tmp_path / "history.csv"
    now = datetime(2026, 6, 23, 9, 0, 0)
    append_event(path, ClockEvent(datetime(2026, 6, 23, 8, 0, 0), "IN", "success"))
    assert clocked_in_today(path, now) is True


def test_clocked_in_today_false_when_in_was_yesterday(tmp_path):
    path = tmp_path / "history.csv"
    now = datetime(2026, 6, 23, 9, 0, 0)
    append_event(path, ClockEvent(datetime(2026, 6, 22, 8, 0, 0), "IN", "success"))
    assert clocked_in_today(path, now) is False


def test_clocked_in_today_false_when_only_out_today(tmp_path):
    path = tmp_path / "history.csv"
    now = datetime(2026, 6, 23, 18, 0, 0)
    append_event(path, ClockEvent(datetime(2026, 6, 23, 17, 0, 0), "OUT", "success"))
    assert clocked_in_today(path, now) is False


def test_clocked_in_today_false_when_no_history(tmp_path):
    path = tmp_path / "history.csv"
    assert clocked_in_today(path, datetime(2026, 6, 23, 9, 0, 0)) is False
