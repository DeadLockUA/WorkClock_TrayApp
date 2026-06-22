import notifier


def test_notify_calls_backend(monkeypatch):
    calls = []
    monkeypatch.setattr(
        notifier, "_backend",
        lambda title, message, buttons, on_click: calls.append((title, message)),
    )
    notifier.notify("Hi", "Body")
    assert calls == [("Hi", "Body")]


def test_notify_forwards_all_arguments(monkeypatch):
    captured = {}
    def fake(title, message, buttons, on_click):
        captured.update(title=title, message=message, buttons=buttons, on_click=on_click)
    monkeypatch.setattr(notifier, "_backend", fake)
    cb = lambda *a: None
    notifier.notify("Hi", "Body", buttons=["OK"], on_click=cb)
    assert captured == {"title": "Hi", "message": "Body", "buttons": ["OK"], "on_click": cb}


def test_notify_swallows_backend_errors(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("toast failed")

    monkeypatch.setattr(notifier, "_backend", boom)
    # Must not raise.
    notifier.notify("Hi", "Body")
