"""Application configuration stored as plain JSON.

NOTE: credentials are stored in plain text by design choice. The file is
git-ignored. Anyone with read access to config.json can read the password.
"""
import json
from dataclasses import dataclass, asdict
from pathlib import Path

DEFAULT_CONFIG = {
    "url": "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm",
    "username": "",
    "password": "",
    "work_duration_minutes": 480,
    "reminder_lead_minutes": 0,
    "snooze_minutes": 10,
    "status_refresh_minutes": 60,
    "clock_in_reminder": True,
    "headless": True,
}


@dataclass
class AppConfig:
    url: str
    username: str
    password: str
    work_duration_minutes: int
    reminder_lead_minutes: int
    snooze_minutes: int
    status_refresh_minutes: int
    clock_in_reminder: bool
    headless: bool


def load_config(path: Path) -> AppConfig:
    """Load config from `path`. Create it with defaults if missing.

    Any keys absent from the file are filled from DEFAULT_CONFIG.
    """
    path = Path(path)
    if not path.exists():
        cfg = AppConfig(**DEFAULT_CONFIG)
        save_config(path, cfg)
        return cfg

    raw = json.loads(path.read_text(encoding="utf-8"))
    merged = {**DEFAULT_CONFIG, **raw}
    # Keep only known keys so an unexpected key cannot break the dataclass.
    merged = {k: merged[k] for k in DEFAULT_CONFIG}
    return AppConfig(**merged)


def save_config(path: Path, cfg: AppConfig) -> None:
    """Write `cfg` to `path` as pretty-printed JSON."""
    path = Path(path)
    path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
