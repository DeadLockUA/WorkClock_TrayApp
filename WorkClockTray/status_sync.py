"""Pure reconciliation between the app's known state and the real page state."""
from dataclasses import dataclass
from datetime import datetime

from history import ClockEvent


@dataclass
class SyncDecision:
    append_event: ClockEvent | None        # history row to append, or None
    schedule_reminder_from: datetime | None  # (re)schedule reminder from this clock-in time
    cancel_reminder: bool


def reconcile(
    local_state: str,
    real_state: str | None,
    real_clock_in: datetime | None,
    now: datetime,
) -> SyncDecision:
    """Decide history/reminder actions from local vs real clock state.

    - real IN:  align reminder to the real clock-in (or now); append an IN row
      only if we did not already think we were in.
    - real OUT: cancel the reminder; append an OUT row only if we did not already
      think we were out.
    - real None (unreadable): do nothing; keep the previous state.
    """
    if real_state == "IN":
        start = real_clock_in or now
        return SyncDecision(
            append_event=ClockEvent(start, "IN", "success") if local_state != "IN" else None,
            schedule_reminder_from=start,
            cancel_reminder=False,
        )
    if real_state == "OUT":
        return SyncDecision(
            append_event=ClockEvent(now, "OUT", "success") if local_state != "OUT" else None,
            schedule_reminder_from=None,
            cancel_reminder=True,
        )
    return SyncDecision(None, None, False)


def should_remind_clock_in(
    enabled: bool,
    now: datetime,
    poll_state: str | None,
    already_clocked_in_today: bool,
) -> bool:
    """Whether to show the weekday clock-in reminder at startup.

    True only when enabled, it's Mon-Fri, the confirmed real state is OUT, and
    no clock-in has been recorded today.
    """
    return (
        enabled
        and now.weekday() < 5
        and poll_state == "OUT"
        and not already_clocked_in_today
    )
