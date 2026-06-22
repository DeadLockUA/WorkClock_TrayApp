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
        page = None
        try:
            page = browser.new_page()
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
            try:
                page.click(clock_sel, timeout=_ACTION_TIMEOUT_MS)
            except PlaywrightTimeoutError:
                return _fail(page, action, f"Clock-{action} button not found", debug)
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
    if debug and page is not None:
        try:
            screenshots = Path("screenshots")
            screenshots.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            page.screenshot(path=str(screenshots / f"clock_{action}_{stamp}.png"))
        except Exception:  # noqa: BLE001
            logger.exception("Failed to capture debug screenshot")
    return ClockResult(False, action, detail)
