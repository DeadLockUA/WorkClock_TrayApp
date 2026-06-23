# Single Toggle Button — Design

**Date:** 2026-06-23
**Status:** Approved (brainstorming)
**Extends:** [Work Clock Tray](2026-06-22-work-clock-tray-design.md), [Periodic Status Sync](2026-06-23-periodic-status-sync-design.md)

## Purpose

The Softworks page has only a single Time Tracking button that toggles state —
there is no way to choose "in" vs "out" explicitly. The tray menu's separate
"Clock In" / "Clock Out" items misrepresent this. Replace them with one dynamic
toggle item that always reflects the action a click will perform.

## Decision (from brainstorming)

- Single tray item with a **dynamic label**: shows **"Clock Out"** when currently
  clocked in, **"Clock In"** when currently clocked out (state from the cached
  poll result, falling back to local history).

## Components

### clock_client.py
- Add `perform_toggle(cfg: AppConfig, selectors: dict = SELECTORS, debug: bool = False) -> ClockResult`:
  log in once → settled-read `state_before` → click the Time Tracking button →
  dismiss the OK dialog if present → settled-read `state_after`. Returns:
  - success: `state_after` is not None and `!= state_before` →
    `ClockResult(success=True, action=state_after, changed=True, detail="Clocked in"/"Clocked out")`.
  - failure: state unreadable, or `state_after == state_before` →
    `ClockResult(success=False, action=..., changed=False, detail=...)`. Never
    raises (returns a failure result on any exception). Browser always closed.
- **Remove `perform_clock`** and its tests. The separate-direction action no
  longer exists on the page; keeping it is dead code. `read_status`, `_login`,
  `_read_state_settled`, `classify_color`, `_fail`, `ClockResult`, `ClockStatus`
  remain. `ClockResult.action` now means "resulting state" for toggles.

### tray_app.py
- Add pure `toggle_label(state: str | None) -> str`: returns `"Clock Out"` when
  `state == "IN"`, else `"Clock In"`. Unit-tested.
- Replace the two menu items with one action item whose label is a callable that
  computes current state (`status_text`-style: prefer `self._last_status.state`,
  else `current_state(HISTORY_PATH)`) and returns `toggle_label(state)`.
- Replace `_clock_in_clicked` / `_clock_out_clicked` / `_do_clock(action)` with
  `_toggle_clicked(_icon, _item)` (spawns a daemon worker) → `_do_toggle()`:
  - non-blocking `self._busy` acquire (skip with an "in progress" toast if busy);
  - reload cfg; `result = perform_toggle(self.cfg)`;
  - on failure: fail toast + log, return (no history, no reminder change);
  - on success: `append_event(ClockEvent(now, result.action, "success"))`,
    toast `f"Clocked {result.action} at HH:MM"`, set
    `self._last_status = ClockStatus(True, result.action, now if IN else None, "manual")`,
    then `_schedule_reminder(now)` if `result.action == "IN"` else
    `self.reminder.cancel()`;
  - release the lock in `finally`.

### README.md
- Update the menu description: one **Clock In / Out** toggle item that shows the
  next action and flips the state.

## Unchanged

Periodic poll, `reconcile`, reminder, config, history format — untouched. The
poll still drives status/reminder/history; the manual toggle is just the
single-button equivalent of the old manual clock.

## Testing

- Replace the `perform_clock` mock-page tests with `perform_toggle` tests:
  out→in (success, action "IN", changed True), in→out (success, action "OUT"),
  login failure (success False). Reuse the existing mock page and `_mock_cfg`.
- Add `toggle_label` unit tests: `"IN"` → "Clock Out"; `"OUT"` → "Clock In";
  `None` → "Clock In".
- Full suite stays green.

## Out of scope (YAGNI)

- Keeping a separate-direction action "just in case".
- Changing how the periodic poll determines or reconciles state.
