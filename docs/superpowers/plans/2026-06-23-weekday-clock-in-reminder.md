# Weekday Clock-In Reminder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** On startup, if it's a weekday and the user is confirmed clocked out with no clock-in recorded today, show a "Don't forget to clock in" toast with a Clock In button.

**Architecture:** A new config flag plus two small pure functions (`history.clocked_in_today`, `status_sync.should_remind_clock_in`) hold all the decision logic and are unit-tested; `tray_app.run()` calls them after the startup poll and fires the existing `notify` with a Clock In button wired to the toggle.

**Tech Stack:** Python 3.12, pystray, pytest. Existing project under `WorkClockTray/`.

## Global Constraints

- Python 3.12.x. Comments/docstrings/errors in English. State/action values literal `"IN"`/`"OUT"`.
- Working day = `now.weekday() < 5` (Mon–Fri).
- Reminder fires only if: `clock_in_reminder` enabled AND weekday AND startup poll succeeded with state `"OUT"` AND no `IN` event dated today.
- Reminder logic must never stop the tray from starting (wrap the tray call defensively); `notify` already never raises.
- Run commands from `WorkClockTray/` using the venv: `.venv/Scripts/python.exe -m pytest ...`.
- Commit only source/test/README files. Never commit `config.json`, `.venv/`, `history.csv`, `*.log`, `screenshots/` — verify `git status` before committing.

## File Structure

```
WorkClockTray/
  config.py           # + clock_in_reminder field/default (true)          (Task 1)
  history.py          # + clocked_in_today(path, now)                       (Task 1)
  status_sync.py      # + should_remind_clock_in(...) (pure)                (Task 1)
  tests/test_config.py        # + clock_in_reminder default test            (Task 1)
  tests/test_history.py       # + clocked_in_today tests                     (Task 1)
  tests/test_status_sync.py   # + should_remind_clock_in tests              (Task 1)
  tests/test_clock_client.py  # _mock_cfg gains clock_in_reminder=True       (Task 1)
  tray_app.py         # _maybe_remind_clock_in + _clock_in_from_toast + run() (Task 2)
```

---

### Task 1: Config flag + decision logic (pure)

**Files:**
- Modify: `WorkClockTray/config.py`
- Modify: `WorkClockTray/history.py`
- Modify: `WorkClockTray/status_sync.py`
- Modify: `WorkClockTray/tests/test_config.py`, `tests/test_history.py`, `tests/test_status_sync.py`, `tests/test_clock_client.py`

**Interfaces:**
- Consumes: existing `AppConfig`, `DEFAULT_CONFIG`, `load_config`; `history` `_HEADER`/`ClockEvent`/`append_event`/`read_last_event` patterns.
- Produces:
  - `AppConfig.clock_in_reminder: bool` (default `True`).
  - `history.clocked_in_today(path: Path, now: datetime) -> bool` — True iff some `IN` row has `timestamp.date() == now.date()`.
  - `status_sync.should_remind_clock_in(enabled: bool, now: datetime, poll_state: str | None, already_clocked_in_today: bool) -> bool`.

- [ ] **Step 1: Write the failing config test** — append to `WorkClockTray/tests/test_config.py`

```python
def test_clock_in_reminder_default(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)
    assert cfg.clock_in_reminder is True
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_config.py::test_clock_in_reminder_default -v`
Expected: FAIL — `AppConfig` has no `clock_in_reminder` (TypeError/AttributeError).

- [ ] **Step 3: Add the config field/default** — in `WorkClockTray/config.py`

In `DEFAULT_CONFIG`, add after `"status_refresh_minutes": 60,`:
```python
    "clock_in_reminder": True,
```
In the `AppConfig` dataclass, add after `status_refresh_minutes: int`:
```python
    clock_in_reminder: bool
```

- [ ] **Step 4: Fix the direct AppConfig constructor in tests** — in `WorkClockTray/tests/test_clock_client.py`

`_mock_cfg` constructs `AppConfig(...)` with explicit keyword args; add the new required field. In the `return AppConfig(` block, add (after the `headless=True,` line, or anywhere in the kwargs):
```python
        clock_in_reminder=True,
```

- [ ] **Step 5: Write the failing `clocked_in_today` tests** — append to `WorkClockTray/tests/test_history.py`

