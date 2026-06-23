# Periodic Status Sync — Design

**Date:** 2026-06-23
**Status:** Approved (brainstorming)
**Extends:** [Work Clock Tray](2026-06-22-work-clock-tray-design.md)

## Purpose

Keep the tray app's view of the clock state correct without the user clocking
through the app. On a configurable interval, the app logs in headlessly, reads
the real Time Tracking tile (colour = state, tile text = clock-in time), and
reconciles the app's Status label, clock-out reminder, and local history with
what the corporate page actually shows. This self-corrects when the user clocks
in/out directly on the website.

## Decisions (from brainstorming)

| Topic | Decision |
|-------|----------|
| Tile number meaning | The clock-in **time of day** when green (e.g. `8:00` = clocked in since 08:00). |
| What each poll updates | **Status label + reminder + history** — full reconciliation. |
| Interval | `status_refresh_minutes`, default **60**; **0 disables** the periodic check. |
| Read method | Headless login + settled colour read; **never clicks** (read-only). |

## Real page reference

The ESS dashboard shows a "Time Tracking" tile/button: green = clocked IN, red =
clocked OUT (confirmed live: green `rgb(34,139,34)`, red `rgb(178,34,34)`). When
green the tile shows the clock-in time of day (e.g. `8:00`). Colour is set
asynchronously after login — reads must be settled (network idle + stable
double-read), as already implemented in `clock_client._read_state_settled`.

## Components

### config.py
- New default `status_refresh_minutes: 60`. Loaded into `AppConfig` (new field).
  `0` disables the periodic poll.

### clock_client.py
- `_login(page, selectors, cfg) -> bool` — extract the shared login steps
  (goto, fill username/password, click Sign In, wait for the Time Tracking
  button). Returns True on success. Used by both `perform_clock` and the new
  `read_status` (DRY; replaces the duplicated login block in `perform_clock`).
- `read_status(cfg, selectors=SELECTORS, debug=False) -> ClockStatus` — log in,
  settled-read the button colour, read the tile text, parse the clock-in time;
  **no click**. Returns:
  ```
  @dataclass
  class ClockStatus:
      success: bool
      state: str | None          # "IN" | "OUT" | None (unreadable)
      clock_in_time: datetime | None  # parsed from tile when IN, else None
      detail: str
  ```
- `parse_tile_time(text, now) -> datetime | None` — pure helper. Extracts an
  `H:MM`/`HH:MM` from the tile text and returns `now`'s date at that time, or
  None if absent/unparseable.

### status_sync.py (new)
- `SyncDecision` dataclass:
  ```
  append_event: ClockEvent | None        # row to append, or None
  schedule_reminder_from: datetime | None # (re)schedule reminder from this clock-in time
  cancel_reminder: bool
  ```
- `reconcile(local_state, real_state, real_clock_in, now) -> SyncDecision` — pure:
  - `real_state == "IN"`: `schedule_reminder_from = real_clock_in or now`;
    `append_event = ClockEvent(real_clock_in or now, "IN", "success")` only if
    `local_state != "IN"`; `cancel_reminder = False`.
  - `real_state == "OUT"`: `cancel_reminder = True`;
    `append_event = ClockEvent(now, "OUT", "success")` only if
    `local_state != "OUT"`; `schedule_reminder_from = None`.
  - `real_state is None`: empty decision (no append, no schedule, no cancel) —
    caller keeps the previous state.

### tray_app.py
- New repeating poll. If `status_refresh_minutes == 0`, never scheduled.
  Otherwise a `threading.Timer` re-arms itself after each tick.
- Each tick:
  1. `self._busy.acquire(blocking=False)` — if not acquired (a manual clock
     action or a prior poll is running), skip this tick and re-arm. This reuses
     the existing busy lock so two headless browser sessions never overlap.
  2. `status = read_status(self.cfg)`. On failure: log, keep last cached status,
     re-arm, return (no toast, no history change).
  3. `decision = reconcile(current_state(HISTORY_PATH), status.state,
     status.clock_in_time, datetime.now())`.
  4. Apply: append the event if present; cancel the reminder, or schedule it from
     `schedule_reminder_from`; cache `status` for the Status label.
  5. Release the lock and re-arm the timer.
- Startup: run **one immediate poll** before entering the tray loop; this
  supersedes the previous history-only `_restore_reminder_on_start` (real state
  wins; the old method is removed or folded in).
- Status label: prefer the cached poll result
  (`clocked IN since HH:MM` / `clocked OUT`); fall back to local history if no
  poll has succeeded yet.

## Error handling

A failed poll (site down, login failure, unreadable colour) is logged to
`workclock.log`, leaves the last good status untouched, makes no history change,
and simply waits for the next tick. No notification spam.

## Testing

- `parse_tile_time`: pure unit tests (`"Time Tracking\n8:00"` → 08:00 today;
  `"Time Tracking\n16:42"` → 16:42; no-time text → None).
- `read_status` against the mock page (extended with tile time + colour, hash to
  set initial state): returns correct `state` and parsed `clock_in_time`; login
  failure returns `success=False`.
- `reconcile` pure unit tests: OUT→IN (append IN + schedule), IN→OUT (append OUT
  + cancel), unchanged-IN (no append, reminder kept aligned), unchanged-OUT (no
  append, cancel), unreadable (no-op).

## Out of scope (YAGNI)

- Reading the clock-out time from the red tile (we record OUT at poll time).
- Configurable per-event notifications on website-driven changes.
- Back-filling history for changes that happened while the app was closed beyond
  the current state.
