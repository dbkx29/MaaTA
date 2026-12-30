"""Build the portable Windows x64 application from verified upstream archives."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = "MaaTaobaoAssistant-windows-x64"


def dependencies(cache, platform="windows"):
    lock = json.loads(
        Path(__file__).with_name(f"{platform}.lock.json").read_text(encoding="utf-8")
    )
    for name, pin in lock.items():
        path = cache / name
        if not path.is_file():
            print(f"Downloading {name}", flush=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(".part")
            with (
                urllib.request.urlopen(pin["url"], timeout=120) as src,
                part.open("wb") as dst,
            ):
                shutil.copyfileobj(src, dst)
            source = part
        else:
            source = path
        if sha256(source) != pin["sha256"]:
            raise ValueError(f"Invalid SHA-256 for {source}")
        if source != path:
            source.replace(path)
        yield path


def sha256(path):
    checksum = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def runtime(folder, cache):
    python = folder / "runtime"
    maa = folder / "maafw"
    site = python / "Lib/site-packages"
    for path in dependencies(cache):
        with zipfile.ZipFile(path) as z:
            if path.name == "mxu-win.zip":
                z.extract("mxu.exe", folder)
                (folder / "docs/MXU-LICENSE").write_bytes(z.read("LICENSE"))
            elif path.name.startswith("python-"):
                z.extractall(python)
                (python / "python313._pth").write_text(
                    "python313.zip\n.\nLib/site-packages\n../maafw\n..\nimport site\n",
                    encoding="ascii",
                )
            elif path.name.startswith("msvc_runtime-"):
                for member in z.namelist():
                    if (
                        member.endswith(".dll")
                        and "/data/" in member
                        and "/Scripts/" not in member
                    ):
                        (python / Path(member).name).write_bytes(z.read(member))
                    elif member.endswith("/licenses/LICENSE"):
                        (folder / "docs/MSVC-LICENSE").write_bytes(z.read(member))
            elif path.name.lower().startswith(("maafw-", "maaagentbinary-")):
                # MXU and the embedded Python interpreter share one native runtime.
                z.extractall(maa)
            else:
                z.extractall(site)
    for f in (maa / "maa/bin").iterdir():
        f.rename(maa / f.name)
    (maa / "maa/bin").rmdir()


def stage_project(folder, platform):
    folder.mkdir(parents=True)
    windows = platform == "windows"
    specific = ("run.cmd", "Start.cmd", "data/README.md") if windows else ()
    for filename in (
        *specific,
        "LICENSE",
        "README.md",
        "vendor/adb/README.md",
        "tools/extract_cart_items.py",
        f"tools/{platform}.lock.json",
        "docs/MXU.md",
        "resource/default_pipeline.json",
    ):
        dest = folder / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, dest)
    for name in (
        "src",
        "docs/licenses",
        "vendor/adb/windows" if windows else "vendor/adb/linux-x86_64",
        "resource/pipeline",
        "resource/model/ocr/ppocr_v6/small",
        "tests/fixtures",
    ):
        shutil.copytree(
            ROOT / name,
            folder / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    config = json.loads((ROOT / "interface.json").read_text(encoding="utf-8"))
    config["agent"]["child_exec"] = (
        "./runtime/python.exe" if windows else "./runtime/bin/python3"
    )
    config["agent"]["child_args"] = ["-X", "utf8", "-u", "-m", "src.agent"]
    (folder / "interface.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def stage(folder, cache):
    stage_project(folder, "windows")
    runtime(folder, cache)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "cache/windows")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output) as work:
        stage(Path(work) / APP, args.cache)
        archive = shutil.make_archive(str(Path(work) / APP), "zip", work, APP)
        target = args.output / (APP + ".zip")
        Path(archive).replace(target)
        target.with_suffix(".zip.sha256").write_text(
            f"{sha256(target)}  {target.name}\n", encoding="ascii"
        )
        print(target)


if __name__ == "__main__":
    main()
