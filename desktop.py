"""Windows WebView2 host. The UI is loaded from memory with no HTTP server."""

from pathlib import Path
import os
import sys
import webbrowser

import webview
import win32api
import win32con
import win32crypt
import win32event
import win32gui

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "core"))
from runtime import Runtime


class Windows:
    def __init__(self):
        folder = Path(os.environ["LOCALAPPDATA"]) / "Hexagram"
        folder.mkdir(exist_ok=True)
        self.path = folder / "accounts.hgv"
        self.hwnd = None
        self.icon = win32gui.LoadImage(
            0,
            str(ROOT / "ui" / "hexagram.ico"),
            win32con.IMAGE_ICON,
            32,
            32,
            win32con.LR_LOADFROMFILE,
        )

    def platform(self):
        return "Windows"

    def recordStart(self):
        import sounddevice

        self.audio = bytearray()

        def collect(data, frames, timing, status):
            if len(self.audio) >= 96000 * 93:
                raise sounddevice.CallbackStop
            self.audio.extend(data)

        self.stream = sounddevice.RawInputStream(
            channels=1, dtype="int16", samplerate=48000, callback=collect
        )
        self.stream.start()

    def recordStop(self):
        import io
        import soundfile

        try:
            self.stream.stop()
            if len(self.audio) < 9600:
                raise ValueError
            target = io.BytesIO()
            with soundfile.SoundFile(
                target, mode="w", samplerate=48000, channels=1, format="OGG", subtype="OPUS"
            ) as f:
                f.buffer_write(bytes(self.audio), "int16")
            return target.getvalue()
        finally:
            self.recordCancel()

    def recordCancel(self):
        if getattr(self, "stream", None):
            self.stream.close()
            self.stream = None
        self.audio = None

    def saveDownload(self, name, data):
        result = webview.windows[0].create_file_dialog(webview.FileDialog.SAVE, save_filename=name)
        if not result:
            return False
        Path(result[0] if isinstance(result, (tuple, list)) else result).write_bytes(data)
        return True

    def provisioning(self):
        return "windows" if self.path.with_name("appkeys.dpapi").exists() else ""

    def credentials(self, _pin):
        data = self.path.with_name("appkeys.dpapi").read_bytes()
        return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1].decode()

    def read(self):
        if not self.path.exists():
            return ""
        return win32crypt.CryptUnprotectData(self.path.read_bytes(), None, None, None, 1)[
            1
        ].decode()

    def save(self, data):
        sealed = win32crypt.CryptProtectData(data.encode(), "Hexagram", None, None, None, 1)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(sealed)
        tmp.replace(self.path)

    def link(self, url):
        webbrowser.open(url)

    def notify(self, title, body):
        if not self.hwnd or self.hwnd == win32gui.GetForegroundWindow():
            return
        flags = win32gui.NIF_ICON | win32gui.NIF_TIP
        win32gui.Shell_NotifyIcon(win32gui.NIM_ADD, (self.hwnd, 1, flags, 0, self.icon, "Hexagram"))
        win32gui.Shell_NotifyIcon(
            win32gui.NIM_MODIFY,
            (
                self.hwnd,
                1,
                win32gui.NIF_INFO,
                0,
                self.icon,
                "Hexagram",
                body,
                5000,
                title,
                win32gui.NIIF_INFO,
            ),
        )


class Api:
    def __init__(self, service):
        self._service = service

    def request(self, raw):
        return self._service.request(raw)


def main():
    mutex = win32event.CreateMutex(None, False, "Local\\HexagramDesktop")
    if win32api.GetLastError() == 183:
        return
    host = Windows()
    runtime = Runtime(host)
    window = webview.create_window(
        "Hexagram",
        html=(ROOT / "web" / "index.html").read_text("utf-8"),
        js_api=Api(runtime),
        width=1190,
        height=800,
        min_size=(420, 560),
        background_color="#1b1819",
        text_select=True,
    )

    initial = True

    def protect(sender, args):
        nonlocal initial
        url = str(args.Uri)
        if initial and (url == "about:blank" or url.startswith("data:text/html")):
            initial = False
            return
        args.Cancel = True

    def init():
        native = window.native
        native.webview.AllowExternalDrop = False
        native.webview.NavigationStarting += protect
        host.hwnd = native.Handle.ToInt64()
        win32gui.SendMessage(host.hwnd, win32con.WM_SETICON, 0, host.icon)
        win32gui.SendMessage(host.hwnd, win32con.WM_SETICON, 1, host.icon)

    window.events.before_show += init
    try:
        webview.start(gui="edgechromium", private_mode=True)
    finally:
        if host.hwnd:
            try:
                win32gui.Shell_NotifyIcon(win32gui.NIM_DELETE, (host.hwnd, 1))
            except Exception:
                pass
        runtime.shutdown()
        win32api.CloseHandle(mutex)


if __name__ == "__main__":
    main()
