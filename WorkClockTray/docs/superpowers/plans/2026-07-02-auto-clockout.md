# Auto Clock Out Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an "Auto Clock Out" tray menu item that opens a time-picker dialog and automatically clocks the user out at the chosen time.

**Architecture:** All changes live in `tray_app.py`. A new in-memory `threading.Timer` fires at the user-chosen wall-clock time and calls `perform_toggle`. The existing `ReminderScheduler` (notification-only) is not modified. The dialog is a plain tkinter window opened in a daemon thread.

**Tech Stack:** Python 3.12, pystray, tkinter (stdlib), threading.Timer

## Global Constraints

- In-memory only — state resets on restart, no changes to `config.json` or `config.py`
- No new dependencies — tkinter is stdlib
- All existing tests must remain green
- Run tests with: `.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_clock_client.py`

---

## File Structure

**Modified:**
- `tray_app.py` — all new code lives here (state fields, helpers, timer methods, dialog, menu item, `_do_toggle` patch)
- `tests/test_tray_app.py` — new unit tests for every testable component

---

## Task 1: State fields and label/checked helpers

Add the two state fields to `WorkClockApp.__init__` and the two pure helper methods used by the menu item. No timer logic yet — just the data and display layer.

**Files:**
- Modify: `tray_app.py`
- Test: `tests/test_tray_app.py`

**Interfaces:**
- Produces:
  - `WorkClockApp._auto_clockout_timer: threading.Timer | None` — `None` when not armed
  - `WorkClockApp._auto_clockout_time: datetime | None` — wall-clock target, `None` when not armed
  - `WorkClockApp._auto_clockout_label(item) -> str` — `"Auto Clock Out HH:MM"` when armed, `"Auto Clock Out"` otherwise
  - `WorkClockApp._auto_clockout_checked(item) -> bool` — `True` when armed

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tray_app.py` (after the existing `test_poll_status_refreshes_menu` test):

```python
# ----- auto clock-out label / checked helpers -----
from datetime import datetime as _dt

def test_auto_clockout_label_when_not_armed(monkeypatch):
    app = _make_app(monkeypatch)
    assert app._auto_clockout_label(None) == "Auto Clock Out"


def test_auto_clockout_label_when_armed(monkeypatch):
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)
    assert app._auto_clockout_label(None) == "Auto Clock Out 17:45"


def test_auto_clockout_checked_when_not_armed(monkeypatch):
    app = _make_app(monkeypatch)
    assert app._auto_clockout_checked(None) is False


def test_auto_clockout_checked_when_armed(monkeypatch):
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)
    assert app._auto_clockout_checked(None) is True
```

- [ ] **Step 2: Run tests to verify they fail**

```
.venv\Scripts\python.exe -m pytest tests/test_tray_app.py -k "auto_clockout_label or auto_clockout_checked" -v
```

Expected: 4 FAILED with `AttributeError: 'WorkClockApp' object has no attribute '_auto_clockout_time'`

- [ ] **Step 3: Add state fields to `__init__`**

In `tray_app.py`, inside `WorkClockApp.__init__`, after `self._status_timer = None`:

```python
self._auto_clockout_timer: threading.Timer | None = None
self._auto_clockout_time: datetime | None = None
```

- [ ] **Step 4: Add `_auto_clockout_label` and `_auto_clockout_checked` methods**

In `tray_app.py`, after the `_clockout_label` method:

```python
def _auto_clockout_label(self, _item) -> str:
    if self._auto_clockout_time is not None:
        return f"Auto Clock Out {self._auto_clockout_time.strftime('%H:%M')}"
    return "Auto Clock Out"

def _auto_clockout_checked(self, _item) -> bool:
    return self._auto_clockout_time is not None
