# Work Clock Tray Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows system-tray app that clocks the user in/out on the Softworks Clockwise ESS page (headless, automated), logs events locally, and reminds the user to clock out after a configurable work duration.

**Architecture:** Six focused Python modules under `WorkClockTray/`: `config` (plain JSON settings), `history` (CSV event log + current state), `reminder` (background timer with injectable clock), `notifier` (Windows toast wrapper), `clock_client` (Playwright headless automation), and `tray_app` (pystray icon + menu wiring). Pure-logic modules are fully unit-tested; the Playwright client is tested against a local mock HTML page; selectors for the real page are captured in a one-time calibration step.

**Tech Stack:** Python 3.12, Playwright (Chromium), pystray, Pillow (tray icon), win11toast, pytest.

## Global Constraints

- Python 3.12.x.
- Code comments, docstrings, and error messages in English (per user memory). User-facing CLI/notification text may be Russian, but default to English unless told otherwise.
- Credentials live in `WorkClockTray/config.json` — **plain text, git-ignored**. Never commit it.
- Target URL: `https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm`
- Defaults: `work_duration_minutes=480`, `reminder_lead_minutes=0`, `snooze_minutes=10`, `headless=true`.
- Action values are the literal strings `"IN"` and `"OUT"` everywhere.
- All work happens inside `WorkClockTray/`. Run all commands from that folder unless stated otherwise.
- Commit after every task. Do not commit `config.json`, `*.log`, `history.csv`, `screenshots/`, or `.venv/`.

---

## File Structure

```
WorkClockTray/
  config.py           # AppConfig dataclass, load_config, save_config
  history.py          # ClockEvent, append_event, read_last_event, current_state
  reminder.py         # compute_delay_seconds, ReminderScheduler
  notifier.py         # notify (toast wrapper, exception-safe)
  clock_client.py     # ClockResult, SELECTORS, perform_clock (Playwright)
  tray_app.py         # entry point: pystray icon/menu, build_status_text
  requirements.txt
  README.md
  .gitignore
  conftest.py         # puts WorkClockTray/ on sys.path for tests
  tests/
    test_config.py
    test_history.py
    test_reminder.py
    test_notifier.py
    test_clock_client.py
    mock_page.html
```

---

### Task 1: Project scaffold + config module

**Files:**
- Create: `WorkClockTray/.gitignore`
- Create: `WorkClockTray/requirements.txt`
- Create: `WorkClockTray/conftest.py`
- Create: `WorkClockTray/config.py`
- Test: `WorkClockTray/tests/test_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `AppConfig` dataclass with fields: `url: str`, `username: str`, `password: str`, `work_duration_minutes: int`, `reminder_lead_minutes: int`, `snooze_minutes: int`, `headless: bool`.
  - `load_config(path: pathlib.Path) -> AppConfig` — if the file is missing, writes defaults and returns them; otherwise reads and merges over defaults (missing keys filled from defaults).
  - `save_config(path: pathlib.Path, cfg: AppConfig) -> None` — writes pretty JSON.
  - `DEFAULT_CONFIG: dict` — the default values.

- [ ] **Step 1: Create the virtual environment and install tooling**

Run from `WorkClockTray/`:
```bash
python -m venv .venv
# PowerShell:  .venv\Scripts\Activate.ps1
# Git Bash:    source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install playwright pystray Pillow win11toast pytest
python -m playwright install chromium
```

- [ ] **Step 2: Create `WorkClockTray/.gitignore`**

```gitignore
.venv/
__pycache__/
*.pyc
config.json
history.csv
*.log
screenshots/
```

- [ ] **Step 3: Create `WorkClockTray/requirements.txt`**

```text
playwright>=1.44
pystray>=0.19
Pillow>=10.0
win11toast>=0.35
pytest>=8.0
```

- [ ] **Step 4: Create `WorkClockTray/conftest.py`** (makes modules importable as top-level in tests)

```python
"""Ensure the WorkClockTray package root is importable from tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
```

- [ ] **Step 5: Write the failing test** — `WorkClockTray/tests/test_config.py`

```python
from pathlib import Path

from config import AppConfig, load_config, save_config


def test_load_creates_defaults_when_missing(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)

    assert path.exists()
    assert cfg.url == "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm"
    assert cfg.work_duration_minutes == 480
    assert cfg.reminder_lead_minutes == 0
    assert cfg.snooze_minutes == 10
    assert cfg.headless is True
    assert cfg.username == ""
    assert cfg.password == ""


def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)
    cfg.username = "alice"
    cfg.password = "secret"
    cfg.work_duration_minutes = 450
    save_config(path, cfg)

    reloaded = load_config(path)
    assert reloaded.username == "alice"
    assert reloaded.password == "secret"
    assert reloaded.work_duration_minutes == 450


def test_missing_keys_filled_from_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"username": "bob"}', encoding="utf-8")

    cfg = load_config(path)
    assert cfg.username == "bob"
    assert cfg.snooze_minutes == 10  # filled from defaults
```

- [ ] **Step 6: Run test to verify it fails**

Run: `python -m pytest tests/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'config'`.

- [ ] **Step 7: Write `WorkClockTray/config.py`**

```python
"""Application configuration stored as plain JSON.

