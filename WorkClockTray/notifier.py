"""Windows toast notifications. All failures are logged and swallowed."""
import logging

logger = logging.getLogger(__name__)


def _backend(title: str, message: str, buttons, on_click) -> None:
    """Send the actual toast via win11toast. Separated for testability."""
    from win11toast import toast

    kwargs = {}
    if buttons is not None:
        kwargs["buttons"] = list(buttons)
    if on_click is not None:
        kwargs["on_click"] = on_click
    toast(title, message, **kwargs)


def notify(title: str, message: str, buttons=None, on_click=None) -> None:
    """Show a toast. Never raises — a failed notification must not crash the app."""
    try:
        _backend(title, message, buttons, on_click)
    except Exception:  # noqa: BLE001 - notifications are best-effort
        logger.exception("Failed to show notification: %s / %s", title, message)
