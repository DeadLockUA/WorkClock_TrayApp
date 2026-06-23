from pathlib import Path

from config import AppConfig, load_config, save_config


def test_load_creates_defaults_when_missing(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)

    assert path.exists()
    assert cfg.url == "https://hosted.softworks.com/luxoft/SwFed/Clockwise/Ess.htm"
    assert cfg.work_duration_minutes == 480
    assert cfg.reminder_lead_minutes == 0
    assert cfg.snooze_minutes == 10
    assert cfg.headless is True
    assert cfg.username == ""
    assert cfg.password == ""


def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)
    cfg.username = "alice"
    cfg.password = "secret"
    cfg.work_duration_minutes = 450
    save_config(path, cfg)

    reloaded = load_config(path)
    assert reloaded.username == "alice"
    assert reloaded.password == "secret"
    assert reloaded.work_duration_minutes == 450


def test_missing_keys_filled_from_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"username": "bob"}', encoding="utf-8")

    cfg = load_config(path)
    assert cfg.username == "bob"
    assert cfg.snooze_minutes == 10  # filled from defaults


def test_status_refresh_minutes_default(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)
    assert cfg.status_refresh_minutes == 60


def test_clock_in_reminder_default(tmp_path):
    path = tmp_path / "config.json"
    cfg = load_config(path)
    assert cfg.clock_in_reminder is True