NOTE: credentials are stored in plain text by design choice. The file is
git-ignored. Anyone with read access to config.json can read the password.
"""
import json
from dataclasses import dataclass, asdict
from pathlib import Path

DEFAULT_CONFIG = {
    "url": "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm",
    "username": "",
    "password": "",
    "work_duration_minutes": 480,
    "reminder_lead_minutes": 0,
    "snooze_minutes": 10,
    "headless": True,
}


@dataclass
class AppConfig:
    url: str
    username: str
    password: str
    work_duration_minutes: int
    reminder_lead_minutes: int
    snooze_minutes: int
    headless: bool


def load_config(path: Path) -> AppConfig:
    """Load config from `path`. Create it with defaults if missing.

    Any keys absent from the file are filled from DEFAULT_CONFIG.
    """
    path = Path(path)
    if not path.exists():
        cfg = AppConfig(**DEFAULT_CONFIG)
        save_config(path, cfg)
        return cfg

    raw = json.loads(path.read_text(encoding="utf-8"))
    merged = {**DEFAULT_CONFIG, **raw}
    # Keep only known keys so an unexpected key cannot break the dataclass.
    merged = {k: merged[k] for k in DEFAULT_CONFIG}
    return AppConfig(**merged)


def save_config(path: Path, cfg: AppConfig) -> None:
    """Write `cfg` to `path` as pretty-printed JSON."""
    path = Path(path)
    path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
```

- [ ] **Step 8: Run test to verify it passes**

Run: `python -m pytest tests/test_config.py -v`
Expected: PASS (3 passed).

- [ ] **Step 9: Commit**

```bash
git add WorkClockTray/.gitignore WorkClockTray/requirements.txt WorkClockTray/conftest.py WorkClockTray/config.py WorkClockTray/tests/test_config.py
git commit -m "feat: project scaffold and config module"
```

---

### Task 2: History module (CSV event log + current state)

**Files:**
- Create: `WorkClockTray/history.py`
- Test: `WorkClockTray/tests/test_history.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `ClockEvent` dataclass: `timestamp: datetime`, `action: str` (`"IN"`/`"OUT"`), `status: str` (e.g. `"success"`).
  - `append_event(path: Path, event: ClockEvent) -> None` — appends one CSV row (`timestamp_iso,action,status`), writing a header if the file is new.
  - `read_last_event(path: Path) -> ClockEvent | None` — returns the most recent event, or `None` if the file is missing/empty.
  - `current_state(path: Path) -> str` — `"IN"` if the last event was a successful `IN`, else `"OUT"` (also `"OUT"` when no history).

- [ ] **Step 1: Write the failing test** — `WorkClockTray/tests/test_history.py`

```python
from datetime import datetime

from history import ClockEvent, append_event, read_last_event, current_state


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_history.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'history'`.

- [ ] **Step 3: Write `WorkClockTray/history.py`**

```python
"""Local CSV log of clock-in/out events."""
import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_HEADER = ["timestamp", "action", "status"]


@dataclass
class ClockEvent:
    timestamp: datetime
    action: str  # "IN" or "OUT"
    status: str  # e.g. "success"


def append_event(path: Path, event: ClockEvent) -> None:
    """Append one event as a CSV row, writing the header for a new file."""
    path = Path(path)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(_HEADER)
        writer.writerow([event.timestamp.isoformat(), event.action, event.status])


def read_last_event(path: Path) -> ClockEvent | None:
    """Return the most recent event, or None if there is no history."""
    path = Path(path)
    if not path.exists():
        return None
    with path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    data_rows = [r for r in rows if r and r != _HEADER]
    if not data_rows:
        return None
    ts, action, status = data_rows[-1]
    return ClockEvent(datetime.fromisoformat(ts), action, status)


def current_state(path: Path) -> str:
    """Return 'IN' if currently clocked in, else 'OUT'."""
    last = read_last_event(path)
    if last is not None and last.action == "IN" and last.status == "success":
        return "IN"
    return "OUT"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_history.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/history.py WorkClockTray/tests/test_history.py
git commit -m "feat: local CSV clock event history"
```

---

### Task 3: Reminder module (delay computation + scheduler)

**Files:**
- Create: `WorkClockTray/reminder.py`
- Test: `WorkClockTray/tests/test_reminder.py`

**Interfaces:**
- Consumes: nothing (callers pass plain values).
- Produces:
  - `compute_delay_seconds(clock_in: datetime, now: datetime, work_duration_minutes: int, lead_minutes: int) -> float` — seconds until the reminder should fire = `(clock_in + (work_duration - lead)) - now`. May be negative (overdue).
  - `ReminderScheduler(on_fire: Callable[[], None], timer_factory=threading.Timer)` with methods `schedule(delay_seconds: float) -> None` (cancels any existing timer first; a delay `<= 0` schedules with `0`), `cancel() -> None`, and attribute `is_active: bool`.

- [ ] **Step 1: Write the failing test** — `WorkClockTray/tests/test_reminder.py`

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_reminder.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'reminder'`.

- [ ] **Step 3: Write `WorkClockTray/reminder.py`**

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_reminder.py -v`
Expected: PASS (7 passed).

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/reminder.py WorkClockTray/tests/test_reminder.py
git commit -m "feat: clock-out reminder scheduler"
```

---

### Task 4: Notifier module (exception-safe toast wrapper)

**Files:**
- Create: `WorkClockTray/notifier.py`
- Test: `WorkClockTray/tests/test_notifier.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `notify(title: str, message: str, buttons: list[str] | None = None, on_click=None) -> None` — shows a Windows toast. Never raises: any backend error is logged and swallowed (a notification failure must not crash the tray app).
  - `_backend(title, message, buttons, on_click) -> None` — the real toast call (separated so tests can monkeypatch it).

- [ ] **Step 1: Write the failing test** — `WorkClockTray/tests/test_notifier.py`

```python
import notifier


def test_notify_calls_backend(monkeypatch):
    calls = []
    monkeypatch.setattr(
        notifier, "_backend",
        lambda title, message, buttons, on_click: calls.append((title, message)),
    )
    notifier.notify("Hi", "Body")
    assert calls == [("Hi", "Body")]


def test_notify_swallows_backend_errors(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("toast failed")

    monkeypatch.setattr(notifier, "_backend", boom)
    # Must not raise.
    notifier.notify("Hi", "Body")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_notifier.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'notifier'`.

- [ ] **Step 3: Write `WorkClockTray/notifier.py`**

```python
"""Windows toast notifications. All failures are logged and swallowed."""
import logging

logger = logging.getLogger(__name__)


def _backend(title: str, message: str, buttons, on_click) -> None:
    """Send the actual toast via win11toast. Separated for testability."""
    from win11toast import toast

    kwargs = {}
    if buttons:
        kwargs["buttons"] = list(buttons)
    if on_click is not None:
        kwargs["on_click"] = on_click
    toast(title, message, **kwargs)


def notify(title: str, message: str, buttons=None, on_click=None) -> None:
    """Show a toast. Never raises — a failed notification must not crash the app."""
    try:
        _backend(title, message, buttons, on_click)
    except Exception:  # noqa: BLE001 - notifications are best-effort
        logger.exception("Failed to show notification: %s / %s", title, message)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_notifier.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/notifier.py WorkClockTray/tests/test_notifier.py
git commit -m "feat: exception-safe toast notifier"
```

---

### Task 5: Clock client (Playwright automation + mock-page test)

**Files:**
- Create: `WorkClockTray/clock_client.py`
- Create: `WorkClockTray/tests/mock_page.html`
- Test: `WorkClockTray/tests/test_clock_client.py`

**Interfaces:**
- Consumes: `AppConfig` from `config`.
- Produces:
  - `ClockResult` dataclass: `success: bool`, `action: str`, `detail: str`.
  - `SELECTORS: dict[str, str]` — selector map for the **real** Softworks page. Ships with placeholder values clearly marked `CALIBRATE`; filled in Task 7.
  - `perform_clock(cfg: AppConfig, action: str, selectors: dict = SELECTORS, debug: bool = False) -> ClockResult` — opens `cfg.url`, logs in, clicks the clock button for `action` (`"IN"`/`"OUT"`), waits for the confirmation element, returns a `ClockResult`. On `debug=True` runs non-headless and saves a screenshot to `screenshots/` on failure.

**Note on the mock page:** the test drives a local HTML file whose selectors differ from the real-page placeholders, so the test passes its own selector map. This verifies the automation *logic* without contacting the corporate server.

- [ ] **Step 1: Create the mock page** — `WorkClockTray/tests/mock_page.html`

```html
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Mock Clock</title></head>
<body>
  <div id="login-panel">
    <input id="user" type="text" />
    <input id="pass" type="password" />
    <button id="login-btn" onclick="doLogin()">Login</button>
  </div>

  <div id="clock-panel" style="display:none">
    <button id="clock-in-btn" onclick="setStatus('Clocked IN')">Clock In</button>
    <button id="clock-out-btn" onclick="setStatus('Clocked OUT')">Clock Out</button>
    <div id="status"></div>
  </div>

  <script>
    function doLogin() {
      var u = document.getElementById('user').value;
      var p = document.getElementById('pass').value;
      if (u && p) {
        document.getElementById('login-panel').style.display = 'none';
        document.getElementById('clock-panel').style.display = 'block';
      }
    }
    function setStatus(text) {
      document.getElementById('status').textContent = text;
    }
  </script>
</body>
</html>
```

- [ ] **Step 2: Write the failing test** — `WorkClockTray/tests/test_clock_client.py`

```python
from pathlib import Path

import pytest

from config import AppConfig
from clock_client import perform_clock, ClockResult

MOCK_SELECTORS = {
    "username": "#user",
    "password": "#pass",
    "login": "#login-btn",
    "login_confirm": "#clock-panel",
    "clock_in": "#clock-in-btn",
    "clock_out": "#clock-out-btn",
    "confirm_in": "#status:has-text('Clocked IN')",
    "confirm_out": "#status:has-text('Clocked OUT')",
}


def _mock_cfg() -> AppConfig:
    page = Path(__file__).parent / "mock_page.html"
    return AppConfig(
        url=page.as_uri(),
        username="alice",
        password="secret",
        work_duration_minutes=480,
        reminder_lead_minutes=0,
        snooze_minutes=10,
        headless=True,
    )


@pytest.mark.parametrize("action,detail_text", [("IN", "Clocked IN"), ("OUT", "Clocked OUT")])
def test_perform_clock_success(action, detail_text):
    result = perform_clock(_mock_cfg(), action, selectors=MOCK_SELECTORS)
    assert isinstance(result, ClockResult)
    assert result.success is True
    assert result.action == action


def test_perform_clock_login_failure_is_reported():
    cfg = _mock_cfg()
    cfg.username = ""  # mock page will not reveal the clock panel
    cfg.password = ""
    result = perform_clock(cfg, "IN", selectors=MOCK_SELECTORS)
    assert result.success is False
    assert "login" in result.detail.lower()
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python -m pytest tests/test_clock_client.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'clock_client'`.

- [ ] **Step 4: Write `WorkClockTray/clock_client.py`**

```python
"""Headless Playwright automation for the Softworks Clockwise ESS page.

