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
        self._busy = threading.Lock()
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
        if not self._busy.acquire(blocking=False):
            notify("Work Clock", "A clock action is already in progress")
            return
        try:
            # self.cfg may be read concurrently by the reminder Timer thread;
            # single-writer atomic rebind is safe enough for a single-user tray app.
            self.cfg = load_config(CONFIG_PATH)  # pick up edits
            result = perform_clock(self.cfg, action)
            if not result.success:
                notify("Work Clock", f"Clock-{action} failed: {result.detail}")
                logger.error("Clock-%s failed: %s", action, result.detail)
                return

            if not result.changed:
                # Already in the requested state; nothing toggled, nothing logged.
                notify("Work Clock", result.detail)
                logger.info("Clock-%s no-op: %s", action, result.detail)
                return

            now = datetime.now()
            append_event(HISTORY_PATH, ClockEvent(now, action, "success"))
            notify("Work Clock", f"Clocked {action} at {now.strftime('%H:%M')}")
            logger.info("Clock-%s success at %s", action, now.isoformat())

            if action == "IN":
                self._schedule_reminder(now)
            else:
                self.reminder.cancel()
        finally:
            self._busy.release()

    def _schedule_reminder(self, clock_in: datetime):
        delay = compute_delay_seconds(
            clock_in, datetime.now(),
            self.cfg.work_duration_minutes, self.cfg.reminder_lead_minutes,
        )
        self.reminder.schedule(delay)
        logger.info("Reminder scheduled in %.0f seconds", max(0, delay))

    def _on_reminder(self):
        cfg = self.cfg
        hours, mins = divmod(cfg.work_duration_minutes, 60)
        worked = f"{hours}h{mins:02d}m" if mins else f"{hours}h"
        notify(
            "Work Clock",
            f"Time to clock out (worked {worked})",
            buttons=[f"Snooze {cfg.snooze_minutes}m"],
            on_click=self._snooze,
        )

    def _snooze(self, *_args):
        cfg = self.cfg
        self.reminder.schedule(cfg.snooze_minutes * 60)
        logger.info("Reminder snoozed for %d minutes", cfg.snooze_minutes)

    def _open_settings(self, _icon, _item):
        if sys.platform.startswith("win"):
            os.startfile(str(CONFIG_PATH))  # noqa: S606
        else:
            subprocess.run(["xdg-open", str(CONFIG_PATH)], check=False)

    def _restore_reminder_on_start(self):
        """If still clocked in from a previous session, restore the reminder."""
        last = read_last_event(HISTORY_PATH)
        if last and last.action == "IN" and last.status == "success":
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
