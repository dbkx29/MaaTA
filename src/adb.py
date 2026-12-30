"""Select the project ADB client and pass the same location to MaaToolkit."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def bundled_adb(root=ROOT, system=None, machine=None) -> Path | None:
    system = system or sys.platform
    vendor = root / "vendor" / "adb"
    if system == "win32":
        return vendor / "windows" / "adb.exe"
    if system == "linux" and (machine or platform.machine()).lower() in (
        "x86_64",
        "amd64",
    ):
        return vendor / "linux-x86_64" / "adb"
    return None


def adb_executable() -> str:
    path = bundled_adb()
    if path and path.is_file():
        if not os.access(path, os.X_OK):
            raise RuntimeError(f"内置 ADB 缺少执行权限，请执行 chmod +x {path}")
        return str(path)
    installed = shutil.which("adb")
    if installed:
        return installed
    raise RuntimeError(
        "找不到可用的 ADB，请检查 vendor/adb 或安装适配当前系统的 platform-tools"
    )


def configure_path() -> str:
    # MaaToolkit searches PATH in the MXU process, before the Agent is started.
    # Do not modify the user's shell or system settings.
    path = adb_executable()
    os.environ["PATH"] = os.pathsep.join(
        filter(None, (str(Path(path).parent), os.getenv("PATH")))
    )
    return path


def adb_output(args: list[str], timeout: float) -> str:
    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        timeout=timeout,
    )
    if result.returncode:
        raise RuntimeError(
            f"ADB 命令失败，{result.stderr.strip() or result.returncode}"
        )
    return result.stdout
