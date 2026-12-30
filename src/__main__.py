"""Cross-platform entry point for the project launchers."""

import json
import os
import subprocess
import sys

from .adb import ROOT, adb_executable, configure_path


def migrate_mxu_config(root=ROOT):
    """MXU keys the settings file by interface name. Preserve both versions."""
    old = root / "config/mxu-MaaTaobaoAssistant.json"
    new = root / "config/mxu-MaaTA.json"
    if new.exists() or not old.is_file():
        return
    try:
        data = old.read_bytes()
        if not isinstance(json.loads(data), dict):
            return
        with new.open("xb") as settings:
            settings.write(data)
    except (FileExistsError, ValueError):
        return


def launch():
    command = sys.argv[1] if len(sys.argv) > 1 else "all"
    if command == "--version":
        meta = json.loads((ROOT / "interface.json").read_text(encoding="utf-8"))
        print(meta["name"], meta["version"])
        return 0
    if command == "self-test":
        from .run_hello import main

        subprocess.run([adb_executable(), "version"], check=True)
        return main()
    if command == "report":
        from .report import main

        del sys.argv[1]
        return main()
    if command == "adb":
        return subprocess.run([adb_executable(), *sys.argv[2:]]).returncode
    if command == "gui":
        configure_path()
        migrate_mxu_config()
        mxu = ROOT / ("mxu.exe" if sys.platform == "win32" else "mxu")
        if not mxu.is_file():
            raise RuntimeError(f"缺少 {mxu.name}，请使用对应系统的完整版本")
        args = [str(mxu), *sys.argv[2:]]
        if sys.platform == "win32":
            return subprocess.run(args, cwd=ROOT).returncode
        os.execv(mxu, args)
    from .main import main

    return main()


if __name__ == "__main__":
    try:
        raise SystemExit(launch())
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1) from exc