```

- [ ] **Step 5: Run tests to verify they pass**

```
.venv\Scripts\python.exe -m pytest tests/test_tray_app.py -k "auto_clockout_label or auto_clockout_checked" -v
```

Expected: 4 PASSED

- [ ] **Step 6: Run full suite to check nothing broke**

```
.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_clock_client.py
```

Expected: all green

- [ ] **Step 7: Commit**

```
git add tray_app.py tests/test_tray_app.py
git commit -m "feat: add auto clock-out state fields and label helpers"
```

---

## Task 2: Timer management, `_do_auto_clockout`, menu item, `_do_toggle` patch

Wire up the timer logic, the action that fires when the timer expires, the menu item, and the change to `_do_toggle` that cancels the auto clock-out on a manual clock-out.

**Files:**
- Modify: `tray_app.py`
- Test: `tests/test_tray_app.py`

**Interfaces:**
- Consumes:
  - `self._auto_clockout_timer`, `self._auto_clockout_time` (Task 1)
  - `self._auto_clockout_label`, `self._auto_clockout_checked` (Task 1)
  - `perform_toggle`, `append_event`, `ClockEvent`, `ClockStatus`, `notify`, `load_config` (existing)
- Produces:
  - `WorkClockApp._arm_auto_clockout(target: datetime) -> None`
  - `WorkClockApp._disarm_auto_clockout() -> None`
  - `WorkClockApp._do_auto_clockout() -> None`
  - `WorkClockApp._auto_clockout_clicked(_icon, _item) -> None`
  - Menu item wired to `_auto_clockout_clicked` with `checked=self._auto_clockout_checked`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tray_app.py`:

```python
# ----- auto clock-out timer management -----
from types import SimpleNamespace as _SN

def test_disarm_cancels_timer_and_clears_state(monkeypatch):
    app = _make_app(monkeypatch)
    cancelled = []
    app._auto_clockout_timer = _SN(cancel=lambda: cancelled.append(True))
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._disarm_auto_clockout()

    assert cancelled, "cancel() was not called on the timer"
    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None


def test_do_auto_clockout_success_disarms(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(True, "OUT", True, "Clocked out"),
    )
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._do_auto_clockout()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None


def test_do_auto_clockout_failure_disarms(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(False, None, False, "Login failed"),
    )
    app = _make_app(monkeypatch)
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._do_auto_clockout()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None


def test_manual_clockout_disarms_auto(monkeypatch):
    monkeypatch.setattr(
        tray_app, "perform_toggle",
        lambda cfg: ClockResult(True, "OUT", True, "Clocked out"),
    )
    app = _make_app(monkeypatch)
    cancelled = []
    app._auto_clockout_timer = _SN(cancel=lambda: cancelled.append(True))
    app._auto_clockout_time = _dt(2026, 7, 2, 17, 45, 0)

    app._do_toggle()

    assert app._auto_clockout_timer is None
    assert app._auto_clockout_time is None
```

- [ ] **Step 2: Run tests to verify they fail**

```
.venv\Scripts\python.exe -m pytest tests/test_tray_app.py -k "disarm or auto_clockout_success or auto_clockout_failure or manual_clockout_disarms" -v
```

Expected: 4 FAILED with `AttributeError`

- [ ] **Step 3: Add `_arm_auto_clockout` and `_disarm_auto_clockout`**

In `tray_app.py`, after `_auto_clockout_checked`:

```python
def _arm_auto_clockout(self, target: datetime) -> None:
    if self._auto_clockout_timer is not None:
        self._auto_clockout_timer.cancel()
    delay = max(0.0, (target - datetime.now()).total_seconds())
    self._auto_clockout_timer = threading.Timer(delay, self._do_auto_clockout)
    self._auto_clockout_timer.daemon = True
    self._auto_clockout_timer.start()
    self._auto_clockout_time = target
    self._refresh_menu()

def _disarm_auto_clockout(self) -> None:
    if self._auto_clockout_timer is not None:
        self._auto_clockout_timer.cancel()
    self._auto_clockout_timer = None
    self._auto_clockout_time = None
    self._refresh_menu()
```

