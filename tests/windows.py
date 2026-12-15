"""Exercise the real pywebview/DPAPI host with an isolated ephemeral data path."""

import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import desktop

create = desktop.webview.create_window
passed = False


def check(window):
    global passed
    try:
        for i in range(20):
            if window.evaluate_js("!!document.querySelector('[data-a=demo]')"):
                break
            time.sleep(0.15)
        assert window.evaluate_js("!!document.querySelector('#auth')")
        assert window.evaluate_js(
            "window.isSecureContext && !!navigator.mediaDevices && !!window.MediaRecorder"
        )
        from threading import Event

        ready = Event()

        def show(form):
            form.Opacity = 0
            form.ShowInTaskbar = False
            form.Show(window.native)

        def inspect(core, url):
            if not core.Settings.AreHostObjectsAllowed and url == "https://test.invalid/":
                ready.set()

        host._show_mini = show
        host._navigate_mini = inspect
        host.openMini("https://test.invalid/", "test.invalid")
        try:
            assert ready.wait(20)
            assert host.miniVisible()
        finally:
            host.closeMini()
            # closeMini schedules a WinForms operation. Wait for disposal before driving the main view.
            for _ in range(100):
                if not host.miniVisible():
                    break
                time.sleep(0.05)
            assert not host.miniVisible()
        window.evaluate_js("document.querySelector('[data-a=demo]').click()")
        for i in range(60):
            if window.evaluate_js("document.querySelectorAll('.chat').length") == 8:
                break
            time.sleep(0.15)
        window.evaluate_js("document.querySelector('[data-a=page][data-id=settings]').click()")
        window.evaluate_js("document.querySelector('[data-pref=glass]').click()")
        for i in range(60):
            if window.evaluate_js(
                "document.body.matches('.glass.unified') && "
                "getComputedStyle(document.querySelector('.app')).backgroundImage.includes('image/webp')"
            ):
                passed = True
                break
            time.sleep(0.15)
    finally:
        window.destroy()


def hidden(*args, **kwargs):
    window = create(*args, hidden=True, **kwargs)
    window.events.loaded += check
    return window


with tempfile.TemporaryDirectory() as tmp:
    os.environ["LOCALAPPDATA"] = tmp
    host = desktop.Windows()
    host.save("roundtrip-данные")
    assert host.read() == "roundtrip-данные"
    assert b"roundtrip" not in host.path.read_bytes()
    host.path.unlink()
    desktop.webview.create_window = hidden
    # Keep the host test independent of a running installation and its user data.
    from unittest.mock import patch

    create_mutex = desktop.win32event.CreateMutex
    with patch.object(
        desktop.win32event, "CreateMutex", lambda *args: create_mutex(None, False, None)
    ):
        desktop.main()
assert passed
print("WebView2, separate mini app control, DPAPI, native bridge and demo OK")
