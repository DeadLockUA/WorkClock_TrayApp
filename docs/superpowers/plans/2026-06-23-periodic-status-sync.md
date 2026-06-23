# Periodic Status Sync Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Periodically (and on startup) log into the Softworks page headlessly, read the real Time Tracking tile (colour = state, text = clock-in time), and reconcile the tray Status label, clock-out reminder, and local history with the real state.

**Architecture:** Add a read-only `read_status` to the existing Playwright `clock_client` (reusing the settled colour read), a pure `status_sync.reconcile` that turns (local vs real state) into a decision, and a repeating poller in `tray_app` that applies that decision under the existing busy lock. A config knob `status_refresh_minutes` controls cadence (0 disables).

**Tech Stack:** Python 3.12, Playwright (Chromium), pystray, pytest. Existing project under `WorkClockTray/`.

## Global Constraints

- Python 3.12.x. Comments/docstrings/errors in English.
- Action/state values are the literal strings `"IN"` and `"OUT"`.
- `status_refresh_minutes`: default `60`; `0` disables the periodic poll.
- The periodic poll is **read-only** — it never clicks the toggle.
- The poll must run under the existing `self._busy` lock (non-blocking acquire; skip the tick if busy) so two headless browser sessions never overlap.
- Run commands from `WorkClockTray/` using the venv: `.venv/Scripts/python.exe -m pytest ...`.
- Commit only source/test files. Never commit `config.json`, `.venv/`, `history.csv`, `*.log`, `screenshots/` — verify with `git status` before committing.

## File Structure

```
WorkClockTray/
  config.py           # + status_refresh_minutes field/default        (Task 1)
  clock_client.py     # + _login, parse_tile_time, read_status, ClockStatus (Task 2)
  status_sync.py      # NEW: SyncDecision + reconcile (pure)            (Task 3)
  tray_app.py         # + poller, startup poll, cached-status label     (Task 4)
  README.md           # + status_refresh_minutes row                   (Task 4)
  tests/
    mock_page.html        # tile already carries a time; reused         (Task 2)
    test_clock_client.py  # + parse_tile_time + read_status tests       (Task 2)
    test_status_sync.py   # NEW                                          (Task 3)
    test_tray_app.py      # + status_text_from_status tests             (Task 4)
```

---

### Task 1: Add `status_refresh_minutes` config

**Files:**
- Modify: `WorkClockTray/config.py`
- Test: `WorkClockTray/tests/test_config.py`

**Interfaces:**
- Consumes: existing `AppConfig`, `DEFAULT_CONFIG`, `load_config`.
- Produces: `AppConfig.status_refresh_minutes: int` (default `60`), present in `DEFAULT_CONFIG`.

- [ ] **Step 1: Write the failing test** — append to `WorkClockTray/tests/test_config.py`

```python
def test_status_refresh_minutes_default(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)
    assert cfg.status_refresh_minutes == 60
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_config.py::test_status_refresh_minutes_default -v`
Expected: FAIL — `AppConfig` has no field `status_refresh_minutes` (TypeError on construction) or AttributeError.

- [ ] **Step 3: Add the field and default** — in `WorkClockTray/config.py`

In `DEFAULT_CONFIG`, add the key (place it after `"snooze_minutes": 10,`):
```python
    "status_refresh_minutes": 60,
```
In the `AppConfig` dataclass, add the field (after `snooze_minutes: int`):
```python
    status_refresh_minutes: int
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/Scripts/python.exe -m pytest tests/test_config.py -v`
Expected: PASS (all config tests, including the new one).

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/config.py WorkClockTray/tests/test_config.py
git commit -m "feat: add status_refresh_minutes config (default 60, 0 disables)"
```

---

### Task 2: `read_status` + `_login` refactor + `parse_tile_time`

**Files:**
- Modify: `WorkClockTray/clock_client.py`
- Test: `WorkClockTray/tests/test_clock_client.py`

**Interfaces:**
- Consumes: `AppConfig`; existing `SELECTORS`, `classify_color`, `_read_state_settled`, `_fail`, `_LOGIN_TIMEOUT_MS`, `ClockResult`, `perform_clock`.
- Produces:
  - `_login(page, selectors: dict, cfg: AppConfig) -> bool` — goto + fill + click Sign In + wait for the Time Tracking button; True on success.
  - `parse_tile_time(text: str, now: datetime) -> datetime | None` — extract `H:MM` from tile text → `now`'s date at that time; None if absent/invalid.
  - `ClockStatus` dataclass: `success: bool`, `state: str | None`, `clock_in_time: datetime | None`, `detail: str`.
  - `read_status(cfg: AppConfig, selectors: dict = SELECTORS, debug: bool = False) -> ClockStatus` — read-only state read.

- [ ] **Step 1: Write failing tests** — append to `WorkClockTray/tests/test_clock_client.py`

```python
from datetime import datetime
from clock_client import parse_tile_time, read_status, ClockStatus


