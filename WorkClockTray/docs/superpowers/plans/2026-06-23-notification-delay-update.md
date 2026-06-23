# Notification Delay Update Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Update the default work-duration threshold from 8 hours (480 min) to 8 hours 25 minutes (505 min) so the clock-out reminder fires at the new time.

**Architecture:** Simple configuration and test value update. The work duration is already parameterized throughout the codebase, so changes are isolated to the config default and corresponding test constants. No business logic changes needed.

**Tech Stack:** Python 3, pytest (for testing)

## Global Constraints

- Update default value from 480 to 505 minutes
- Preserve backward compatibility (existing user configs unaffected)
- All tests must pass after changes
- Update comments and test expectations to match new duration

---

## File Structure

**Modified files:**
- `config.py` — Update DEFAULT_CONFIG work duration default value
- `tests/test_reminder.py` — Update test constants and expected delay values

No new files created. Changes are localized to defaults and test expectations.

---

## Task 1: Update Test Constants and Config Default

**Files:**
- Modify: `tests/test_reminder.py`
- Modify: `config.py:14`

**Interfaces:**
- No external dependencies
- Test updates verify the math of `compute_delay_seconds()`
- Config default feeds into `AppConfig.work_duration_minutes`

### Step 1: Update test constants and expected values

Edit `tests/test_reminder.py` — change all references from 480 minutes to 505 minutes, and update expected delay values.

Current state:
```python
def test_delay_full_duration_no_lead():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 9, 0, 0)
    # 480 minutes work, 0 lead -> fire in 8h = 28800s
    assert compute_delay_seconds(clock_in, now, 480, 0) == 28800.0
```

Change to:
```python
def test_delay_full_duration_no_lead():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 9, 0, 0)
    # 505 minutes work (8h 25m), 0 lead -> fire in 30300s
    assert compute_delay_seconds(clock_in, now, 505, 0) == 30300.0
```

**Calculation:** 505 minutes = 30300 seconds (8 hours 25 minutes)

- [ ] **Step 1a: Update `test_delay_full_duration_no_lead`**

Replace the function to expect 505 minutes and 30300 seconds.

- [ ] **Step 1b: Update `test_delay_with_lead`**

Current:
```python
def test_delay_with_lead():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 9, 0, 0)
    # 480 min work, 10 min lead -> 470 min = 28200s
    assert compute_delay_seconds(clock_in, now, 480, 10) == 28200.0
```

Change to:
```python
def test_delay_with_lead():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 9, 0, 0)
    # 505 min work (8h 25m), 10 min lead -> 495 min = 29700s
    assert compute_delay_seconds(clock_in, now, 505, 10) == 29700.0
```

**Calculation:** 495 minutes = 29700 seconds

- [ ] **Step 1c: Update `test_delay_overdue_is_negative`**

Current:
```python
def test_delay_overdue_is_negative():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 18, 0, 0)  # 9h later, target was 8h
    assert compute_delay_seconds(clock_in, now, 480, 0) == -3600.0
```

Change to:
```python
def test_delay_overdue_is_negative():
    clock_in = datetime(2026, 6, 22, 9, 0, 0)
    now = datetime(2026, 6, 22, 18, 0, 0)  # 9h later, target is 8h 25m (17:25)
    assert compute_delay_seconds(clock_in, now, 505, 0) == -2100.0
```

**Calculation:** Target is 17:25 (9:00 + 8h 25m), now is 18:00, delay is -35 minutes = -2100 seconds

### Step 2: Update config.py default

Edit `config.py` line 14 — change the default work duration.

Current:
```python
DEFAULT_CONFIG = {
    "url": "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm",
    "username": "",
    "password": "",
    "work_duration_minutes": 480,
    ...
}
```

Change to:
```python
DEFAULT_CONFIG = {
    "url": "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm",
    "username": "",
    "password": "",
    "work_duration_minutes": 505,
    ...
}
```

- [ ] **Step 2a: Update `config.py` line 14**

Change `"work_duration_minutes": 480,` to `"work_duration_minutes": 505,`

### Step 3: Verify tests pass

- [ ] **Step 3a: Run all reminder tests**

```bash
pytest tests/test_reminder.py -v
```

Expected output: All 6 tests pass
- `test_delay_full_duration_no_lead` PASSED
- `test_delay_with_lead` PASSED
- `test_delay_overdue_is_negative` PASSED
- `test_scheduler_schedules_and_fires` PASSED
- `test_negative_delay_clamped_to_zero` PASSED
- `test_schedule_cancels_previous` PASSED
- `test_cancel_marks_inactive` PASSED

- [ ] **Step 3b: Run config tests (if they exist)**

```bash
pytest tests/test_config.py -v
```

Expected: All tests pass (config loading/saving tests should be unaffected)

### Step 4: Verify the notification message displays correctly

The notification message in `tray_app.py` (line 145-146) formats the duration automatically. Verify it will show "8h25m":

- [ ] **Step 4a: Verify display logic**

The code:
```python
hours, mins = divmod(cfg.work_duration_minutes, 60)
worked = f"{hours}h{mins:02d}m" if mins else f"{hours}h"
```

With 505 minutes:
- `divmod(505, 60)` → `(8, 25)`
- `mins != 0` so format is `f"{8}h{25:02d}m"` → `"8h25m"` ✓

No code change needed — this already works correctly.

### Step 5: Commit changes

- [ ] **Step 5a: Stage and commit**

```bash
git add tests/test_reminder.py config.py
git commit -m "feat: update notification delay from 8h to 8h 25m (480→505 min)"
```

Expected: Commit succeeds, no pre-commit errors

---

## Verification Checklist

- [ ] All tests in `tests/test_reminder.py` pass
- [ ] All tests in `tests/test_config.py` pass (if present)
- [ ] Config file constants match new duration
- [ ] Comments in tests reflect 505 minutes / 8h 25m
- [ ] Display logic produces "8h25m" correctly (no code change needed)
- [ ] Changes committed to git

---

## Self-Review

**Spec coverage:**
- ✓ "Change notification trigger from 8h to 8h 25m" → Task 1, steps 1–2
- ✓ "Update test constants from 480 to 505" → Task 1, step 1
- ✓ "Existing user configs unaffected" → Config change is default only
- ✓ "Display logic auto-formats to 8h25m" → Step 4a verification

**Placeholder scan:**
- ✓ No "TBD", "TODO", or vague steps
- ✓ All expected values calculated exactly (30300, 29700, -2100)
- ✓ All code shown in full

**Type consistency:**
- ✓ All test values are floats (e.g., `30300.0`)
- ✓ All config values are integers (505)
- ✓ `divmod()` correctly handles 505 to produce (8, 25)

**No gaps:** All requirements from the spec are covered in this single task.
