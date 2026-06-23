# Single Toggle Button Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the tray's separate Clock In / Clock Out items with one dynamic toggle item, backed by a new `perform_toggle` (and removal of the now-obsolete `perform_clock`).

**Architecture:** Add `clock_client.perform_toggle` (log in, read state, click once, read new state, report the resulting state) and delete `perform_clock`. In `tray_app`, replace the two menu items + their handlers with one action item whose label is computed from current state via a pure `toggle_label`, driven by a single `_do_toggle` worker.

**Tech Stack:** Python 3.12, Playwright (Chromium), pystray, pytest. Existing project under `WorkClockTray/`.

## Global Constraints

- Python 3.12.x. Comments/docstrings/errors in English. State/action values literal `"IN"`/`"OUT"`.
- `perform_toggle` never lets an exception escape (returns a failure `ClockResult`); the browser is always closed.
- The toggle runs under the existing `self._busy` lock (non-blocking acquire; "in progress" toast if busy).
- Run commands from `WorkClockTray/` using the venv: `.venv/Scripts/python.exe -m pytest ...`.
- Commit only source/test/README files. Never commit `config.json`, `.venv/`, `history.csv`, `*.log`, `screenshots/` — verify `git status` before committing.

## File Structure

```
WorkClockTray/
  clock_client.py     # + perform_toggle; REMOVE perform_clock              (Task 1)
  tests/test_clock_client.py  # swap perform_clock tests for perform_toggle (Task 1)
  tray_app.py         # one dynamic toggle item + toggle_label + _do_toggle (Task 2)
  README.md           # menu description update                              (Task 2)
  tests/test_tray_app.py      # + toggle_label tests                         (Task 2)
```

---

### Task 1: `perform_toggle` (replace `perform_clock`)

**Files:**
- Modify: `WorkClockTray/clock_client.py`
- Test: `WorkClockTray/tests/test_clock_client.py`

**Interfaces:**
- Consumes: existing `_login`, `_read_state_settled`, `_fail`, `SELECTORS`, `_ACTION_TIMEOUT_MS`, `ClockResult(success, action, changed, detail)`, `sync_playwright`, `PlaywrightTimeoutError`, `AppConfig`.
- Produces: `perform_toggle(cfg: AppConfig, selectors: dict = SELECTORS, debug: bool = False) -> ClockResult` — `action` is the **resulting** state (`"IN"`/`"OUT"`) on success.
- Removes: `perform_clock` (no longer referenced anywhere after this task).

- [ ] **Step 1: Replace the `perform_clock` tests with `perform_toggle` tests** — in `WorkClockTray/tests/test_clock_client.py`

First, in the import block (line 7), change `perform_clock` to `perform_toggle`:
```python
from clock_client import perform_toggle, ClockResult, classify_color, parse_tile_time, read_status, ClockStatus
```
Then delete the whole block from the `# ---- perform_clock against the mock page ----` comment through the end of `test_login_failure_is_reported` (the five `perform_clock` tests), and replace it with:
```python
# ---- perform_toggle against the mock page ----

def test_toggle_from_out_clocks_in():
    result = perform_toggle(_mock_cfg("out"), selectors=MOCK_SELECTORS)
    assert isinstance(result, ClockResult)
    assert result.success is True
    assert result.action == "IN"
    assert result.changed is True


def test_toggle_from_in_clocks_out():
    result = perform_toggle(_mock_cfg("in"), selectors=MOCK_SELECTORS)
    assert result.success is True
    assert result.action == "OUT"
    assert result.changed is True


def test_toggle_login_failure_is_reported():
    cfg = _mock_cfg("out")
    cfg.username = ""
    cfg.password = ""
    result = perform_toggle(cfg, selectors=MOCK_SELECTORS)
    assert result.success is False
    assert "login" in result.detail.lower()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/python.exe -m pytest tests/test_clock_client.py -k toggle -v`
Expected: FAIL — `cannot import name 'perform_toggle'` (ImportError).

- [ ] **Step 3: Add `perform_toggle` and remove `perform_clock`** — in `WorkClockTray/clock_client.py`