SELECTORS below are placeholders. Run the calibration step (see README) to
capture the real page selectors and replace the CALIBRATE values.
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from config import AppConfig

logger = logging.getLogger(__name__)

# Real-page selectors. Replace every "CALIBRATE" during the calibration step.
SELECTORS = {
    "username": "CALIBRATE",       # username input
    "password": "CALIBRATE",       # password input
    "login": "CALIBRATE",          # login submit button
    "login_confirm": "CALIBRATE",  # element present only after successful login
    "clock_in": "CALIBRATE",       # clock-in button
    "clock_out": "CALIBRATE",      # clock-out button
    "confirm_in": "CALIBRATE",     # element/text confirming clock-in succeeded
    "confirm_out": "CALIBRATE",    # element/text confirming clock-out succeeded
}

_LOGIN_TIMEOUT_MS = 15000
_ACTION_TIMEOUT_MS = 15000


@dataclass
class ClockResult:
    success: bool
    action: str  # "IN" or "OUT"
    detail: str


def perform_clock(
    cfg: AppConfig,
    action: str,
    selectors: dict = SELECTORS,
    debug: bool = False,
) -> ClockResult:
    """Log in and click the clock button for `action` ('IN' or 'OUT')."""
    if action not in ("IN", "OUT"):
        raise ValueError(f"action must be 'IN' or 'OUT', got {action!r}")

    clock_sel = selectors["clock_in"] if action == "IN" else selectors["clock_out"]
    confirm_sel = selectors["confirm_in"] if action == "IN" else selectors["confirm_out"]
    headless = cfg.headless and not debug

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page()
        try:
            page.goto(cfg.url)

            # Log in.
            page.fill(selectors["username"], cfg.username)
            page.fill(selectors["password"], cfg.password)
            page.click(selectors["login"])
            try:
                page.wait_for_selector(selectors["login_confirm"], timeout=_LOGIN_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                return _fail(page, action, "Login failed: post-login element not found", debug)

            # Clock action.
            page.click(clock_sel, timeout=_ACTION_TIMEOUT_MS)
            try:
                page.wait_for_selector(confirm_sel, timeout=_ACTION_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                return _fail(page, action, f"Clock-{action} not confirmed by the page", debug)

            return ClockResult(True, action, f"Clock-{action} confirmed")
        except Exception as e:  # noqa: BLE001
            logger.exception("Unexpected error during clock-%s", action)
            return _fail(page, action, f"Unexpected error: {e}", debug)
        finally:
            browser.close()


def _fail(page, action: str, detail: str, debug: bool) -> ClockResult:
    """Build a failure result, saving a screenshot when in debug mode."""
    if debug:
        try:
            screenshots = Path("screenshots")
            screenshots.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            page.screenshot(path=str(screenshots / f"clock_{action}_{stamp}.png"))
        except Exception:  # noqa: BLE001
            logger.exception("Failed to capture debug screenshot")
    return ClockResult(False, action, detail)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_clock_client.py -v`
Expected: PASS (3 passed — two parametrized success cases + one login-failure case). Requires `playwright install chromium` from Task 1.

- [ ] **Step 6: Commit**

```bash
git add WorkClockTray/clock_client.py WorkClockTray/tests/mock_page.html WorkClockTray/tests/test_clock_client.py
git commit -m "feat: Playwright clock client with mock-page tests"
```

---

### Task 6: Tray app (pystray icon, menu wiring, status helper)

**Files:**
- Create: `WorkClockTray/tray_app.py`
- Test: `WorkClockTray/tests/test_tray_app.py`

**Interfaces:**
- Consumes: `load_config`/`AppConfig` (config), `perform_clock`/`ClockResult` (clock_client), `append_event`/`ClockEvent`/`current_state` (history), `compute_delay_seconds`/`ReminderScheduler` (reminder), `notify` (notifier).
- Produces:
  - `build_status_text(state: str, last_action_time: datetime | None) -> str` — the disabled "Status" menu label, e.g. `"Status: clocked IN since 09:00"` or `"Status: clocked OUT"`. Pure/testable.
  - `WorkClockApp` class wiring everything together with `run()`. Tray logic itself is exercised manually (Task 7).

- [ ] **Step 1: Write the failing test** — `WorkClockTray/tests/test_tray_app.py`

```python
from datetime import datetime

from tray_app import build_status_text


def test_status_text_clocked_in():
    text = build_status_text("IN", datetime(2026, 6, 22, 9, 5, 0))
    assert "IN" in text
    assert "09:05" in text


def test_status_text_clocked_out():
    text = build_status_text("OUT", None)
    assert "OUT" in text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_tray_app.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tray_app'`.

- [ ] **Step 3: Write `WorkClockTray/tray_app.py`**

```python
"""System-tray entry point for Work Clock Tray.

Tray menu: Clock In / Clock Out / Status / Settings / Quit.
Clock actions run on a worker thread so the tray stays responsive.
"""
import logging
import os
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw
import pystray

from config import load_config
from history import append_event, current_state, read_last_event, ClockEvent
from reminder import compute_delay_seconds, ReminderScheduler
from clock_client import perform_clock
from notifier import notify

APP_DIR = Path(__file__).parent
CONFIG_PATH = APP_DIR / "config.json"
HISTORY_PATH = APP_DIR / "history.csv"
LOG_PATH = APP_DIR / "workclock.log"

logging.basicConfig(
    filename=str(LOG_PATH),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("tray_app")


def build_status_text(state: str, last_action_time: datetime | None) -> str:
    """Build the disabled 'Status' menu label."""
    if state == "IN" and last_action_time is not None:
        return f"Status: clocked IN since {last_action_time.strftime('%H:%M')}"
    return "Status: clocked OUT"


def _make_icon_image() -> Image.Image:
    """Generate a simple clock-like tray icon (no external asset needed)."""
    img = Image.new("RGB", (64, 64), (33, 87, 156))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 56, 56), outline=(255, 255, 255), width=4)
    d.line((32, 32, 32, 16), fill=(255, 255, 255), width=3)  # hour hand
    d.line((32, 32, 44, 38), fill=(255, 255, 255), width=3)  # minute hand
    return img


class WorkClockApp:
    def __init__(self):
        self.cfg = load_config(CONFIG_PATH)
        self.reminder = ReminderScheduler(on_fire=self._on_reminder)
        self.icon = pystray.Icon("WorkClock", _make_icon_image(), "Work Clock")
        self.icon.menu = pystray.Menu(
            pystray.MenuItem("Clock In", self._clock_in_clicked),
            pystray.MenuItem("Clock Out", self._clock_out_clicked),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(self._status_label, None, enabled=False),
            pystray.MenuItem("Settings", self._open_settings),
            pystray.MenuItem("Quit", self._quit),
        )

    # ----- menu callbacks -----
    def _status_label(self, _item) -> str:
        last = read_last_event(HISTORY_PATH)
        state = current_state(HISTORY_PATH)
        return build_status_text(state, last.timestamp if last else None)

    def _clock_in_clicked(self, _icon, _item):
        threading.Thread(target=self._do_clock, args=("IN",), daemon=True).start()

    def _clock_out_clicked(self, _icon, _item):
        threading.Thread(target=self._do_clock, args=("OUT",), daemon=True).start()

    def _do_clock(self, action: str):
        self.cfg = load_config(CONFIG_PATH)  # pick up edits
        result = perform_clock(self.cfg, action)
        if not result.success:
            notify("Work Clock", f"Clock-{action} failed: {result.detail}")
            logger.error("Clock-%s failed: %s", action, result.detail)
            return

        now = datetime.now()
        append_event(HISTORY_PATH, ClockEvent(now, action, "success"))
        notify("Work Clock", f"Clocked {action} at {now.strftime('%H:%M')}")
        logger.info("Clock-%s success at %s", action, now.isoformat())

        if action == "IN":
            self._schedule_reminder(now)
        else:
            self.reminder.cancel()

    def _schedule_reminder(self, clock_in: datetime):
        delay = compute_delay_seconds(
            clock_in, datetime.now(),
            self.cfg.work_duration_minutes, self.cfg.reminder_lead_minutes,
        )
        self.reminder.schedule(delay)
        logger.info("Reminder scheduled in %.0f seconds", max(0, delay))

    def _on_reminder(self):
        hours = self.cfg.work_duration_minutes // 60
        notify(
            "Work Clock",
            f"Time to clock out (worked {hours}h)",
            buttons=[f"Snooze {self.cfg.snooze_minutes}m"],
            on_click=self._snooze,
        )

    def _snooze(self, *_args):
        self.reminder.schedule(self.cfg.snooze_minutes * 60)
        logger.info("Reminder snoozed for %d minutes", self.cfg.snooze_minutes)

    def _open_settings(self, _icon, _item):
        if sys.platform.startswith("win"):
            os.startfile(str(CONFIG_PATH))  # noqa: S606
        else:
            subprocess.run(["xdg-open", str(CONFIG_PATH)], check=False)

    def _restore_reminder_on_start(self):
        """If still clocked in from a previous session, restore the reminder."""
        last = read_last_event(HISTORY_PATH)
        if last and current_state(HISTORY_PATH) == "IN":
            self._schedule_reminder(last.timestamp)

    def _quit(self, _icon, _item):
        self.reminder.cancel()
        self.icon.stop()

    def run(self):
        self._restore_reminder_on_start()
        self.icon.run()


def main():
    WorkClockApp().run()


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_tray_app.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Run the full suite**

Run: `python -m pytest -v`
Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add WorkClockTray/tray_app.py WorkClockTray/tests/test_tray_app.py
git commit -m "feat: tray app wiring and status label"
```

---

### Task 7: Calibration, README, manual end-to-end

**Files:**
- Modify: `WorkClockTray/clock_client.py` (replace the `SELECTORS` placeholder values)
- Create: `WorkClockTray/README.md`

**Interfaces:**
- Consumes: everything above.
- Produces: working selectors for the real page and user-facing docs. No new code interfaces.

- [ ] **Step 1: Record the real page interaction with Playwright codegen**

Run from `WorkClockTray/` (this opens a real browser; the user performs the actions):
```bash
python -m playwright codegen "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm"
```
With the user driving: type the username, type the password, click login, then locate (but the user decides whether to actually click) the Clock In and Clock Out controls. Read the generated selectors from the codegen inspector window.

- [ ] **Step 2: Fill in `SELECTORS` in `clock_client.py`**

Replace every `"CALIBRATE"` value in the `SELECTORS` dict with the real selectors captured in Step 1. Each entry must be a valid Playwright selector. Example shape (values illustrative — use the captured ones):
```python
SELECTORS = {
    "username": "#txtUserName",
    "password": "#txtPassword",
    "login": "#btnLogin",
    "login_confirm": "#clockingButtons",
    "clock_in": "#btnClockIn",
    "clock_out": "#btnClockOut",
    "confirm_in": "text=Clocked In",
    "confirm_out": "text=Clocked Out",
}
```
If any control is missing a stable id/text, prefer a `get_by_role`/`text=` selector over a brittle nth-child path.

- [ ] **Step 3: Populate `config.json` and run a real debug clock-in**

Put the real `username`/`password` into `WorkClockTray/config.json` (created on first run; never commit it). Then run a single visible debug action from a tiny throwaway snippet:
```bash
python -c "from config import load_config; from clock_client import perform_clock; from pathlib import Path; print(perform_clock(load_config(Path('config.json')), 'IN', debug=True))"
```
Expected: a browser opens, logs in, clocks in, and prints `ClockResult(success=True, action='IN', ...)`. On failure, check `screenshots/` for the captured page and adjust selectors. **Clock back out afterwards** if this registered a real entry.

- [ ] **Step 4: Launch the tray app and verify the menu end-to-end**

Run: `python tray_app.py`
Verify: tray icon appears; "Clock In" produces a success toast and a new `history.csv` row; "Status" shows "clocked IN since HH:MM"; "Settings" opens `config.json`; "Quit" exits. For a fast reminder check, temporarily set `work_duration_minutes` to `1` in `config.json`, clock in, and confirm the reminder toast fires ~1 minute later, then restore the value.

- [ ] **Step 5: Write `WorkClockTray/README.md`**

````markdown
# Work Clock Tray

Windows tray app that clocks you in/out on the Softworks Clockwise ESS page,
keeps a local history, and reminds you to clock out.

## Setup

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1        # PowerShell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## Configure

On first run a `config.json` is created. Edit it (or use the tray "Settings"
item) and set your `username` and `password`.

> Credentials are stored in plain text in `config.json` (git-ignored). Anyone
> with read access to the file can read your password.

| Key | Meaning | Default |
|-----|---------|---------|
| `url` | Softworks ESS URL | (preset) |
| `username` / `password` | Your login | empty |
| `work_duration_minutes` | Work day length | 480 |
| `reminder_lead_minutes` | Fire reminder this many minutes early | 0 |
| `snooze_minutes` | Snooze length | 10 |
| `headless` | Hide the browser | true |

## Run

```bash
python tray_app.py
```

Tray menu: **Clock In**, **Clock Out**, **Status**, **Settings**, **Quit**.

## Calibration

Selectors for the real page live in `clock_client.py` (`SELECTORS`). If the page
changes, recapture them:

```bash
python -m playwright codegen "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm"
```

Debug a single action with a visible browser (saves a screenshot on failure):

```bash
python -c "from config import load_config; from clock_client import perform_clock; from pathlib import Path; print(perform_clock(load_config(Path('config.json')), 'IN', debug=True))"
```

## Tests

```bash
python -m pytest -v
```
````

- [ ] **Step 6: Commit**

```bash
git add WorkClockTray/clock_client.py WorkClockTray/README.md
git commit -m "feat: calibrate real-page selectors and add README"
```

---

## Self-Review Notes

- **Spec coverage:** fully automated headless clock-in/out (Task 5), plain config file (Task 1), local CSV history (Task 2), duration-based reminder with lead time + snooze (Tasks 3, 6), reminder restore on restart (Task 6 `_restore_reminder_on_start`), tray menu with all items (Task 6), error handling + debug screenshots + error log (Tasks 5, 6), calibration via codegen (Task 7), testing strategy (Tasks 1–6), repo layout & .gitignore (Task 1). All spec sections map to a task.
- **Type consistency:** `AppConfig`, `ClockEvent`, `ClockResult`, `ReminderScheduler`, `perform_clock`, `compute_delay_seconds`, `current_state`, `read_last_event`, `notify`, `build_status_text` are used with the same signatures across tasks.
- **Placeholders:** the only intentional placeholder is `SELECTORS = "CALIBRATE"`, resolved in Task 7 (it cannot be known until the real page is inspected) — this is documented, not a plan gap.