```python
def test_clocked_in_today_true_when_in_today(tmp_path):
    path = tmp_path / "history.csv"
    now = datetime(2026, 6, 23, 9, 0, 0)
    append_event(path, ClockEvent(datetime(2026, 6, 23, 8, 0, 0), "IN", "success"))
    assert clocked_in_today(path, now) is True


def test_clocked_in_today_false_when_in_was_yesterday(tmp_path):
    path = tmp_path / "history.csv"
    now = datetime(2026, 6, 23, 9, 0, 0)
    append_event(path, ClockEvent(datetime(2026, 6, 22, 8, 0, 0), "IN", "success"))
    assert clocked_in_today(path, now) is False


def test_clocked_in_today_false_when_only_out_today(tmp_path):
    path = tmp_path / "history.csv"
    now = datetime(2026, 6, 23, 18, 0, 0)
    append_event(path, ClockEvent(datetime(2026, 6, 23, 17, 0, 0), "OUT", "success"))
    assert clocked_in_today(path, now) is False


def test_clocked_in_today_false_when_no_history(tmp_path):
    path = tmp_path / "history.csv"
    assert clocked_in_today(path, datetime(2026, 6, 23, 9, 0, 0)) is False
```

Also update the import at the top of `tests/test_history.py` to include `clocked_in_today`:
```python
from history import ClockEvent, append_event, read_last_event, current_state, clocked_in_today
```

- [ ] **Step 6: Run them to verify they fail**

Run: `.venv/Scripts/python.exe -m pytest tests/test_history.py -k clocked_in_today -v`
Expected: FAIL — `cannot import name 'clocked_in_today'`.

- [ ] **Step 7: Implement `clocked_in_today`** — append to `WorkClockTray/history.py`

```python
def clocked_in_today(path: Path, now: datetime) -> bool:
    """True if there is a successful IN event dated the same day as `now`."""
    path = Path(path)
    if not path.exists():
        return False
    with path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    for row in rows:
        if not row or row == _HEADER:
            continue
        ts, action, status = row
        if action == "IN" and status == "success" and datetime.fromisoformat(ts).date() == now.date():
            return True
    return False
```

- [ ] **Step 8: Write the failing `should_remind_clock_in` tests** — append to `WorkClockTray/tests/test_status_sync.py`

```python
from status_sync import should_remind_clock_in

WEEKDAY = datetime(2026, 6, 23, 9, 0, 0)   # Tuesday
WEEKEND = datetime(2026, 6, 21, 9, 0, 0)   # Sunday


def test_remind_when_weekday_out_not_worked_enabled():
    assert should_remind_clock_in(True, WEEKDAY, "OUT", False) is True


def test_no_remind_on_weekend():
    assert should_remind_clock_in(True, WEEKEND, "OUT", False) is False


def test_no_remind_when_already_in():
    assert should_remind_clock_in(True, WEEKDAY, "IN", False) is False


def test_no_remind_when_state_unknown():
    assert should_remind_clock_in(True, WEEKDAY, None, False) is False


def test_no_remind_when_already_worked_today():
    assert should_remind_clock_in(True, WEEKDAY, "OUT", True) is False


def test_no_remind_when_disabled():
    assert should_remind_clock_in(False, WEEKDAY, "OUT", False) is False
```

- [ ] **Step 9: Run them to verify they fail**

Run: `.venv/Scripts/python.exe -m pytest tests/test_status_sync.py -k should_remind -v`
Expected: FAIL — `cannot import name 'should_remind_clock_in'`.

- [ ] **Step 10: Implement `should_remind_clock_in`** — append to `WorkClockTray/status_sync.py`

```python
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
```

- [ ] **Step 11: Run the full suite**

Run: `.venv/Scripts/python.exe -m pytest -v`
Expected: PASS — all tests including the new config/history/status_sync tests, and the existing `clock_client` tests (now that `_mock_cfg` has `clock_in_reminder`). Output pristine.

- [ ] **Step 12: Commit**

```bash
git add WorkClockTray/config.py WorkClockTray/history.py WorkClockTray/status_sync.py WorkClockTray/tests/test_config.py WorkClockTray/tests/test_history.py WorkClockTray/tests/test_status_sync.py WorkClockTray/tests/test_clock_client.py
git commit -m "feat: clock-in reminder decision logic + config flag"
```