Delete the entire `perform_clock` function (from `def perform_clock(` through its `finally: browser.close()`), and add `perform_toggle` in its place:
```python
def perform_toggle(
    cfg: AppConfig,
    selectors: dict = SELECTORS,
    debug: bool = False,
) -> ClockResult:
    """Log in and toggle the clock once; report the resulting state.

    The page has a single Time Tracking button; clicking it flips the state.
    Returns success with action = the new state ("IN"/"OUT"). Never raises.
    """
    headless = cfg.headless and not debug
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = None
        try:
            page = browser.new_page()
            if not _login(page, selectors, cfg):
                return ClockResult(False, None, False, "Login failed: Time Tracking button not found")

            before = _read_state_settled(page, selectors["time_tracking_button"])
            if before is None:
                return _fail(page, None, "Could not determine clock state from the button colour", debug)

            page.click(selectors["time_tracking_button"], timeout=_ACTION_TIMEOUT_MS)
            try:
                page.click(selectors["ok_button"], timeout=_ACTION_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                logger.info("No OK dialog appeared after toggle; verifying by colour")

            after = _read_state_settled(page, selectors["time_tracking_button"])
            if after is not None and after != before:
                return ClockResult(True, after, True, f"Clocked {'in' if after == 'IN' else 'out'}")
            return _fail(page, after, f"Toggle did not change state (button now {after})", debug)
        except Exception as e:  # noqa: BLE001
            logger.exception("Unexpected error during toggle")
            return _fail(page, None, f"Unexpected error: {e}", debug)
        finally:
            browser.close()
```

Note: `_fail(page, action, detail, debug)` already returns `ClockResult(False, action, False, detail)` and tolerates `action=None` (its screenshot filename simply becomes `clock_None_*.png`). The module docstring still describes the toggle model accurately; leave it. Confirm no other code references `perform_clock` after deletion (grep below).

- [ ] **Step 4: Verify nothing else references `perform_clock`**

