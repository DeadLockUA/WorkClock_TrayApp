"""Clock-out reminder: delay math and a cancellable background timer."""
import threading
from datetime import datetime, timedelta
from typing import Callable


def compute_delay_seconds(
    clock_in: datetime,
    now: datetime,
    work_duration_minutes: int,
    lead_minutes: int,
) -> float:
    """Seconds from `now` until the reminder should fire.

    Target = clock_in + (work_duration - lead). Negative if already overdue.
    """
    target = clock_in + timedelta(minutes=work_duration_minutes - lead_minutes)
    return (target - now).total_seconds()


class ReminderScheduler:
    """Wraps a single threading.Timer so it can be (re)scheduled and cancelled.

    `timer_factory(delay, callback)` must return an object with .start()/.cancel();
    it defaults to threading.Timer and is injected in tests.
    """

    def __init__(self, on_fire: Callable[[], None], timer_factory=threading.Timer):
        self._on_fire = on_fire
        self._timer_factory = timer_factory
        self._timer = None
        self.is_active = False

    def schedule(self, delay_seconds: float) -> None:
        self.cancel()
        delay = max(0, delay_seconds)
        self._timer = self._timer_factory(delay, self._fire)
        self._timer.start()
        self.is_active = True

    def _fire(self) -> None:
        self.is_active = False
        self._on_fire()

    def cancel(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self.is_active = False
