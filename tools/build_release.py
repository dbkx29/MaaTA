"""Create the Windows AMD64 executable and the Linux x86_64 AppImage on Linux."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

if __package__:
    from . import build_windows as win
    from .bundle_adb import bundle
else:
    import build_windows as win
    from bundle_adb import bundle

ROOT = win.ROOT
PACK = ROOT / "packaging"
VERSION = json.loads((ROOT / "interface.json").read_text(encoding="utf-8"))["version"]
NAME = f"MaaTaobaoAssistant-v{VERSION}"


def windows(work, cache, target):
    win.stage(work / win.APP, cache)
    archive = Path(shutil.make_archive(str(work / "bundle"), "zip", work, win.APP))
    shutil.copyfile(PACK / "launcher_windows.go", work / "launcher_windows.go")
    env = dict(
        os.environ, CGO_ENABLED="0", GOARCH="amd64", GOAMD64="v1", GOOS="windows"
    )
    subprocess.run(
        [
            "go",
            "build",
            "-trimpath",
            "-buildvcs=false",
            "-ldflags",
            f"-s -w -H=windowsgui -X main.buildID={win.sha256(archive)}",
            "-o",
            "launcher.exe",
            "launcher_windows.go",
        ],
        cwd=work,
        env=env,
        check=True,
    )
    (work / "launcher.exe").replace(target)


def linux_runtime(work, app, cache):
    maa = app / "maafw"
    site = app / "runtime/lib/python3.13/site-packages"
    # Extract Python first. Only signed-off tarballs and wheels from the lockfile
    # are used. Re-use the same native libraries in the CLI, MXU and its Agent.
    archives = list(win.dependencies(cache, "linux"))
    for path in archives:
        if path.name.startswith("cpython-"):
            with tarfile.open(path) as archive:
                archive.extractall(work, filter="data")
            (work / "python").rename(app / "runtime")
        elif path.name.startswith("MXU-"):
            with tarfile.open(path) as archive:
                for member, dest in [
                    ("./mxu", app / "mxu"),
                    ("./LICENSE", app / "docs/MXU-LICENSE"),
                ]:
                    with archive.extractfile(member) as src, dest.open("wb") as out:
                        shutil.copyfileobj(src, out)
            (app / "mxu").chmod(0o755)
            subprocess.run(["strip", "--strip-unneeded", app / "mxu"], check=True)
        elif path.name == "runtime-x86_64":
            shutil.copyfile(path, work / "appimage-runtime")

    for path in archives:
        if path.suffix == ".whl":
            with zipfile.ZipFile(path) as archive:
                if path.name.lower().startswith("maaagentbinary-"):
                    archive.extractall(maa)
                else:
                    archive.extractall(site)
    for lib in (site / "maa/bin").iterdir():
        lib.rename(maa / lib.name)
    (site / "maa/bin").rmdir()
    (site / "maa/bin").symlink_to(os.path.relpath(maa, site / "maa"))
    # These optional tools reference build-time paths and are not used at runtime.
    for file in (app / "runtime/bin").iterdir():
        if file.name not in ("python", "python3", "python3.13"):
            file.unlink()


def linux(work, cache, target):
    directory = work / "AppDir"
    app = directory / "app"
    win.stage_project(app, "linux")
    linux_runtime(work, app, cache)
    for name in ("AppRun", "maataobaoassistant.desktop", "maataobaoassistant.svg"):
        shutil.copy2(PACK / name, directory / name)
    (directory / ".DirIcon").symlink_to("maataobaoassistant.svg")
    fingerprint = hashlib.sha256()
    for p in sorted(directory.rglob("*")):
        fingerprint.update(p.relative_to(directory).as_posix().encode())
        if p.is_symlink():
            fingerprint.update(os.readlink(p).encode())
        elif p.is_file():
            fingerprint.update(win.sha256(p).encode())
    (directory / "build-id").write_text(
        f"{VERSION}-{fingerprint.hexdigest()[:12]}\n", encoding="ascii"
    )
    output = work / "release.AppImage"
    subprocess.run(
        [
            "mksquashfs",
            directory,
            work / "filesystem",
            "-noappend",
            "-comp",
            "zstd",
            "-b",
            "1M",
            "-Xcompression-level",
            "12",
            "-all-root",
            "-no-progress",
            "-processors",
            "4",
            "-quiet",
        ],
        check=True,
    )
    with output.open("wb") as dst:
        for component in ("appimage-runtime", "filesystem"):
            with (work / component).open("rb") as src:
                shutil.copyfileobj(src, dst)
    output.chmod(0o755)
    output.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "cache/release")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--platform", choices=["all", "linux", "windows"], default="all"
    )
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    args.cache.mkdir(parents=True, exist_ok=True)
    bundle(args.cache.resolve(), ROOT / "vendor/adb")
    files = []
    for builder, suffix in [
        (windows, "windows-amd64.exe"),
        (linux, "linux-x86_64.AppImage"),
    ]:
        if args.platform not in ("all", builder.__name__):
            continue
        dest = output / f"{NAME}-{suffix}"
        with tempfile.TemporaryDirectory(dir=output) as temp:
            builder(Path(temp), args.cache.resolve(), dest)
        files.append(dest)
        print(dest, flush=True)
    if args.platform == "all":
        (output / "SHA256SUMS").write_text(
            "".join(f"{win.sha256(p)}  {p.name}\n" for p in files), encoding="ascii"
        )


if __name__ == "__main__":
    main()
