# Auto Clock Out — Design Spec

**Date:** 2026-07-02
**Scope:** Add an "Auto Clock Out" tray menu item that lets the user schedule an automatic clock-out at a chosen time.

---

## Requirement

The user can arm an automatic clock-out from the tray menu. When armed, the app performs a clock-out at the specified time without manual intervention. The feature is in-memory only — it resets on restart.

---

## Menu Appearance

**Not armed:**
```
Auto Clock Out
```
(no checkmark, no time)

**Armed:**
```
Auto Clock Out 17:45 ✓
```
(dynamic label shows chosen time, checkmark visible)

Full menu context:
```
Clock Out
─────────────────────
Status: clocked IN since 09:00
Rec. clock-out: 17:30
Auto Clock Out 17:45 ✓
─────────────────────
Settings
Quit
```

---

## Dialog

A small tkinter window (stdlib, no extra dependencies) opened in a dedicated thread:

```
┌─ Auto Clock Out ──────────────┐
│  Clock out at:  [17:30]       │
│                               │
│       [Cancel]  [OK]          │
└───────────────────────────────┘
```

- Entry field pre-filled with the recommended clock-out time (`clock_in + work_duration_minutes`). Falls back to current time + `work_duration_minutes` if clock-in time is unknown.
- Accepts HH:MM format only.
- Validation: must be a valid HH:MM value and must be in the future. Shows an inline error label on invalid input; does not close.
- OK confirms and arms the timer. Cancel closes without change.
- Dialog runs in its own thread (pystray callbacks do not run on the main thread; tkinter needs its own Tk root per thread).

---

## Behaviour Table

| Event | Result |
|-------|--------|
| Click "Auto Clock Out" — **not armed** | Open dialog pre-filled with recommended time |
| User clicks OK with valid future time | Arm timer, update label, show checkmark |
| User clicks Cancel | No change |
| Click "Auto Clock Out" — **armed** | Disarm immediately (cancel timer, clear label, remove checkmark) |
| Timer fires | Show toast "Time to clock out" then perform clock-out in a thread |
| Clock-out **succeeds** | Toast "Clocked OUT at HH:MM" (standard) |
| Clock-out **fails** | Toast with error message + disarm Auto Clock Out |
| User manually clocks out via toggle | Auto clock-out timer is cancelled automatically |
| App restarts | Auto Clock Out is off (in-memory only) |

---

## Architecture

### Two independent timers

The existing `reminder` (`ReminderScheduler`) continues to fire at `clock_in + work_duration_minutes` and show a notification toast. It is not modified.

The new `_auto_clockout_timer` (`threading.Timer`) is separate and fires at the exact wall-clock time the user chose. This clean separation means:
- The reminder is always a notification, never an action.
- The auto clock-out is always an action, independent of the reminder.
- Both can fire at the same time (if the user accepts the default) — the toast appears first, then the clock-out follows.

### State

```python
self._auto_clockout_timer: threading.Timer | None  # None when not armed
self._auto_clockout_time: datetime | None           # wall-clock target, None when not armed
```

Both are `None` when not armed. Access is safe under CPython's atomic rebind guarantee (same model as `_last_status`).

---

## Components (all in `tray_app.py`)

### `_auto_clockout_label(item) -> str`
Returns `"Auto Clock Out HH:MM"` when armed, `"Auto Clock Out"` otherwise.

### `_auto_clockout_checked(item) -> bool`
Returns `True` when armed.

### Menu item
```python
pystray.MenuItem(
    self._auto_clockout_label,
    self._auto_clockout_clicked,
    checked=self._auto_clockout_checked,
)
```

### `_auto_clockout_clicked(_icon, _item)`
- If armed → call `_disarm_auto_clockout()`, refresh menu.
- If not armed → start a daemon thread that runs `_show_auto_clockout_dialog()`.

### `_show_auto_clockout_dialog()`
Runs in its own thread. Opens a Tk root, builds the dialog, waits for user action:
- On OK with valid time → calls `_arm_auto_clockout(target_datetime)`.
- On Cancel or window close → no-op.
- Destroys the Tk root before returning.

### `_arm_auto_clockout(target: datetime)`
Cancels any existing `_auto_clockout_timer`, computes `delay = (target - now).total_seconds()`, creates a new `threading.Timer(delay, self._do_auto_clockout)`, stores `_auto_clockout_time = target`, starts the timer, calls `_refresh_menu()`.

### `_disarm_auto_clockout()`
Cancels `_auto_clockout_timer` if set, sets both fields to `None`, calls `_refresh_menu()`.

### `_do_auto_clockout()`
Called by the timer thread:
1. Show toast "Time to clock out (auto)" — same style as `_on_reminder`.
2. Acquire `_busy` lock (blocking=False). If busy → log warning, disarm, return.
3. Call `perform_toggle(self.cfg)`.
4. On success → record event, show "Clocked OUT at HH:MM", update `_last_status`, cancel reminder, disarm, refresh menu.
5. On failure → show error toast, disarm, refresh menu.

### Changes to `_do_toggle`
After a successful Clock Out result, call `_disarm_auto_clockout()` so a manual clock-out cancels the pending timer.

---

## Error Handling

- **Network / page failure:** error toast + disarm. No retry (per design decision).
- **Clock action already in progress:** log warning + disarm silently (edge case: timer fires while user is mid-toggle).
- **Invalid dialog input:** inline error in dialog, does not close.
- **Dialog opened with no clock-in time:** default time = `now + work_duration_minutes`.

---

## Testing

New unit tests in `tests/test_tray_app.py`:

| Test | What it checks |
|------|----------------|
| `test_auto_clockout_label_when_not_armed` | Label is "Auto Clock Out" |
| `test_auto_clockout_label_when_armed` | Label includes time string "HH:MM" |
| `test_auto_clockout_checked_when_not_armed` | Returns False |
| `test_auto_clockout_checked_when_armed` | Returns True |
| `test_disarm_cancels_timer_and_clears_state` | Timer cancelled, fields None |
| `test_do_auto_clockout_success_disarms` | Successful toggle → disarmed |
| `test_do_auto_clockout_failure_disarms` | Failed toggle → disarmed + error notify |
| `test_manual_clockout_disarms_auto` | `_do_toggle` OUT result → auto timer cancelled |