- [ ] **Step 4: Add `_do_auto_clockout`**

In `tray_app.py`, after `_disarm_auto_clockout`:

```python
def _do_auto_clockout(self) -> None:
    notify("Work Clock", "Auto clocking out...")
    if not self._busy.acquire(blocking=False):
        logger.warning("Auto clock-out skipped: action already in progress")
        self._auto_clockout_timer = None
        self._auto_clockout_time = None
        self._refresh_menu()
        return
    try:
        self.cfg = load_config(CONFIG_PATH)
        result = perform_toggle(self.cfg)
        if not result.success:
            notify("Work Clock", f"Auto clock-out failed: {result.detail}")
            logger.error("Auto clock-out failed: %s", result.detail)
            return
        now = datetime.now()
        append_event(HISTORY_PATH, ClockEvent(now, result.action, "success"))
        notify("Work Clock", f"Clocked {result.action} at {now.strftime('%H:%M')}")
        logger.info("Auto clock-out success: %s at %s", result.action, now.isoformat())
        self._last_status = ClockStatus(True, result.action, None, "auto")
        self.reminder.cancel()
    finally:
        self._busy.release()
        self._auto_clockout_timer = None
        self._auto_clockout_time = None
        self._refresh_menu()
```

- [ ] **Step 5: Add `_auto_clockout_clicked`**

In `tray_app.py`, after `_do_auto_clockout`:

```python
def _auto_clockout_clicked(self, _icon, _item) -> None:
    if self._auto_clockout_time is not None:
        self._disarm_auto_clockout()
    else:
        threading.Thread(target=self._show_auto_clockout_dialog, daemon=True).start()
```

- [ ] **Step 6: Add menu item**

In `WorkClockApp.__init__`, in the `pystray.Menu(...)` call, after the `_clockout_label` item and before `Settings`:

```python
pystray.MenuItem(
    self._auto_clockout_label,
    self._auto_clockout_clicked,
    checked=self._auto_clockout_checked,
),
```

Full menu block should now read:

```python
self.icon.menu = pystray.Menu(
    pystray.MenuItem(self._toggle_menu_label, self._toggle_clicked),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem(self._status_label, None, enabled=False),
    pystray.MenuItem(self._clockout_label, None, enabled=False, visible=self._clockout_visible),
    pystray.MenuItem(
        self._auto_clockout_label,
        self._auto_clockout_clicked,
        checked=self._auto_clockout_checked,
    ),
    pystray.MenuItem("Settings", self._open_settings),
    pystray.MenuItem("Quit", self._quit),
)
```

- [ ] **Step 7: Patch `_do_toggle` to disarm on manual clock-out**

In `tray_app.py`, in `_do_toggle`, find this block:

```python
if result.action == "IN":
    self._schedule_reminder(now)
else:
    self.reminder.cancel()
```

Replace with:

```python
if result.action == "IN":
    self._schedule_reminder(now)
else:
    self.reminder.cancel()
    if self._auto_clockout_timer is not None:
        self._auto_clockout_timer.cancel()
    self._auto_clockout_timer = None
    self._auto_clockout_time = None
```

- [ ] **Step 8: Run the new tests**

```
.venv\Scripts\python.exe -m pytest tests/test_tray_app.py -k "disarm or auto_clockout_success or auto_clockout_failure or manual_clockout_disarms" -v
```

Expected: 4 PASSED

- [ ] **Step 9: Run full suite**

```
.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_clock_client.py
```

Expected: all green

- [ ] **Step 10: Commit**

```
git add tray_app.py tests/test_tray_app.py
git commit -m "feat: add auto clock-out timer logic and menu item"
```

---

## Task 3: tkinter dialog

Add `_show_auto_clockout_dialog()` — the tkinter window that asks for the target time and calls `_arm_auto_clockout` on OK. No unit tests (tkinter mainloop is not unit-testable); verify manually.

