"""Maa controller and OCR adapter shared by the command line and the MXU agent."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .adb import adb_output

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "com.taobao.taobao"
BLOCKERS = re.compile(
    r"滑动验证|请完成验证|拖动滑块|安全验证|账号登录|密码登录|短信登录|请输入验证码|操作过于频繁"
    r"|确认支付|确认付款|输入支付密码|同意并授权|是否允许|请求授权|允许打开|请先登录"
)


class Stopped(RuntimeError):
    """An unmet screen precondition or a user stop."""


@dataclass(frozen=True)
class Word:
    text: str
    box: list[int]
    score: float

    @property
    def x(self) -> int:
        return self.box[0] + self.box[2] // 2

    @property
    def y(self) -> int:
        return self.box[1] + self.box[3] // 2


def find(words: list[Word], pattern: str) -> Word | None:
    return next((w for w in words if re.fullmatch(pattern, w.text)), None)


def alipay_redirect(words: list[Word]) -> bool:
    """Taobao sometimes leaves this launch page on its own navigation stack."""
    title = find(words, "←?支付宝")
    return bool(title and title.y < 165 and find(words, "便捷生活一点就好"))


class Device:
    def __init__(self, context):
        self.context = context
        self.controller = context.tasker.controller
        info = self.controller.info
        self.adb = [info["adb_path"], "-s", info["adb_serial"]]
        self.frame = None

    @property
    def height(self) -> int:
        return self.frame.shape[0]

    def check(self):
        if self.context.tasker.stopping:
            raise Stopped("已停止")

    def wait(self, seconds: float):
        until = time.monotonic() + seconds
        while (remaining := until - time.monotonic()) > 0:
            self.check()
            time.sleep(min(remaining, 0.25))

    def foreground(self) -> str | None:
        # Use the exact device bound by Maa. MaaFw 5.12.3's Python post_shell
        # binding lacks ctypes argtypes and crashes on 64-bit Linux.
        self.check()
        # A missing focus during an app switch is a normal empty result.
        command = "dumpsys window | grep mCurrentFocus || test $? -eq 1"
        output = adb_output([*self.adb, "shell", command], timeout=8)
        match = re.search(r"\bu\d+\s+([\w.]+)/", output)
        return match[1] if match else None

    def require_app(self, package=PACKAGE):
        if self.foreground() != package:
            raise Stopped("前台应用已变化，已停止操作。请解锁手机并检查当前页面")

    def launch(self):
        if self.foreground() != PACKAGE:
            self.run(self.controller.post_start_app(PACKAGE), "启动购物应用")
            self.wait(2)
            for _ in range(8):
                if self.foreground() == PACKAGE:
                    break
                self.wait(1)
            self.require_app()

    def run(self, job, action):
        if not job.wait().succeeded:
            raise Stopped(f"{action}失败，请检查 ADB 连接和手机的 USB 调试权限")
        self.check()
        return job

    def capture(self, *, package=PACKAGE):
        self.require_app(package)
        frame = self.run(self.controller.post_screencap(), "截图").get()
        if frame is None or frame.shape[1] != 720 or frame.shape[0] < 1100:
            raise Stopped("需要竖屏，并将 Maa 截图短边设置为 720")
        self.frame = frame

    def read(self, roi=None, *, node="TaobaoOCR") -> list[Word]:
        self.check()
        override = {node: {"roi": list(roi)}} if roi else {}
        detail = self.context.run_recognition(node, self.frame, override)
        if detail is None:
            raise Stopped(f"无法执行 {node}，请检查 OCR 模型")
        words = [
            Word(
                r["text"].strip()
                if node == "CartLoopOCR"
                else re.sub(r"\s+", "", r["text"]),
                r["box"],
                r["score"],
            )
            for r in detail.raw_detail.get("filtered", [])
            if r.get("text")
        ]
        if any(BLOCKERS.search(w.text) for w in words):
            raise Stopped("请先在手机上手动登录或完成验证")
        return words

    def tap(
        self,
        word: Word,
        *,
        dx=0,
        dy=0,
        delay=1.2,
        anchor: Word | None = None,
        package=PACKAGE,
    ):
        # OCR can take several seconds. Reject stale targets if a modal appeared
        # or the task list moved between recognition and the click.
        previous = self.frame.copy()
        self.capture(package=package)
        # Several rows can have identical buttons. Verify the title as well.
        for target in (word, anchor):
            if target is None:
                continue
            x, y, w, h = target.box
            before = previous[y : y + h, x : x + w].astype(np.int16)
            after = self.frame[y : y + h, x : x + w]
            if (
                before.shape != after.shape
                or not after.size
                or np.abs(before - after).mean() > 32
            ):
                raise Stopped(f"点击前页面已变化，取消点击「{word.text}」")
        self.require_app(package)
        self.run(self.controller.post_click(word.x + dx, word.y + dy), "点击")
        self.wait(delay)

    def scroll(self, start: float, end: float, duration=700, *, package=PACKAGE):
        self.require_app(package)
        self.run(
            self.controller.post_swipe(
                360, int(self.height * start), 360, int(self.height * end), duration
            ),
            "滑动",
        )
        self.wait(0.9)

    def back(self, package=PACKAGE):
        self.require_app(package)
        self.run(self.controller.post_click_key(4), "返回")
        self.wait(1.2)

    def tabs(self) -> list[Word]:
        words = self.read((0, self.height - 154, 720, 154))
        if find(words, r"购物车[0-9+]*") and find(words, "我的淘[宝寶]"):
            return words
        return []

    def navigation(self) -> list[Word]:
        self.launch()
        left_redirect = False
        for attempt in range(6):
            self.capture()
            tabs = self.tabs()
            if tabs:
                return tabs
            # Leave the coin page or its task sheet, without force-stopping Taobao.
            if attempt >= 1:
                top = self.read((0, 65, 720, 480))
                if not left_redirect and alipay_redirect(top):
                    self.back()
                    left_redirect = True
                    continue
                if find(top, "淘金币|赚金币抵钱|赚更多金币|签到领金币"):
                    self.back()
                    continue
            self.wait(1)
        raise Stopped("未识别到购物应用底栏，请进入首页，关闭弹窗后重试")
