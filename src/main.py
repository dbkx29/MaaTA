"""Run MXU task entries directly on one authorized Android device."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time

from maa.controller import AdbController
from maa.define import LoggingLevelEnum, MaaAdbInputMethodEnum
from maa.library import Library
from maa.resource import Resource
from maa.tasker import Tasker

from .actions import register
from .adb import adb_executable, adb_output
from .device import ROOT, Stopped

TASKS = {
    "all": ["CartRecognition", "CoinSignIn", "CoinTasks"],
    "cart": ["CartRecognition"],
    "coins": ["CoinSignIn", "CoinTasks"],
    "sign": ["CoinSignIn"],
    "tasks": ["CoinTasks"],
    "pdd": ["LuckyBag"],
    "init": ["InitializeSettings"],
}


def select_device(serial: str | None) -> tuple[str, str]:
    adb = adb_executable()
    output = adb_output([adb, "devices"], timeout=15)
    devices = {}
    for line in output.splitlines():
        address, sep, state = line.partition("\t")
        if sep and address.strip() and state.strip():
            devices[address.strip()] = state.strip()
    if not devices or (serial and serial not in devices):
        raise Stopped("未找到指定设备，请用项目启动脚本执行 adb devices")
    if not serial and len(devices) > 1:
        raise Stopped("检测到多台设备，请用 --serial 指定其中一台")
    serial = serial or next(iter(devices))
    if devices[serial].startswith("no permissions"):
        raise Stopped("当前用户无权访问手机，请检查 Linux USB 设备权限和 udev 规则")
    if devices[serial] != "device":
        raise Stopped(f"设备状态为 {devices[serial]}，请解锁手机并允许 USB 调试")
    return adb, serial


def run(
    task: str, serial: str | None, max_tasks: int | None = None, *, preview=False
) -> int:
    adb, address = select_device(serial)
    Tasker.set_stdout_level(LoggingLevelEnum.Error)
    Tasker.set_log_dir(ROOT / "debug/cli")
    print(
        f"MaaFramework {Library.version()}，正在连接 {address}，ADB {adb}", flush=True
    )
    resource = Resource()
    register(resource)
    if not resource.post_bundle(ROOT / "resource").wait().succeeded:
        raise Stopped("Maa 资源加载失败")
    controller = AdbController(
        adb, address, input_methods=MaaAdbInputMethodEnum.AdbShell
    )
    if not controller.post_connection().wait().succeeded:
        raise Stopped("ADB 连接失败")
    tasker = Tasker()
    if not tasker.bind(resource, controller) or not tasker.inited:
        raise Stopped("Maa 任务初始化失败")
    try:
        for entry in TASKS[task]:
            print(f"开始 {entry}", flush=True)
            override = {}
            if entry == "CoinTasks" and max_tasks is not None:
                override[entry] = {"custom_action_param": {"max_tasks": max_tasks}}
            if entry == "LuckyBag" and preview:
                override[entry] = {"custom_action_param": {"preview": True}}
            job = tasker.post_task(entry, override)
            if job.job_id <= 0:
                raise Stopped(f"无法提交 {entry}，请检查资源和任务名")
            while not job.done:
                time.sleep(0.2)
            if not job.succeeded:
                raise Stopped(f"{entry} 未完成")
    except KeyboardInterrupt:
        tasker.post_stop().wait()
        return 130
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="MaaTA · 购物车记价、淘金币和百亿补贴福袋",
        epilog="gui 打开 MXU，report 查看本地看板，adb devices 列出设备，self-test 离线自检。",
    )
    parser.add_argument(
        "task",
        nargs="?",
        choices=TASKS,
        default="all",
        help="默认 all 记录购物车并完成金币任务。pdd 单独参与一次福袋组队",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="仅用于 pdd，检查福袋入口，不领码、不加入",
    )
    parser.add_argument("--serial", help="adb devices 中的设备序列号")
    parser.add_argument(
        "--max-tasks",
        type=int,
        metavar="次数",
        help="本轮最多访问 0 到 20 次，0 表示只领取现有奖励",
    )
    args = parser.parse_args()
    if args.preview and args.task != "pdd":
        parser.error("--preview 仅适用于 pdd")
    if args.max_tasks is not None:
        if "CoinTasks" not in TASKS[args.task]:
            parser.error("--max-tasks 仅适用于 all、coins、tasks")
        if not 0 <= args.max_tasks <= 20:
            parser.error("--max-tasks 需在 0 到 20 之间")
    try:
        return run(args.task, args.serial, args.max_tasks, preview=args.preview)
    except (subprocess.SubprocessError, OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