**Files:**
- Modify: `tray_app.py`

**Interfaces:**
- Consumes:
  - `self._arm_auto_clockout(target: datetime)` (Task 2)
  - `self._last_status`, `read_last_event`, `self.cfg.work_duration_minutes` (existing)
- Produces:
  - `WorkClockApp._show_auto_clockout_dialog() -> None`

- [ ] **Step 1: Add `_show_auto_clockout_dialog`**

In `tray_app.py`, add this import at the top of the file (after existing imports):

```python
import tkinter as tk
```

Then add the method after `_auto_clockout_clicked`:

```python
def _show_auto_clockout_dialog(self) -> None:
    # Compute the default time (recommended clock-out)
    clock_in_time = None
    if self._last_status and self._last_status.success and self._last_status.clock_in_time:
        clock_in_time = self._last_status.clock_in_time
    else:
        last = read_last_event(HISTORY_PATH)
        if last and last.action == "IN":
            clock_in_time = last.timestamp
    if clock_in_time is None:
        clock_in_time = datetime.now()
    default_time = (clock_in_time + timedelta(minutes=self.cfg.work_duration_minutes)).strftime("%H:%M")

    root = tk.Tk()
    root.title("Auto Clock Out")
    root.resizable(False, False)

    tk.Label(root, text="Clock out at:").grid(row=0, column=0, padx=12, pady=12, sticky="w")
    entry = tk.Entry(root, width=8)
    entry.insert(0, default_time)
    entry.grid(row=0, column=1, padx=12, pady=12)
    entry.focus_set()

    error_label = tk.Label(root, text="", fg="red")
    error_label.grid(row=1, column=0, columnspan=2, padx=12)

    def on_ok():
        text = entry.get().strip()
        try:
            parsed = datetime.strptime(text, "%H:%M")
        except ValueError:
            error_label.config(text="Enter time as HH:MM")
            return
        now = datetime.now()
        target = now.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
        if target <= now:
            error_label.config(text="Time must be in the future")
            return
        root.destroy()
        self._arm_auto_clockout(target)

    def on_cancel():
        root.destroy()

    btn_frame = tk.Frame(root)
    btn_frame.grid(row=2, column=0, columnspan=2, pady=10)
    tk.Button(btn_frame, text="Cancel", command=on_cancel).pack(side="left", padx=6)
    tk.Button(btn_frame, text="OK", command=on_ok).pack(side="left", padx=6)

    root.bind("<Return>", lambda _e: on_ok())
    root.bind("<Escape>", lambda _e: on_cancel())
    root.protocol("WM_DELETE_WINDOW", on_cancel)
    root.mainloop()
```

- [ ] **Step 2: Manual smoke test**

Start the app:
```
.venv\Scripts\python.exe tray_app.py
```

Clock in first (so the recommended time is available). Then:

1. Right-click tray icon → verify "Auto Clock Out" appears without a checkmark
2. Click "Auto Clock Out" → dialog opens, field pre-filled with recommended time
3. Clear field, type `abc`, click OK → error "Enter time as HH:MM" appears, dialog stays open
4. Clear field, type a past time (e.g., `00:01`), click OK → error "Time must be in the future"
5. Enter a valid future time (e.g., 2 minutes from now), click OK → dialog closes, menu item now shows "Auto Clock Out HH:MM ✓"
6. Click the item again → checkmark disappears, timer cancelled
7. Re-arm with a time 1 minute away → wait for timer to fire → "Auto clocking out..." toast appears, then "Clocked OUT at HH:MM"
8. After auto clock-out completes → menu item shows "Auto Clock Out" (no checkmark)

- [ ] **Step 3: Run full suite one last time**

```
.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_clock_client.py
```

Expected: all green

- [ ] **Step 4: Commit**

```
git add tray_app.py
git commit -m "feat: add auto clock-out tkinter dialog"
```

- [ ] **Step 5: Push**

```
git push
```
