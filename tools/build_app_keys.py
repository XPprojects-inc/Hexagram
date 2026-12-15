"""Build app-specific libraries outside the source tree, with no secrets in arguments."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "build" / "configured"
ANDROID_TARGETS = {
    "arm64-v8a": "aarch64-linux-android26",
    "armeabi-v7a": "armv7a-linux-androideabi26",
    "x86_64": "x86_64-linux-android26",
}


def record(api_id, api_hash):
    if not re.fullmatch("[1-9][0-9]{0,9}", str(api_id)) or int(api_id) >= 2**31:
        raise ValueError("Invalid Telegram API ID")
    if not re.fullmatch("[a-fA-F0-9]{32}", api_hash):
        raise ValueError("Invalid Telegram API Hash")
    data = struct.pack(">I16s", int(api_id), bytes.fromhex(api_hash))
    return data + hashlib.sha256(data).digest()


def read_record():
    import win32crypt

    path = Path(os.environ["LOCALAPPDATA"]) / "Hexagram" / "appkeys.dpapi"
    if not path.is_file():
        raise SystemExit("Run tools/provision.ps1 first.")
    values = json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])
    return record(values["apiId"], values["apiHash"])


def compile_library(data, dest, compiler, flags):
    # Only compiler stdin sees these constants. Never log input or diagnostics
    # which may include the generated source line.
    source = (ROOT / "tools" / "app_keys.c").read_text("utf8")
    left = os.urandom(len(data))
    right = bytes(a ^ b for a, b in zip(data, left))
    source = source.replace("FIRST_SHARE", ",".join(map(str, left)))
    source = source.replace("SECOND_SHARE", ",".join(map(str, right)))
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(".tmp")
    result = subprocess.run(
        [str(compiler), "-x", "c", "-", "-shared", "-Os", "-s", *flags, "-o", str(temp)],
        input=source.encode("utf8"), capture_output=True,
    )
    if result.returncode:
        raise SystemExit(f"Could not build {dest.name}. Check {compiler} and its toolchain.")
    binary = temp.read_bytes()
    if data[:20] in binary or data[4:20].hex().encode() in binary:
        raise SystemExit("Unmasked application configuration")
    temp.replace(dest)


def android_compiler():
    ndk = os.getenv("ANDROID_NDK_HOME")
    if ndk:
        root = Path(ndk)
    else:
        sdk = os.getenv("ANDROID_HOME") or Path(os.environ["LOCALAPPDATA"]) / "Android/sdk"
        roots = [p for p in (Path(sdk) / "ndk").glob("*") if re.fullmatch(r"[0-9.]+", p.name)]
        if not roots:
            raise SystemExit("Install Android NDK or set ANDROID_NDK_HOME.")
        root = max(roots, key=lambda p: tuple(map(int, p.name.split("."))))
    return root / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang.exe"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=("windows", "android", "both"))
    args = parser.parse_args()
    data = read_record()
    clang = android_compiler()
    if args.target in ("windows", "both"):
        compile_library(data, OUTPUT / "hexagram_config.dll", clang, [
            "--target=x86_64-w64-mingw32", "-ffreestanding", "-fuse-ld=lld",
            "-nostdlib", "-Wl,--entry,DllMainCRTStartup",
        ])
    if args.target in ("android", "both"):
        for abi, target in ANDROID_TARGETS.items():
            compile_library(
                data, OUTPUT / "android" / abi / "libhexagram_config.so", clang,
                ["--target=" + target, "-fPIC", "-fvisibility=hidden", "-Wl,-z,max-page-size=16384"],
            )
    print("Configured login libraries built. Do not treat embedded credentials as secret.")


if __name__ == "__main__":
    main()