@pytest.mark.parametrize("text,expected", [
    ("Time Tracking\n8:00", (8, 0)),
    ("Time Tracking 16:42", (16, 42)),
    ("Time Tracking", None),
    ("no digits here", None),
    ("Time Tracking 99:99", None),  # invalid clock value
])
def test_parse_tile_time(text, expected):
    now = datetime(2026, 6, 23, 12, 30, 0)
    result = parse_tile_time(text, now)
    if expected is None:
        assert result is None
    else:
        h, m = expected
        assert result == datetime(2026, 6, 23, h, m, 0)


def test_read_status_in_returns_state_and_time():
    status = read_status(_mock_cfg("in"), selectors=MOCK_SELECTORS)
    assert isinstance(status, ClockStatus)
    assert status.success is True
    assert status.state == "IN"
    assert status.clock_in_time is not None
    assert (status.clock_in_time.hour, status.clock_in_time.minute) == (16, 23)


def test_read_status_out_has_no_clock_in_time():
    status = read_status(_mock_cfg("out"), selectors=MOCK_SELECTORS)
    assert status.success is True
    assert status.state == "OUT"
    assert status.clock_in_time is None


def test_read_status_login_failure():
    cfg = _mock_cfg("out")
    cfg.username = ""
    cfg.password = ""
    status = read_status(cfg, selectors=MOCK_SELECTORS)
    assert status.success is False
    assert status.state is None
```

(Note: the mock button text is `Time Tracking 16:23` — see `tests/mock_page.html` — so the IN case parses to 16:23. No mock-page change is needed.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/python.exe -m pytest tests/test_clock_client.py -k "parse_tile_time or read_status" -v`
Expected: FAIL — `parse_tile_time`/`read_status`/`ClockStatus` not defined (ImportError).

- [ ] **Step 3: Add `ClockStatus`, `parse_tile_time`, `_login`, `read_status`; refactor `perform_clock`** — in `WorkClockTray/clock_client.py`

Add `ClockStatus` next to `ClockResult`:
```python
@dataclass
class ClockStatus:
    success: bool
    state: str | None           # "IN" | "OUT" | None
    clock_in_time: datetime | None
    detail: str
```

Add the pure time parser (near `classify_color`):
```python
def parse_tile_time(text: str, now: datetime) -> datetime | None:
    """Extract an H:MM time from the tile text and return today's date at that time."""
    match = re.search(r"(\d{1,2}):(\d{2})", text or "")
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)
```

Add the shared login helper:
```python
def _login(page, selectors: dict, cfg: AppConfig) -> bool:
    """Log in and wait for the Time Tracking button. True on success."""
    page.goto(cfg.url)
    page.fill(selectors["username"], cfg.username)
    page.fill(selectors["password"], cfg.password)
    page.click(selectors["login"])
    try:
        page.wait_for_selector(selectors["time_tracking_button"], timeout=_LOGIN_TIMEOUT_MS)
        return True
    except PlaywrightTimeoutError:
        return False
```

