from datetime import datetime

from reminder import compute_delay_seconds, ReminderScheduler


def test_delay_full_duration_no_lead():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 9, 0, 0)
    # 480 minutes work, 0 lead -> fire in 8h = 28800s
    assert compute_delay_seconds(clock_in, now, 480, 0) == 28800.0


def test_delay_with_lead():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 9, 0, 0)
    # 480 min work, 10 min lead -> 470 min = 28200s
    assert compute_delay_seconds(clock_in, now, 480, 10) == 28200.0


def test_delay_overdue_is_negative():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 18, 0, 0)  # 9h later, target was 8h
    assert compute_delay_seconds(clock_in, now, 480, 0) == -3600.0


class FakeTimer:
    """Records scheduling and lets the test fire/cancel manually."""
    def __init__(self, delay, callback):
        self.delay = delay
        self.callback = callback
        self.started = False
        self.cancelled = False

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        self.callback()


def test_scheduler_schedules_and_fires():
    created = []

    def factory(delay, callback):
        t = FakeTimer(delay, callback)
        created.append(t)
        return t

    fired = []
    sched = ReminderScheduler(on_fire=lambda: fired.append(True), timer_factory=factory)
    sched.schedule(28800.0)

    assert sched.is_active is True
    assert created[-1].delay == 28800.0
    assert created[-1].started is True

    created[-1].fire()
    assert fired == [True]
    assert sched.is_active is False


def test_negative_delay_clamped_to_zero():
    created = []
    sched = ReminderScheduler(
        on_fire=lambda: None,
        timer_factory=lambda delay, cb: created.append(FakeTimer(delay, cb)) or created[-1],
    )
    sched.schedule(-10.0)
    assert created[-1].delay == 0


def test_schedule_cancels_previous():
    created = []
    sched = ReminderScheduler(
        on_fire=lambda: None,
        timer_factory=lambda delay, cb: created.append(FakeTimer(delay, cb)) or created[-1],
    )
    sched.schedule(100.0)
    sched.schedule(200.0)
    assert created[0].cancelled is True
    assert created[1].cancelled is False


def test_cancel_marks_inactive():
    sched = ReminderScheduler(
        on_fire=lambda: None,
        timer_factory=lambda delay, cb: FakeTimer(delay, cb),
    )
    sched.schedule(100.0)
    sched.cancel()
    assert sched.is_active is False
