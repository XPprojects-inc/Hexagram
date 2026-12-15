"""Collect the license notices shipped with dependencies into the app assets."""

import importlib.metadata as md
from pathlib import Path
import sys

lines = [
    "Hexagram 0.5.1 / Third-party notices",
    "Unofficial Telegram client. No affiliation with Telegram, exteraGram, AyuGram or MawGram.",
    "Android runtime: Chaquopy 17.2.0, https://chaquo.com/chaquopy/",
    "NTgCalls 3.0.7, https://github.com/pytgcalls/ntgcalls",
    "Windows runtime: Microsoft Edge WebView2, https://developer.microsoft.com/microsoft-edge/webview2/",
]


def add(name, file):
    lines.extend(["\n---- " + name + " ----\n", Path(file).read_text("utf8", errors="replace")])


for name in ["manrope", "lucide-static"]:
    add(
        name,
        "node_modules/"
        + ("@fontsource-variable/" if name == "manrope" else "")
        + name
        + "/LICENSE",
    )
add("lottie-web", "node_modules/lottie-web/LICENSE.md")
add("libsndfile", Path(sys.prefix) / "Lib/site-packages/_soundfile_data/COPYING")
add("Python", Path(sys.base_prefix) / "LICENSE.txt")
for name in (
    "sounddevice soundfile numpy ntgcalls telethon qrcode pyaes rsa pyasn1 certifi pywebview bottle pywin32 pillow "
    "pythonnet clr-loader cffi pycparser typing_extensions"
).split():
    files = [
        p
        for p in md.files(name)
        if ".dist-info/" in str(p)
        and (p.name.lower().startswith("license") or p.name == "THIRD_PARTY_NOTICES.md")
    ]
    for file in files:
        add(name + " " + md.version(name), file.locate())
lines.append("proxy_tools 0.1.0 by Jonathan Tushman, MIT, https://github.com/jtushman/proxy_tools")
Path("web").mkdir(exist_ok=True)
Path("web/THIRD_PARTY.txt").write_text("\n".join(lines), encoding="utf8")