Refactor the login block inside `perform_clock` to use it. Replace:
```python
            page.goto(cfg.url)

            # Log in (the ESS URL redirects to the IdentityServer sign-in page).
            page.fill(selectors["username"], cfg.username)
            page.fill(selectors["password"], cfg.password)
            page.click(selectors["login"])
            try:
                page.wait_for_selector(
                    selectors["time_tracking_button"], timeout=_LOGIN_TIMEOUT_MS
                )
            except PlaywrightTimeoutError:
                return _fail(page, action, "Login failed: Time Tracking button not found", debug)
```
with:
```python
            # Log in (the ESS URL redirects to the IdentityServer sign-in page).
            if not _login(page, selectors, cfg):
                return _fail(page, action, "Login failed: Time Tracking button not found", debug)
```

Add the read-only status reader:
```python
def read_status(
    cfg: AppConfig,
    selectors: dict = SELECTORS,
    debug: bool = False,
) -> ClockStatus:
    """Log in and read the current clock state and clock-in time. Never clicks."""
    headless = cfg.headless and not debug
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = None
        try:
            page = browser.new_page()
            if not _login(page, selectors, cfg):
                return ClockStatus(False, None, None, "Login failed")

            state = _read_state_settled(page, selectors["time_tracking_button"])
            if state is None:
                return ClockStatus(False, None, None, "Could not read clock state from colour")

            text = page.locator(selectors["time_tracking_button"]).first.inner_text()
            clock_in = parse_tile_time(text, datetime.now()) if state == "IN" else None
            return ClockStatus(True, state, clock_in, f"Clocked {'in' if state == 'IN' else 'out'}")
        except Exception as e:  # noqa: BLE001
            logger.exception("read_status failed")
            return ClockStatus(False, None, None, f"Error: {e}")
        finally:
            browser.close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/Scripts/python.exe -m pytest tests/test_clock_client.py -v`
Expected: PASS — the new `parse_tile_time`/`read_status` tests AND all pre-existing `perform_clock`/`classify_color` tests still green (the `_login` refactor must not regress them).

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/clock_client.py WorkClockTray/tests/test_clock_client.py
git commit -m "feat: add read-only read_status, parse_tile_time, shared _login"
```

---

### Task 3: `status_sync.reconcile` (pure)

**Files:**
- Create: `WorkClockTray/status_sync.py`
- Test: `WorkClockTray/tests/test_status_sync.py`

**Interfaces:**
- Consumes: `history.ClockEvent`.
- Produces:
  - `SyncDecision` dataclass: `append_event: ClockEvent | None`, `schedule_reminder_from: datetime | None`, `cancel_reminder: bool`.
  - `reconcile(local_state: str, real_state: str | None, real_clock_in: datetime | None, now: datetime) -> SyncDecision`.

- [ ] **Step 1: Write the failing test** — `WorkClockTray/tests/test_status_sync.py`

```python
from datetime import datetime

from status_sync import reconcile, SyncDecision

NOW = datetime(2026, 6, 23, 12, 0, 0)
CLOCK_IN = datetime(2026, 6, 23, 8, 0, 0)


def test_out_to_in_appends_in_and_schedules():
    d = reconcile("OUT", "IN", CLOCK_IN, NOW)
    assert d.append_event is not None
    assert d.append_event.action == "IN"
    assert d.append_event.timestamp == CLOCK_IN
    assert d.schedule_reminder_from == CLOCK_IN
    assert d.cancel_reminder is False


def test_in_to_out_appends_out_and_cancels():
    d = reconcile("IN", "OUT", None, NOW)
    assert d.append_event is not None
    assert d.append_event.action == "OUT"
    assert d.append_event.timestamp == NOW
    assert d.cancel_reminder is True
    assert d.schedule_reminder_from is None


def test_unchanged_in_keeps_reminder_aligned_no_append():
    d = reconcile("IN", "IN", CLOCK_IN, NOW)
    assert d.append_event is None
    assert d.schedule_reminder_from == CLOCK_IN  # re-aligned each poll
    assert d.cancel_reminder is False


def test_unchanged_out_no_append_cancels():
    d = reconcile("OUT", "OUT", None, NOW)
    assert d.append_event is None
    assert d.cancel_reminder is True
    assert d.schedule_reminder_from is None


def test_in_without_clock_in_time_uses_now():
    d = reconcile("OUT", "IN", None, NOW)
    assert d.append_event.timestamp == NOW
    assert d.schedule_reminder_from == NOW


