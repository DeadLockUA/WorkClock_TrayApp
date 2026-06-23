# Notification Delay Update: 8h → 8h 25m

**Date:** 2026-06-23  
**Scope:** Update the default work-duration threshold that triggers the clock-out reminder notification

## Requirement

Change the clock-out reminder notification from firing at **8 hours** to **8 hours 25 minutes** of work.

## Current State

- Work duration is stored as `work_duration_minutes` in the configuration
- Current default: **480 minutes** (8 hours)
- Notification fires when the configured duration elapses since clock-in
- Display logic formats the duration automatically (e.g., "8h", "8h25m")

## Changes Required

### 1. Update Default Config (`config.py`)
- Change `DEFAULT_CONFIG["work_duration_minutes"]` from `480` to `505`
- This affects only new installations or resets; existing user configs are unaffected

### 2. Update Tests (`tests/test_reminder.py`)
- Update test constants from `480` to `505` minutes where they represent the work duration
- Ensures test expectations match the new default behavior

## Impact Analysis

**What changes:**
- New installations will default to 8h 25m before the reminder fires
- Existing user configs (in their `config.json`) remain unchanged
- The notification message will automatically display "8h25m" instead of "8h"

**What doesn't change:**
- The reminder scheduling algorithm (already parameterized)
- The notification system itself
- The UI or tray behavior

## Verification

- Tests will confirm the delay calculation uses the new 505-minute value
- No runtime changes needed (config-driven)
- Backward compatibility maintained (existing configs unaffected)
