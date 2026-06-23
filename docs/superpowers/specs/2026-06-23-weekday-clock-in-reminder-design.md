# Weekday Clock-In Reminder — Design

**Date:** 2026-06-23
**Status:** Approved (brainstorming)
**Extends:** [Work Clock Tray](2026-06-22-work-clock-tray-design.md), [Periodic Status Sync](2026-06-23-periodic-status-sync-design.md)

## Purpose

On a working day, remind the user to clock in if they start the app and haven't
clocked in yet — so they don't forget to start their day.

## Decisions (from brainstorming)

| Topic | Decision |
|-------|----------|
| When | **Startup only** (once), after the startup status poll. No recurring nags. |
| Avoid false nag | Only if **no clock-in is recorded for today** in local history (don't nag after a finished day). |
| Working day | **Mon–Fri** (`now.weekday() < 5`). No holiday calendar. |
| Poll-unknown | If the startup poll did not succeed (state unknown), **stay silent** — never nag without confirming the user is OUT. |
| Toast | Includes a **"Clock In" button** that triggers the toggle (clocks in) when clicked. |
| Enable flag | New config `clock_in_reminder: bool` (default `true`) so it can be turned off. |

## Fire conditions (all must hold)

1. `cfg.clock_in_reminder` is true;
2. `now.weekday() < 5` (Mon–Fri);
3. the startup poll succeeded and the real state is `"OUT"`;
4. there is no `IN` event dated today in local history.

## Components

### config.py
- Add default `clock_in_reminder: true`; add field `clock_in_reminder: bool` to `AppConfig`.

### history.py
- Add `clocked_in_today(path: Path, now: datetime) -> bool` — True if any `IN` event
  in `history.csv` has `timestamp.date() == now.date()`. False if file missing/empty.

### status_sync.py
- Add pure `should_remind_clock_in(enabled: bool, now: datetime, poll_state: str | None, already_clocked_in_today: bool) -> bool`:
  returns `enabled and now.weekday() < 5 and poll_state == "OUT" and not already_clocked_in_today`.

### tray_app.py
- Add `_clock_in_from_toast(*_args)` — spawns the `_do_toggle` worker (same as the
  menu toggle) so the toast button clocks in.
- Add `_maybe_remind_clock_in()`:
  - `state = self._last_status.state if (self._last_status and self._last_status.success) else None`;
  - if `should_remind_clock_in(self.cfg.clock_in_reminder, datetime.now(), state, clocked_in_today(HISTORY_PATH, datetime.now()))`:
    `notify("Work Clock", "Don't forget to clock in", buttons=["Clock In"], on_click=self._clock_in_from_toast)`.
- In `run()`, call `_maybe_remind_clock_in()` after the startup poll / fallback and
  before scheduling the recurring poll:
  ```python
  if not self._poll_status():
      self._restore_reminder_on_start()
  self._maybe_remind_clock_in()
  self._schedule_status_poll()
  self.icon.run()
  ```

## Error handling

`_maybe_remind_clock_in` reads history and calls `notify` (which never raises). Wrap
its body defensively so a failure here can never stop the tray from starting; log
and continue.

## Testing

- `history.clocked_in_today`: IN today → True; IN only on a prior date → False; OUT
  today but no IN → False; empty/missing file → False.
- `status_sync.should_remind_clock_in` (pure, exhaustive): positive case
  (enabled+weekday+OUT+not-worked → True); weekend → False; poll_state None → False;
  poll_state "IN" → False; already worked today → False; disabled → False.
- Tray wiring (`_maybe_remind_clock_in`, `_clock_in_from_toast`) is integration code
  exercised manually, consistent with the project's testing boundary.

## Known limitation

"No clock-in today" is judged from local history, which only records clock events
the app witnessed. If the app was closed during an entire shift, history won't show
today's clock-in and the reminder could fire in the evening. Accepted (matches the
periodic-sync "no back-fill" scope).

## Out of scope (YAGNI)

- Recurring/repeated reminders (startup-only chosen).
- Configurable time-of-day cutoff.
- Public-holiday awareness.