def test_unreadable_state_is_noop():
    d = reconcile("IN", None, None, NOW)
    assert d == SyncDecision(None, None, False)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_status_sync.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'status_sync'`.

- [ ] **Step 3: Write `WorkClockTray/status_sync.py`**

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python.exe -m pytest tests/test_status_sync.py -v`
Expected: PASS (6 passed).

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/status_sync.py WorkClockTray/tests/test_status_sync.py
git commit -m "feat: pure reconcile() for status/reminder/history sync"
```

---

### Task 4: Tray poller, startup poll, cached-status label, README

**Files:**
- Modify: `WorkClockTray/tray_app.py`
- Modify: `WorkClockTray/README.md`
- Test: `WorkClockTray/tests/test_tray_app.py`

**Interfaces:**
- Consumes: `read_status`/`ClockStatus` (clock_client), `reconcile` (status_sync), `append_event`/`current_state`/`read_last_event` (history), `compute_delay_seconds`/`ReminderScheduler` (reminder), `load_config` (config), `notify` (notifier), existing `build_status_text`, existing `self._busy` lock and `self._schedule_reminder`.
- Produces: `status_text_from_status(status: ClockStatus | None) -> str | None` (pure helper); a repeating status poll wired into `WorkClockApp`.

- [ ] **Step 1: Write the failing test** — append to `WorkClockTray/tests/test_tray_app.py`

```python
from datetime import datetime
from types import SimpleNamespace

from tray_app import status_text_from_status


def _status(success, state, clock_in_time):
    return SimpleNamespace(success=success, state=state, clock_in_time=clock_in_time)


def test_status_text_from_status_in():
    s = _status(True, "IN", datetime(2026, 6, 23, 8, 0, 0))
    assert status_text_from_status(s) == "Status: clocked IN since 08:00"


def test_status_text_from_status_in_unknown_time():
    s = _status(True, "IN", None)
    assert status_text_from_status(s) == "Status: clocked IN since ?"


def test_status_text_from_status_out():
    s = _status(True, "OUT", None)
    assert status_text_from_status(s) == "Status: clocked OUT"


def test_status_text_from_status_none_when_unusable():
    assert status_text_from_status(None) is None
    assert status_text_from_status(_status(False, None, None)) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_tray_app.py -k status_text_from_status -v`
Expected: FAIL — `status_text_from_status` not defined (ImportError).

- [ ] **Step 3: Add the pure helper** — in `WorkClockTray/tray_app.py`, after `build_status_text`

```python
def status_text_from_status(status) -> str | None:
    """Build the Status label from a ClockStatus, or None if it can't provide one."""
    if status and status.success and status.state:
        if status.state == "IN":
            t = status.clock_in_time.strftime("%H:%M") if status.clock_in_time else "?"
            return f"Status: clocked IN since {t}"
        return "Status: clocked OUT"
    return None
```

- [ ] **Step 4: Wire imports, poller, startup poll, label, and quit** — in `WorkClockTray/tray_app.py`

Update imports:
```python
from clock_client import perform_clock, read_status
from status_sync import reconcile
```

In `WorkClockApp.__init__`, after `self._busy = threading.Lock()`, add:
```python
        self._last_status = None       # latest successful ClockStatus
        self._status_timer = None      # repeating poll timer
```

Replace `_status_label` so it prefers the cached poll result:
```python
    def _status_label(self, _item) -> str:
        text = status_text_from_status(self._last_status)
        if text is not None:
            return text
        last = read_last_event(HISTORY_PATH)
        state = current_state(HISTORY_PATH)
        return build_status_text(state, last.timestamp if last else None)
