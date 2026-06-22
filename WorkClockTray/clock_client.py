"""Headless Playwright automation for the Softworks Clockwise ESS page.

The real page uses a SINGLE "Time Tracking" button that toggles the clock
state. The button's background colour encodes the current state:
red = currently clocked OUT, green = currently clocked IN. Clicking the
button toggles the state and shows a result dialog dismissed with "OK".

`perform_clock` therefore reads the button colour first to learn the current
state, refuses to act if the requested state is already in effect (so a
"Clock In" can never accidentally toggle you out), clicks otherwise, dismisses
the dialog, and re-reads the colour to confirm the new state.
"""
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from config import AppConfig

logger = logging.getLogger(__name__)

# Real-page selectors, captured via `playwright codegen`.
SELECTORS = {
    "username": 'role=textbox[name="Username"]',      # username input (IdentityServer)
    "password": 'role=textbox[name="Password"]',      # password input
    "login": 'role=button[name="Sign In"]',           # login submit button
    "time_tracking_button": 'button:has-text("Time Tracking")',  # the toggle button
    "ok_button": 'text=OK',                            # dismisses the result dialog
}

_LOGIN_TIMEOUT_MS = 20000
_ACTION_TIMEOUT_MS = 15000


@dataclass
class ClockResult:
    success: bool   # True if the requested state is now in effect
    action: str     # requested action: "IN" or "OUT"
    changed: bool   # True if we actually toggled; False if it was already in that state
    detail: str


def classify_color(color: str) -> str | None:
    """Map a CSS colour string to a clock state.

    Green (g dominant) -> "IN", red (r dominant) -> "OUT", otherwise None.
    Accepts "rgb(r, g, b)", "rgba(r, g, b, a)" and similar.
    """
    nums = re.findall(r"\d+", color or "")
    if len(nums) < 3:
        return None
    r, g, b = int(nums[0]), int(nums[1]), int(nums[2])
    if g > r:
        return "IN"
    if r > g:
        return "OUT"
    return None


def _read_state_settled(page, selector: str, timeout_ms: int = 8000) -> str | None:
    """Read the clock state once the button colour has settled.

    The page sets the button colour asynchronously after login, so an immediate
    read can catch a stale default. We wait for network idle, then require the
    classified state to repeat on consecutive reads before trusting it. This
    is critical: a wrong reading here would toggle the clock the wrong way.
    """
    try:
        page.wait_for_load_state("networkidle", timeout=timeout_ms)
    except PlaywrightTimeoutError:
        logger.info("Network did not reach idle before reading clock state")

    loc = page.locator(selector).first
    deadline = time.monotonic() + timeout_ms / 1000.0
    last = None
    while time.monotonic() < deadline:
        color = loc.evaluate("el => getComputedStyle(el).backgroundColor")
        state = classify_color(color)
        if state is not None and state == last:
            return state  # same classified state twice in a row -> trust it
        last = state
        time.sleep(0.4)
    return last


def perform_clock(
    cfg: AppConfig,
    action: str,
    selectors: dict = SELECTORS,
    debug: bool = False,
) -> ClockResult:
    """Log in and toggle the clock so the requested state ('IN'/'OUT') holds."""
    if action not in ("IN", "OUT"):
        raise ValueError(f"action must be 'IN' or 'OUT', got {action!r}")

    word = "in" if action == "IN" else "out"
    headless = cfg.headless and not debug

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = None
        try:
            page = browser.new_page()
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

            # Determine current state from the button colour (settled read).
            state_before = _read_state_settled(page, selectors["time_tracking_button"])
            if state_before is None:
                return _fail(
                    page, action,
                    "Could not determine clock state from the button colour", debug,
                )

            # Guard: never toggle if the requested state already holds.
            if state_before == action:
                return ClockResult(True, action, False, f"Already clocked {word}")

            # Toggle, then dismiss the result dialog if it appears.
            page.click(selectors["time_tracking_button"], timeout=_ACTION_TIMEOUT_MS)
            try:
                page.click(selectors["ok_button"], timeout=_ACTION_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                logger.info("No OK dialog appeared after toggle; verifying by colour")

            # Confirm the new state (settled read).
            state_after = _read_state_settled(page, selectors["time_tracking_button"])
            if state_after == action:
                return ClockResult(True, action, True, f"Clocked {word}")
            return _fail(
                page, action,
                f"Toggle did not result in {action} (button now {state_after})", debug,
            )
        except Exception as e:  # noqa: BLE001
            logger.exception("Unexpected error during clock-%s", action)
            return _fail(page, action, f"Unexpected error: {e}", debug)
        finally:
            browser.close()


def _fail(page, action: str, detail: str, debug: bool) -> ClockResult:
    """Build a failure result, saving a screenshot when in debug mode."""
    if debug and page is not None:
        try:
            screenshots = Path("screenshots")
            screenshots.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            page.screenshot(path=str(screenshots / f"clock_{action}_{stamp}.png"))
        except Exception:  # noqa: BLE001
            logger.exception("Failed to capture debug screenshot")
    return ClockResult(False, action, False, detail)
