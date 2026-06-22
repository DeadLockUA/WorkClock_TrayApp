# Work Clock Tray — Design

**Date:** 2026-06-22
**Status:** Approved (brainstorming); updated after live calibration (see "Calibration findings")

## Calibration findings (2026-06-22) — real page model

Live `playwright codegen` against the authenticated page revealed the real
interaction, which differs from the original separate-buttons assumption. This
section supersedes the clock-flow description further below where they differ.

- **Login:** the ESS URL redirects to an IdentityServer sign-in page with
  Username / Password fields and a **Sign In** button. Username+password only
  (no SSO/2FA). Selectors captured.
- **Single toggle button:** clocking uses ONE button labelled "Time Tracking
  HH:MM". Its **background colour is the state**: red (`rgb(178,34,34)`) =
  currently clocked OUT, green (`rgb(34,139,34)`) = currently clocked IN.
  Clicking it toggles the state; the server decides in vs out.
- **Result dialog:** after clicking, a dialog reports "You clocked in/out at
  HH:MM" and is dismissed with **OK**.
- **Async state load:** the button colour is set asynchronously after login; an
  immediate read can catch a stale default and misdetect the state. This caused
  a real misfire during calibration (a second clock-in toggled despite already
  being in). **Mitigation:** `clock_client` waits for network idle and requires
  the classified colour to repeat on consecutive reads before trusting it
  (`_read_state_settled`).

**Resulting safe flow** (`perform_clock(action)`): log in → wait for the Time
Tracking button → settled-read the colour to learn current state → if the
requested state already holds, return a no-op (`changed=False`, no history, no
reminder change) → otherwise click, dismiss the OK dialog, settled-read again to
confirm the new state. `ClockResult` gains a `changed` flag. The tray keeps
separate Clock In / Clock Out items, each safe because it only toggles when the
opposite state holds.

**Residual risk:** if the settled read is still wrong (async window longer than
the stabilisation budget), the app could toggle the wrong way; the post-toggle
confirmation then reports failure rather than silently succeeding. Documented in
the README.

## Purpose

A Windows system-tray application that clocks the user in and out of their working
day on the corporate Softworks Clockwise ESS page, keeps a local history of those
events, and reminds the user when it is time to clock out.

Target page: `https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm`

## Decisions (from brainstorming)

| Topic | Decision |
|-------|----------|
| Automation level | **Fully automated** — app logs in and clicks the clock button unattended. |
| Login method | Username + password only (fully scriptable, no 2FA/SSO). |
| Credentials storage | **Plain config file** (`config.json`). User-chosen; not the most secure — file is git-ignored and the trade-off is accepted. |
| Browser mode | **Headless** (hidden). Only a tray notification is shown on completion. |
| Local history | **Yes** — append each successful clock event to a local CSV. |
| Clock-out reminder | **Work-duration based** — fires a configurable duration after clock-in, with a configurable lead time. |
| Tech stack | **Python + pystray + Playwright** (headless Chromium). |

## Architecture

New folder: `D:\git\DeadLockUA_GitHub\WorkClockTray\`

Focused modules, each with one clear purpose:

- `tray_app.py` — entry point. Builds the `pystray` tray icon + context menu, owns
  app lifecycle and wires the other modules together.
- `config.py` — loads/saves `config.json` (credentials, work duration, reminder lead
  time, snooze, headless flag, URL, paths).
- `clock_client.py` — Playwright automation. Launches headless Chromium, opens the
  Softworks URL, logs in, clicks clock-in or clock-out, verifies success, closes.
  No UI; returns a result object (success/failure + detail).
- `reminder.py` — schedules and fires the clock-out reminder via a background timer
  thread. Cancellable; restorable on restart from history.
- `notifier.py` — thin wrapper around Windows toast notifications (success, failure,
  reminder with snooze action).
- `history.py` — appends successful clock events to a local CSV log; can read back
  the last event to determine current clocked-in/out state.

### Tray menu

```
Clock In
Clock Out
──────────
Status            (disabled label: last action / reminder countdown)
Settings          (opens config.json)
Quit
```

## The calibration problem

The Softworks page is behind a login and cannot be inspected ahead of time, so the
exact field/button selectors are unknown. Rather than guess them, we use Playwright's
built-in recorder (`playwright codegen`) in a one-time session where the user logs in
and clicks clock-in/out. The generated selectors are pasted into `clock_client.py`.
The automation is therefore built from the real page, not invented.

Selectors to capture during calibration:
- username field, password field, login submit button
- a post-login element that confirms login succeeded
- clock-in button, clock-out button
- a confirmation element/text shown after a successful clock action

## Clock-in / clock-out flow

1. Tray shows "Clocking in…" and disables the menu to prevent double-clicks.
2. `clock_client` launches headless Chromium, navigates to the URL, fills
   username/password from config, submits.
3. Verifies login succeeded (expected post-login element). If login fails → toast
   error, abort, nothing logged.
4. Clicks the clock-in button, waits for the page's confirmation element/text.
5. On success: close browser → `history` appends `timestamp, IN, success` → toast
   "Clocked in at HH:MM" → start the clock-out reminder timer.
6. Clock-out is the mirror image: clicks clock-out button, logs `OUT`, cancels any
   pending reminder.

## Error handling

- Every step has explicit timeouts. Any failure (page down, selector not found, login
  rejected, network error) results in: no local log entry, a clear toast describing
  the failure, and details appended to a rotating `error.log`.
- A `--debug` flag runs non-headless and saves a screenshot on failure (reusing the
  screenshot pattern from `InternetPageParser`) to diagnose page changes.
- A confirmation toast reflects whether the corporate system actually registered the
  action (based on the confirmation element), so a silent failure cannot look like
  success.

## Clock-out reminder

- On successful clock-in, `reminder` starts a background timer for
  `work_duration − lead_time` (both configurable).
  Defaults: `work_duration = 480 min (8h)`, `lead_time = 0 min` (fires at the 8h mark).
- When it fires: toast "Time to clock out (worked 8h)" with a **Snooze** action
  (configurable, default 10 min).
- Cancelled if the user clocks out earlier.
- The timer is in-memory. On app start, `reminder` reads the last event from
  `history.csv`; if the user is still clocked in, it restores the reminder for the
  remaining time. This survives restarts without needing a database.

## Configuration

`config.json` (plain text, git-ignored):

```json
{
  "url": "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm",
  "username": "",
  "password": "",
  "work_duration_minutes": 480,
  "reminder_lead_minutes": 0,
  "snooze_minutes": 10,
  "headless": true
}
```

## Testing

- Unit tests (pytest) for `config`, `history`, and `reminder` timer logic using an
  injected/fake clock — no real waiting.
- `clock_client` tested against a small local static HTML mock that mimics the login
  form and clock buttons, verifying automation logic without hitting the corporate
  server.
- Manual end-to-end via the `--debug` visible run once selectors are calibrated.

## Repo layout

```
WorkClockTray/
  tray_app.py
  config.py
  clock_client.py
  reminder.py
  notifier.py
  history.py
  requirements.txt
  README.md
  .gitignore        # excludes config.json, *.log, screenshots/, history.csv
  tests/
    test_config.py
    test_history.py
    test_reminder.py
    test_clock_client.py
    mock_page.html
```

## Out of scope (YAGNI)

- 2FA/SSO handling (login is username+password only).
- Encrypted/OS-vault credential storage (plain file chosen by user).
- Multiple users / profiles.
- Auto-start on Windows boot (can be added later if wanted).