```

Add the poll and repeating-timer methods (e.g. after `_snooze`):
```python
    def _poll_status(self) -> bool:
        """Read the real page state and reconcile history/reminder/label.

        Returns True if a status was read successfully. Skips (returns False) if
        a clock action or another poll is already running.
        """
        if not self._busy.acquire(blocking=False):
            return False
        try:
            self.cfg = load_config(CONFIG_PATH)
            status = read_status(self.cfg)
            if not status.success:
                logger.warning("Status poll failed: %s", status.detail)
                return False
            self._last_status = status
            decision = reconcile(
                current_state(HISTORY_PATH), status.state,
                status.clock_in_time, datetime.now(),
            )
            if decision.append_event is not None:
                append_event(HISTORY_PATH, decision.append_event)
                logger.info(
                    "Status sync appended %s at %s",
                    decision.append_event.action,
                    decision.append_event.timestamp.isoformat(),
                )
            if decision.cancel_reminder:
                self.reminder.cancel()
            elif decision.schedule_reminder_from is not None:
                self._schedule_reminder(decision.schedule_reminder_from)
            return True
        except Exception:  # noqa: BLE001
            logger.exception("Status poll error")
            return False
        finally:
            self._busy.release()

    def _schedule_status_poll(self):
        """Arm the next status poll if the feature is enabled."""
        minutes = self.cfg.status_refresh_minutes
        if not minutes or minutes <= 0:
            return
        self._status_timer = threading.Timer(minutes * 60, self._status_poll_tick)
        self._status_timer.daemon = True
        self._status_timer.start()

    def _status_poll_tick(self):
        self._poll_status()
        self._schedule_status_poll()  # re-arm (picks up an edited interval)
```

Replace `run` so it polls immediately, falls back to history if the poll failed, then arms the timer:
```python
    def run(self):
        if not self._poll_status():
            self._restore_reminder_on_start()  # fallback when the page is unreachable
        self._schedule_status_poll()
        self.icon.run()
```

Update `_quit` to cancel the status timer too:
```python
    def _quit(self, _icon, _item):
        self.reminder.cancel()
        if self._status_timer is not None:
            self._status_timer.cancel()
        self.icon.stop()
```

In `_do_clock`, after a successful manual clock (right after the `notify("Work Clock", f"Clocked {action} ...")` line), cache the status so the label updates immediately:
```python
            self._last_status = ClockStatus(True, action, now if action == "IN" else None, "manual")
```
and add `ClockStatus` to the import: `from clock_client import perform_clock, read_status, ClockStatus`.

- [ ] **Step 5: Run the full suite**

Run: `.venv/Scripts/python.exe -m pytest -v`
Expected: PASS — all tests, including the new `status_text_from_status` tests. Output pristine.

- [ ] **Step 6: Update the README** — in `WorkClockTray/README.md`

Add a row to the config table (after the `snooze_minutes` row):
```markdown
| `status_refresh_minutes` | How often to check real status (0 = off) | 60 |
```
Add a short section after the "Run" section:
```markdown
## Automatic status sync

Every `status_refresh_minutes` (and once at startup) the app logs in headlessly,
reads the Time Tracking tile (green = in, red = out, plus your clock-in time),
and updates the Status label, the clock-out reminder, and local history to match
the real page — so it stays correct even if you clock in/out on the website.
Set `status_refresh_minutes` to `0` to turn this off.
```

- [ ] **Step 7: Commit**

```bash
git add WorkClockTray/tray_app.py WorkClockTray/README.md WorkClockTray/tests/test_tray_app.py
git commit -m "feat: periodic + startup status sync in tray app"
```

---

## Self-Review Notes

- **Spec coverage:** config knob default 60 / 0-disables (Task 1); `read_status` read-only + settled colour + tile-time parse (Task 2); `_login` DRY refactor (Task 2); pure `reconcile` for status+reminder+history (Task 3); repeating poll under busy lock, immediate startup poll superseding history-only restore with a fallback, cached-status label, quit cleanup, README (Task 4); error handling = log + keep last status + no toast (Task 4 `_poll_status`). All spec sections map to a task.
- **Type consistency:** `ClockStatus(success, state, clock_in_time, detail)`, `SyncDecision(append_event, schedule_reminder_from, cancel_reminder)`, `reconcile(local_state, real_state, real_clock_in, now)`, `read_status(cfg, selectors, debug)`, `parse_tile_time(text, now)`, `status_text_from_status(status)` are used identically across tasks.
- **Placeholders:** none — every code step is complete.
- **Note:** Task 4's poll/timer/quit wiring is integration code exercised manually (like the original tray wiring); only the pure `status_text_from_status` is unit-tested here, consistent with the existing project's testing boundary.
