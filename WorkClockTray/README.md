# Work Clock Tray

Windows tray app that clocks you in/out on your company's ESS time-tracking page,
keeps a local history, and reminds you to clock out.

## How the real page works

The page uses a **single "Time Tracking" toggle button** whose colour shows your
current state — **red = clocked out, green = clocked in**. Clicking it toggles
the state and shows a dialog you dismiss with **OK**.

The app reads the button colour first, so "Clock In" only acts when you're
actually out (and "Clock Out" only when you're in). If you're already in the
requested state it does nothing and just tells you so — it can't accidentally
toggle you the wrong way.

> **Note on reliability:** the page sets the button colour asynchronously after
> login. The app waits for the page to settle and re-reads the colour before
> acting. In the rare case it still misreads, it will *report a failure* after a
> wrong toggle rather than silently succeed — if you ever see a failure toast,
> check your state on the page.

## Setup

```powershell
cd WorkClockTray
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## Configure

Copy `config.json.example` to `config.json` and fill in your `url`, `username`,
and `password`. Alternatively, on first run a `config.json` is created from
defaults — open it via the tray **Settings** item and set the required fields.

> Credentials are stored in **plain text** in `config.json` (git-ignored).
> Anyone with read access to the file can read your password.

| Key | Meaning | Default |
|-----|---------|---------|
| `url` | Your ESS time-tracking page URL | (required) |
| `username` / `password` | Your login | empty |
| `work_duration_minutes` | Work day length | 480 |
| `reminder_lead_minutes` | Fire reminder this many minutes early | 0 |
| `snooze_minutes` | Snooze length | 10 |
| `status_refresh_minutes` | How often to check real status (0 = off) | 60 |
| `headless` | Hide the browser | true |

## Run

```powershell
.venv\Scripts\python.exe tray_app.py
```

Tray menu: **Clock In / Clock Out** (single toggle), **Status**, **Settings**, **Quit**.

- **Clock In / Clock Out** — one item that shows the next action ("Clock Out" when
  you're in, "Clock In" when you're out). Clicking logs in headlessly and flips
  your state, then shows a toast with the result. Clocking in starts the clock-out
  reminder.
- **Status** — shows whether you're clocked in (and since when) from local history.
- **Settings** — opens `config.json`.

## Automatic status sync

Every `status_refresh_minutes` (and once at startup) the app logs in headlessly,
reads the Time Tracking tile (green = in, red = out, plus your clock-in time),
and updates the Status label, the clock-out reminder, and local history to match
the real page — so it stays correct even if you clock in/out on the website.
Set `status_refresh_minutes` to `0` to turn this off.

## Recalibrating selectors

Selectors for the real page live in `clock_client.py` (`SELECTORS`). If the page
changes, recapture them with the recorder:

```powershell
.venv\Scripts\python.exe -m playwright codegen "<your-ess-url>"
```

To debug a single action with a **visible** browser (saves a screenshot to
`screenshots/` on failure):

```powershell
.venv\Scripts\python.exe -c "from pathlib import Path; from config import load_config; from clock_client import perform_clock; print(perform_clock(load_config(Path('config.json')), 'IN', debug=True))"
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

The `clock_client` tests drive a local mock page (`tests/mock_page.html`) that
mimics the toggle button + colour + OK dialog, so the automation logic is tested
without contacting the real server.
