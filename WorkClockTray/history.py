"""Local CSV log of clock-in/out events."""
import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_HEADER = ["timestamp", "action", "status"]


@dataclass
class ClockEvent:
    timestamp: datetime
    action: str  # "IN" or "OUT"
    status: str  # e.g. "success"


def append_event(path: Path, event: ClockEvent) -> None:
    """Append one event as a CSV row, writing the header for a new file."""
    path = Path(path)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(_HEADER)
        writer.writerow([event.timestamp.isoformat(), event.action, event.status])


def read_last_event(path: Path) -> ClockEvent | None:
    """Return the most recent event, or None if there is no history."""
    path = Path(path)
    if not path.exists():
        return None
    with path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    data_rows = [r for r in rows if r and r != _HEADER]
    if not data_rows:
        return None
    ts, action, status = data_rows[-1]
    return ClockEvent(datetime.fromisoformat(ts), action, status)


def current_state(path: Path) -> str:
    """Return 'IN' if currently clocked in, else 'OUT'."""
    last = read_last_event(path)
    if last is not None and last.action == "IN" and last.status == "success":
        return "IN"
    return "OUT"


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