---

### Task 2: Wire the reminder into the tray startup

**Files:**
- Modify: `WorkClockTray/tray_app.py`

**Interfaces:**
- Consumes: `should_remind_clock_in` (status_sync), `clocked_in_today` (history), `notify` (notifier), existing `self._last_status`, `self.cfg`, `self._do_toggle`, `_poll_status`, `_restore_reminder_on_start`, `_schedule_status_poll`, `HISTORY_PATH`, `CONFIG_PATH`.
- Produces: `_maybe_remind_clock_in()` and `_clock_in_from_toast(*_args)` on `WorkClockApp`; a call to `_maybe_remind_clock_in()` in `run()`.

- [ ] **Step 1: Update imports** — in `WorkClockTray/tray_app.py`

Change the history import to add `clocked_in_today`:
```python
from history import append_event, current_state, read_last_event, ClockEvent, clocked_in_today
```
Change the status_sync import to add `should_remind_clock_in`:
```python
from status_sync import reconcile, should_remind_clock_in
```

- [ ] **Step 2: Add the toast button handler and the reminder check** — in `WorkClockTray/tray_app.py`, after `_status_poll_tick` (or any method inside `WorkClockApp`)

```python
    def _clock_in_from_toast(self, *_args):
        """Clock In button on the startup reminder toast → run the toggle."""
        threading.Thread(target=self._do_toggle, daemon=True).start()

    def _maybe_remind_clock_in(self):
        """On a weekday, if confirmed clocked out and not yet clocked in today, nudge."""
        try:
            state = self._last_status.state if (self._last_status and self._last_status.success) else None
            if should_remind_clock_in(
                self.cfg.clock_in_reminder,
                datetime.now(),
                state,
                clocked_in_today(HISTORY_PATH, datetime.now()),
            ):
                notify(
                    "Work Clock",
                    "Don't forget to clock in",
                    buttons=["Clock In"],
                    on_click=self._clock_in_from_toast,
                )
                logger.info("Clock-in reminder shown")
        except Exception:  # noqa: BLE001
            logger.exception("Clock-in reminder check failed")
```

- [ ] **Step 3: Call it in `run()` after the startup poll** — in `WorkClockTray/tray_app.py`

Change `run` from:
```python
    def run(self):
        if not self._poll_status():
            self._restore_reminder_on_start()  # fallback when the page is unreachable
        self._schedule_status_poll()
        self.icon.run()
```
to:
```python
    def run(self):
        if not self._poll_status():
            self._restore_reminder_on_start()  # fallback when the page is unreachable
        self._maybe_remind_clock_in()
        self._schedule_status_poll()
        self.icon.run()
```

- [ ] **Step 4: Verify import + syntax sanity and run the full suite**

Run: `.venv/Scripts/python.exe -c "import tray_app; print('import ok')"`
Expected: prints `import ok` (module imports cleanly; no tray loop started).

Run: `.venv/Scripts/python.exe -m pytest -v`
Expected: PASS — full suite still green (no new unit tests here; the wiring is integration code). Output pristine.

- [ ] **Step 5: Commit**

```bash
git add WorkClockTray/tray_app.py
git commit -m "feat: weekday clock-in reminder on startup"
```

---

## Self-Review Notes

- **Spec coverage:** config `clock_in_reminder` default true (Task 1); `clocked_in_today` (Task 1); pure `should_remind_clock_in` with all four conditions + exhaustive tests incl. weekend/unknown/IN/worked/disabled (Task 1); tray wiring after startup poll with Clock In button + defensive wrapper (Task 2); `_mock_cfg` updated for the new required field (Task 1). All spec sections map to a task.
- **Type consistency:** `clock_in_reminder: bool`, `clocked_in_today(path, now) -> bool`, `should_remind_clock_in(enabled, now, poll_state, already_clocked_in_today) -> bool`, `_clock_in_from_toast(*_args)`, `_maybe_remind_clock_in()` used identically across tasks.
- **Placeholders:** none — all code steps complete.
- **Note:** the tray wiring (`_maybe_remind_clock_in`, `run()` call) is integration code exercised manually, consistent with the project's testing boundary; the decision logic it depends on is fully unit-tested in Task 1.