Run: `grep -rn "perform_clock" WorkClockTray/ --include=*.py`
Expected: no matches (tray_app still imports `perform_clock` at this point — that's Task 2; if this grep shows ONLY `tray_app.py`, that is expected and Task 2 fixes it. It must show no matches in `clock_client.py` or `tests/`).

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/Scripts/python.exe -m pytest tests/test_clock_client.py -v`
Expected: PASS — the three new `perform_toggle` tests plus all `classify_color`/`parse_tile_time`/`read_status` tests. (Real headless Chromium; ~30s.) Output pristine.

- [ ] **Step 6: Commit**

```bash
git add WorkClockTray/clock_client.py WorkClockTray/tests/test_clock_client.py
git commit -m "feat: add perform_toggle, remove perform_clock"
```

---

### Task 2: Single dynamic toggle item in the tray

**Files:**
- Modify: `WorkClockTray/tray_app.py`
- Modify: `WorkClockTray/README.md`
- Test: `WorkClockTray/tests/test_tray_app.py`

**Interfaces:**
- Consumes: `perform_toggle`/`ClockResult`/`ClockStatus` (clock_client), `append_event`/`ClockEvent`/`current_state`/`read_last_event` (history), `notify`, `load_config`, existing `self._busy`, `self._last_status`, `self.reminder`, `self._schedule_reminder`, `status_text_from_status`, `build_status_text`.
- Produces: `toggle_label(state: str | None) -> str` (pure: `"IN"` → "Clock Out", else "Clock In"); a single tray action item replacing the two clock items.

- [ ] **Step 1: Write the failing test** — append to `WorkClockTray/tests/test_tray_app.py`

```python
from tray_app import toggle_label


def test_toggle_label_when_in_shows_clock_out():
    assert toggle_label("IN") == "Clock Out"


def test_toggle_label_when_out_shows_clock_in():
    assert toggle_label("OUT") == "Clock In"


def test_toggle_label_when_unknown_defaults_to_clock_in():
    assert toggle_label(None) == "Clock In"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python.exe -m pytest tests/test_tray_app.py -k toggle_label -v`
Expected: FAIL — `cannot import name 'toggle_label'` (ImportError).

- [ ] **Step 3: Add `toggle_label` and rewire the menu/handlers** — in `WorkClockTray/tray_app.py`

Change the clock_client import line from:
```python
from clock_client import perform_clock, read_status, ClockStatus
```
to:
```python
from clock_client import perform_toggle, read_status, ClockStatus
```

Add the pure helper after `status_text_from_status`:
```python
def toggle_label(state) -> str:
    """Label for the single toggle item: shows the action a click will perform."""
    return "Clock Out" if state == "IN" else "Clock In"
```

In `WorkClockApp.__init__`, replace the two clock `MenuItem`s with one. Change:
```python
            pystray.MenuItem("Clock In", self._clock_in_clicked),
            pystray.MenuItem("Clock Out", self._clock_out_clicked),
```
to:
```python
            pystray.MenuItem(self._toggle_menu_label, self._toggle_clicked),
```

Replace the three methods `_status_label` stays as-is; replace `_clock_in_clicked`, `_clock_out_clicked`, and `_do_clock` with the toggle equivalents:
```python
    def _toggle_menu_label(self, _item) -> str:
        if self._last_status and self._last_status.success and self._last_status.state:
            state = self._last_status.state
        else:
            state = current_state(HISTORY_PATH)
        return toggle_label(state)

    def _toggle_clicked(self, _icon, _item):
        threading.Thread(target=self._do_toggle, daemon=True).start()

    def _do_toggle(self):
        if not self._busy.acquire(blocking=False):
            notify("Work Clock", "A clock action is already in progress")
            return
        try:
            self.cfg = load_config(CONFIG_PATH)  # pick up edits
            result = perform_toggle(self.cfg)
            if not result.success:
                notify("Work Clock", f"Clock toggle failed: {result.detail}")
                logger.error("Toggle failed: %s", result.detail)
                return

            now = datetime.now()
            append_event(HISTORY_PATH, ClockEvent(now, result.action, "success"))
            notify("Work Clock", f"Clocked {result.action} at {now.strftime('%H:%M')}")
            logger.info("Toggle success: %s at %s", result.action, now.isoformat())
            self._last_status = ClockStatus(
                True, result.action, now if result.action == "IN" else None, "manual"
            )

            if result.action == "IN":
                self._schedule_reminder(now)
            else:
                self.reminder.cancel()
        finally:
            self._busy.release()
```

- [ ] **Step 4: Run the focused test, then the full suite**

Run: `.venv/Scripts/python.exe -m pytest tests/test_tray_app.py -k toggle_label -v`
Expected: PASS (3 passed).

Run: `.venv/Scripts/python.exe -m pytest -v`
Expected: PASS — full suite (the removed `perform_clock` tests are gone; the new toggle tests pass). Output pristine.

- [ ] **Step 5: Verify `perform_clock` is fully gone**

Run: `grep -rn "perform_clock\|_clock_in_clicked\|_clock_out_clicked\|_do_clock" WorkClockTray/ --include=*.py`
Expected: no matches.

- [ ] **Step 6: Update the README** — in `WorkClockTray/README.md`

Replace the menu bullet list under "## Run" so the clock line reads as a single toggle. Change:
```markdown
Tray menu: **Clock In**, **Clock Out**, **Status**, **Settings**, **Quit**.

- **Clock In / Clock Out** — logs in headlessly and toggles only if needed; shows
  a toast with the result. A successful clock-in starts the clock-out reminder.
```
to:
```markdown
Tray menu: **Clock In / Clock Out** (single toggle), **Status**, **Settings**, **Quit**.

- **Clock In / Clock Out** — one item that shows the next action ("Clock Out" when
  you're in, "Clock In" when you're out). Clicking logs in headlessly and flips
  your state, then shows a toast with the result. Clocking in starts the clock-out
  reminder.
```

- [ ] **Step 7: Commit**

```bash
git add WorkClockTray/tray_app.py WorkClockTray/README.md WorkClockTray/tests/test_tray_app.py
git commit -m "feat: single dynamic toggle item in tray"
```

---

## Self-Review Notes

- **Spec coverage:** `perform_toggle` with resulting-state action + never-raises + browser-close (Task 1); `perform_clock` removed + tests swapped (Task 1); pure `toggle_label` with IN→"Clock Out"/else→"Clock In" (Task 2); single dynamic menu item using cached status then history (Task 2); `_do_toggle` under busy lock with history/notify/reminder + `_last_status` cache (Task 2); README (Task 2). All spec sections map to a task.
- **Type consistency:** `perform_toggle(cfg, selectors, debug) -> ClockResult`, `ClockResult(success, action, changed, detail)` with `action` = resulting state, `toggle_label(state)`, `ClockStatus(success, state, clock_in_time, detail)` used identically across tasks. `_fail(page, action, detail, debug)` reused with `action=None` on toggle failures (tolerated).
- **Placeholders:** none — all code steps complete.
- **Note:** the menu/handler wiring in Task 2 is integration code exercised manually (consistent with the project's testing boundary); only the pure `toggle_label` is unit-tested.
