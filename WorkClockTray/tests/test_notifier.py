import notifier


def test_notify_calls_backend(monkeypatch):
    calls = []
    monkeypatch.setattr(
        notifier, "_backend",
        lambda title, message, buttons, on_click: calls.append((title, message)),
    )
    notifier.notify("Hi", "Body")
    assert calls == [("Hi", "Body")]


def test_notify_swallows_backend_errors(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("toast failed")

    monkeypatch.setattr(notifier, "_backend", boom)
    # Must not raise.
    notifier.notify("Hi", "Body")
