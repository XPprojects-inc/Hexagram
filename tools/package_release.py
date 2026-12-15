"""Build a shareable release from a clean Git checkout. No credentials or local APK."""

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)


def check(ok, error):
    if not ok:
        raise SystemExit(error)


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf8").strip()


def main():
    check(not git("status", "--porcelain"), "Commit changes before packaging.")
    version = Path("README.md").read_text("utf8").splitlines()[0].split()[-1]
    files = git("ls-files", "-z").strip(chr(0)).split(chr(0))
    for name in files:
        check(
            not name.endswith(
                (
                    ".hga",
                    "hexagram_config.dll",
                    "libhexagram_config.so",
                    ".dpapi",
                    ".session",
                    ".hgv",
                    ".jks",
                    ".keystore",
                    ".env",
                    "local.properties",
                )
            ),
            f"Unexpected tracked file: {name}",
        )
    dist = ROOT / "dist"
    ui = Path("web/index.html").read_bytes()
    check(version.encode() in ui, "Stale UI version")
    with (
        ZipFile(dist / "Hexagram-Android-portable.apk") as apk,
        ZipFile(dist / "Hexagram-Windows-x64.zip") as win,
    ):
        check(apk.testzip() is None and win.testzip() is None, "Archive error")
        for archive in [apk, win]:
            check(
                not any(name.endswith((".hga", "hexagram_config.dll", "libhexagram_config.so"))
                        for name in archive.namelist()),
                "App-specific build in portable release",
            )
        check(
            win.read("Hexagram/_internal/web/index.html") == apk.read("assets/index.html") == ui,
            "UI mismatch",
        )
        check(win.read("Hexagram/README.md") == Path("README.md").read_bytes(), "Rebuild Windows")
        for asset in [Path("ui/rain.webp"), *Path("docs").rglob("*")]:
            if asset.is_file():
                check(win.read(f"Hexagram/{asset.as_posix()}") == asset.read_bytes(), f"Stale {asset}")
        check(
            win.read("Hexagram/Hexagram.exe")
            == (dist / version / "Hexagram/Hexagram.exe").read_bytes(),
            "Stale EXE",
        )
    folder = dist / ("v" + version)
    folder.mkdir(exist_ok=True)
    subprocess.run(
        [
            "git",
            "archive",
            "--format=zip",
            "--prefix=Hexagram/",
            "--output",
            str(folder / "Hexagram-Source.zip"),
            "HEAD",
        ],
        check=True,
    )
    shutil.copyfile(folder / "Hexagram-Source.zip", dist / "Hexagram-Source.zip")
    artifacts = [folder / "Hexagram-Source.zip"]
    for name in [
        "Hexagram-Windows-x64.zip",
        "Hexagram-Android-portable.apk",
        "Hexagram-Unslop.html",
    ]:
        target = folder / name
        shutil.copyfile(dist / name, target)
        artifacts.append(target)

    def hashes(paths):
        return "".join(
            hashlib.sha256(p.read_bytes()).hexdigest() + "  " + p.name + "\n" for p in paths
        )

    (folder / "SHA256SUMS.txt").write_text(hashes(artifacts), encoding="ascii")
    (dist / "SHA256SUMS.txt").write_text(
        hashes([*artifacts, dist / "Hexagram-Android.apk"]), encoding="ascii"
    )
    print(version, git("rev-parse", "--short", "HEAD"), folder)
    print(hashes(artifacts))


if __name__ == "__main__":
    main()
