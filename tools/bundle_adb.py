"""Refresh the two vendored ADB clients from pinned Android Platform Tools archives."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "37.0.3"
ARCHIVES = {
    "linux-x86_64": (
        "linux",
        "214548146cadb2ca3508143d8a1d4be4c59de5bb837253e3ede89ed74cf450d1",
        ("adb",),
    ),
    "windows": (
        "win",
        "89d108360a3bf2924d3bea837239edaccc22fd6ff5befd3787c4348a9fe4f09d",
        ("adb.exe", "AdbWinApi.dll", "AdbWinUsbApi.dll"),
    ),
}


def bundle(cache, output):
    for platform, (suffix, checksum, files) in ARCHIVES.items():
        name = f"platform-tools_r{VERSION}-{suffix}.zip"
        path = cache / name
        source = path
        if not path.exists():
            url = "https://dl.google.com/android/repository/" + name
            source = path.with_suffix(".part")
            with (
                urllib.request.urlopen(url, timeout=60) as src,
                source.open("wb") as dst,
            ):
                shutil.copyfileobj(src, dst)
        if hashlib.sha256(source.read_bytes()).hexdigest() != checksum:
            raise ValueError(f"SHA-256 mismatch for {name}")
        if source != path:
            source.replace(path)
        folder = output / platform
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path) as archive:
            for filename in (*files, "NOTICE.txt", "source.properties"):
                target = folder / filename
                contents = archive.read("platform-tools/" + filename)
                if not target.is_file() or target.read_bytes() != contents:
                    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
                        tmp.write(contents)
                    Path(tmp.name).replace(target)
                target.chmod(0o755 if filename in ("adb", "adb.exe") else 0o644)
        print(f"ADB {VERSION} -> {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache", type=Path, help="Directory containing the platform-tools ZIP files"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        cache = args.cache or Path(temp)
        cache.mkdir(parents=True, exist_ok=True)
        bundle(cache, ROOT / "vendor/adb")
