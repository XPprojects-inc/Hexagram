"""Windows WebView2 host. The UI is loaded from memory with no HTTP server."""

from pathlib import Path
import base64
import ctypes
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
        if getattr(sys, "frozen", False) and (ROOT / "hexagram_config.dll").is_file():
            return "bundled"
        return "windows" if self.path.with_name("appkeys.dpapi").exists() else ""

    def credentials(self, _pin):
        if self.provisioning() == "bundled":
            config = ctypes.CDLL(str(ROOT / "hexagram_config.dll")).hexagram_config
            config.argtypes = [ctypes.POINTER(ctypes.c_ubyte)]
            config.restype = None
            buf = (ctypes.c_ubyte * 52)()
            try:
                config(buf)
                return base64.b64encode(buf).decode("ascii")
            finally:
                ctypes.memset(buf, 0, len(buf))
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

    def _show_mini(self, form):
        form.Show(webview.windows[0].native)

    def _navigate_mini(self, core, url):
        core.Navigate(url)

    def openMini(self, url, domain):
        # Use an independent Edge control without a pywebview API.
        from System import Action, Uri
        from System.Windows.Forms import Form, DockStyle
        from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties

        def show():
            old = getattr(self, "mini", None)
            if old and not old.IsDisposed:
                old.Close()
            form = Form()
            form.Width, form.Height = 490, 780
            form.Text = "Hexagram · " + domain
            browser = WebView2()
            props = CoreWebView2CreationProperties()
            props.UserDataFolder = str(self.path.parent / "MiniApps")
            props.IsInPrivateModeEnabled = True
            browser.CreationProperties = props
            browser.Dock = DockStyle.Fill
            browser.AllowExternalDrop = False

            def restrict(sender, args):
                target = Uri(args.Uri)
                if str(target.Scheme) != "https" or target.UserInfo:
                    args.Cancel = True
                else:
                    form.Text = "Hexagram · " + str(target.IdnHost)

            def deny_popup(sender, args):
                args.Handled = True

            def deny_download(sender, args):
                args.Cancel = True

            def ready(sender, args):
                if not args.IsSuccess:
                    form.Close()
                    return
                core = sender.CoreWebView2
                core.Settings.AreHostObjectsAllowed = False
                core.Settings.AreDevToolsEnabled = False
                core.Settings.AreDefaultContextMenusEnabled = False
                core.NewWindowRequested += deny_popup
                core.DownloadStarting += deny_download

                def event(sender, args):
                    try:
                        if args.TryGetWebMessageAsString() == "web_app_close":
                            form.Close()
                    except Exception:
                        pass

                core.WebMessageReceived += event
                core.AddScriptToExecuteOnDocumentCreatedAsync(
                    'window.TelegramWebviewProxy={postEvent:function(name){if(name==="web_app_close")chrome.webview.postMessage(name)}}'
                )
                self._navigate_mini(core, url)

            browser.NavigationStarting += restrict
            browser.CoreWebView2InitializationCompleted += ready
            form.Controls.Add(browser)
            self.mini = form
            self._show_mini(form)
            browser.EnsureCoreWebView2Async(None)

        webview.windows[0].native.Invoke(Action(show))

    def miniVisible(self):
        return bool(getattr(self, "mini", None) and not self.mini.IsDisposed)

    def closeMini(self):
        if self.miniVisible():
            from System import Action

            if webview.windows and webview.windows[0].native.IsHandleCreated:
                webview.windows[0].native.BeginInvoke(Action(self.mini.Close))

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
        url="https://hexagram.invalid/index.html",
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
        if initial and url == "https://hexagram.invalid/index.html":
            initial = False
            return
        args.Cancel = True

    def init():
        native = window.native
        native.webview.AllowExternalDrop = False
        native.webview.NavigationStarting += protect
        from Microsoft.Web.WebView2.Core import CoreWebView2HostResourceAccessKind

        default_load = native.browser.load_url

        def local_page(url):
            if url != "https://hexagram.invalid/index.html":
                raise ValueError("Unknown main page")
            native.webview.CoreWebView2.SetVirtualHostNameToFolderMapping(
                "hexagram.invalid", str(ROOT / "web"), CoreWebView2HostResourceAccessKind.Deny
            )
            default_load(url)

        native.browser.load_url = local_page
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
