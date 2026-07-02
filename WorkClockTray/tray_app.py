"""System-tray entry point for Work Clock Tray.

Tray menu: Clock In / Clock Out / Status / Settings / Quit.
Clock actions run on a worker thread so the tray stays responsive.
"""
import logging
import os
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw
import pystray

from config import load_config
from history import append_event, current_state, read_last_event, ClockEvent, clocked_in_today
from reminder import compute_delay_seconds, ReminderScheduler
from clock_client import perform_toggle, read_status, ClockStatus
from notifier import notify
from status_sync import reconcile, should_remind_clock_in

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


def build_clockout_label(clock_in_time: datetime | None, work_duration_minutes: int) -> str | None:
    """Return 'Rec. clock-out: HH:MM' if clock_in_time is known, else None."""
    if clock_in_time is None:
        return None
    clockout = clock_in_time + timedelta(minutes=work_duration_minutes)
    return f"Rec. clock-out: {clockout.strftime('%H:%M')}"


def build_status_text(state: str, last_action_time: datetime | None) -> str:
    """Build the disabled 'Status' menu label."""
    if state == "IN" and last_action_time is not None:
        return f"Status: clocked IN since {last_action_time.strftime('%H:%M')}"
    return "Status: clocked OUT"


def status_text_from_status(status) -> str | None:
    """Build the Status label from a ClockStatus, or None if it can't provide one."""
    if status and status.success and status.state:
        if status.state == "IN":
            t = status.clock_in_time.strftime("%H:%M") if status.clock_in_time else "?"
            return f"Status: clocked IN since {t}"
        return "Status: clocked OUT"
    return None


def toggle_label(state) -> str:
    """Label for the single toggle item: shows the action a click will perform."""
    return "Clock Out" if state == "IN" else "Clock In"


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
        # Read/written across the timer, clock, and menu threads; relies on
        # CPython atomic attribute rebind (safe for a single-user tray app).
        self._last_status = None       # latest successful ClockStatus
        self._status_timer = None      # repeating poll timer
        self._auto_clockout_timer: threading.Timer | None = None
        self._auto_clockout_time: datetime | None = None
        self.reminder = ReminderScheduler(on_fire=self._on_reminder)
        self.icon = pystray.Icon("WorkClock", _make_icon_image(), "Work Clock")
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

    def _refresh_menu(self):
        """Re-render the tray menu so dynamic labels reflect current state.

        Required on Windows: pystray bakes the callable menu labels into the
        native menu and only re-evaluates them on update_menu(). Without this,
        the tray keeps showing the labels from when the menu was first built
        (e.g. "Clock In"/"Status: clocked OUT") even after a successful toggle.
        Best-effort: a menu-refresh failure must never break a clock action.
        """
        try:
            self.icon.update_menu()
        except Exception:  # noqa: BLE001
            logger.exception("Failed to refresh tray menu")

    # ----- menu callbacks -----
    def _status_label(self, _item) -> str:
        text = status_text_from_status(self._last_status)
        if text is not None:
            return text
        last = read_last_event(HISTORY_PATH)
        state = current_state(HISTORY_PATH)
        return build_status_text(state, last.timestamp if last else None)

    def _clockout_visible(self, _item) -> bool:
        if self._last_status and self._last_status.success and self._last_status.state:
            return self._last_status.state == "IN"
        return current_state(HISTORY_PATH) == "IN"

    def _clockout_label(self, _item) -> str:
        clock_in_time = None
        if self._last_status and self._last_status.success and self._last_status.clock_in_time:
            clock_in_time = self._last_status.clock_in_time
        else:
            last = read_last_event(HISTORY_PATH)
            if last and last.action == "IN":
                clock_in_time = last.timestamp
        label = build_clockout_label(clock_in_time, self.cfg.work_duration_minutes)
        return label or "Rec. clock-out: ?"

    def _auto_clockout_label(self, _item) -> str:
        if self._auto_clockout_time is not None:
            return f"Auto Clock Out {self._auto_clockout_time.strftime('%H:%M')}"
        return "Auto Clock Out"

    def _auto_clockout_checked(self, _item) -> bool:
        return self._auto_clockout_time is not None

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
            elif result.action != "OUT":
                notify("Work Clock", "Auto clock-out cancelled: already clocked out")
                logger.warning("Auto clock-out: toggle resulted in %s, expected OUT", result.action)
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

    def _auto_clockout_clicked(self, _icon, _item) -> None:
        if self._auto_clockout_time is not None:
            self._disarm_auto_clockout()
        else:
            threading.Thread(target=self._show_auto_clockout_dialog, daemon=True).start()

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
        root.update_idletasks()
        window_width = root.winfo_width()
        window_height = root.winfo_height()
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        x = max(0, screen_width - window_width - 10)
        y = max(0, screen_height - window_height - 50)
        root.geometry(f"+{x}+{y}")
        root.mainloop()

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
            # self.cfg may be read concurrently by the reminder Timer thread;
            # single-writer atomic rebind is safe enough for a single-user tray app.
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
                if self._auto_clockout_timer is not None:
                    self._auto_clockout_timer.cancel()
                self._auto_clockout_timer = None
                self._auto_clockout_time = None
            self._refresh_menu()  # state changed -> update the tray labels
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
            self._refresh_menu()  # reflect the freshly-read state in the tray labels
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
        if self._status_timer is not None:
            self._status_timer.cancel()
        self._status_timer = threading.Timer(minutes * 60, self._status_poll_tick)
        self._status_timer.daemon = True
        self._status_timer.start()

    def _status_poll_tick(self):
        try:
            self._poll_status()
        finally:
            try:
                self._schedule_status_poll()  # re-arm (picks up an edited interval)
            except Exception:  # noqa: BLE001
                logger.exception("Failed to re-arm status poll")

    def _clock_in_from_toast(self, *_args):
        """Clock In button on the startup reminder toast -> run the toggle."""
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
        if self._status_timer is not None:
            self._status_timer.cancel()
        if self._auto_clockout_timer is not None:
            self._auto_clockout_timer.cancel()
        self.icon.stop()

    def run(self):
        if not self._poll_status():
            self._restore_reminder_on_start()  # fallback when the page is unreachable
        self._maybe_remind_clock_in()
        self._schedule_status_poll()
        self.icon.run()


def main():
    WorkClockApp().run()


if __name__ == "__main__":
    main()
