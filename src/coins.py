"""Taobao coin center and task-sheet flow. Never click actions in the product feed."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from tools.extract_cart_items import utc_timestamp, write_json

from .device import PACKAGE, ROOT, Device, Stopped, Word, alipay_redirect, find
from .report import refresh

ALIPAY = "com.eg.android.AlipayGphone"
PARTNER_TASK = re.compile(r"去(?:蚂蚁庄园逛逛哟?|蚂蚁森林收能量|支付宝农场逛逛哟?)")
SIGN = r"签到领(?:淘)?金币|立即签到|签到领取金币"
MORE = r"赚更多金币|做任务赚金币|做任务领金币"
PANEL = r"赚金币抵钱|做任务赚淘金币"
CLAIM = r"领取奖励|领取金币|领奖励|去领取"
GO = r"去完成|去浏览|逛一逛|去逛逛"
PROGRESS = re.compile(r"[(（](\d+)[/／](\d+)[)）]$")
BROWSE = re.compile(
    r"(?:(?:下滑|滑动|上滑)?浏览|停留|逛一逛|逛)(?:页面)?"
    r"(?:(\d{1,2})(?:秒|[sS]))?"
    r"(?:[，,]?(?:并|且|需|需要)?(?:下滑|滑动)(?:浏览)?)?"
    r"(?:即可得|可得|得)?(?:币?\+?\d+(?:淘?金币)?)?"
)
TIMER = re.compile(
    r"(?:浏览|停留|再逛|还需|再看|倒计时|滑动)(?:页面)?[：:]?(\d{1,2})(?:秒|[sS])"
)
EXCLUDE = re.compile(
    r"下单|付款|支付|购买|开通|订阅|加购|购物车|收藏|关注|分享|邀请|好友|评价|评论|"
    r"充值|充话费|授权|登录|签到|拍立淘|拍照|搜索|搜一搜|游戏|消消乐|答题|"
    r"蚂蚁|飞猪|外卖|红包|直播|下载|安装|注册|绑定|入会|试用|兑换|抽奖|助力|领券|提醒"
)


@dataclass(frozen=True)
class Row:
    title: str
    subtitle: str
    button: Word
    done: int
    total: int
    title_word: Word

    @property
    def claim(self):
        return bool(re.fullmatch(CLAIM, self.button.text))

    @property
    def external(self) -> bool:
        return bool(
            PARTNER_TASK.fullmatch(self.title)
            and re.fullmatch(r"点击去逛(?:币?\+?\d+)?", self.subtitle)
        )

    @property
    def seconds(self) -> int | None:
        if self.claim or self.done >= self.total:
            return None
        if self.external:
            return 5
        # Only a passive in-app visit qualifies. In this title 关注
        # describes previously followed products and asks for no new follow.
        name = self.title.replace("你关注的商品都可抵", "")
        if EXCLUDE.search(name + self.subtitle):
            return None
        match = BROWSE.fullmatch(self.subtitle)
        if not match:
            return None
        if match[1]:
            seconds = int(match[1])
            return seconds if 1 <= seconds <= 60 else None
        if (
            re.search("精选好物|好物沉浸看|看看#|浏览|逛", self.title)
            or "滑" in self.subtitle
        ):
            return 15
        return None


def task_rows(words: list[Word]) -> list[Row]:
    header = find(words, PANEL)
    if not header:
        return []
    result = []
    for button in words:
        if (
            button.x < 540
            or button.y < header.y + 75
            or not re.fullmatch(CLAIM + "|" + GO, button.text)
        ):
            continue
        # Associate each orange button with the title just above its center
        # and the requirement just below, never with an adjacent row.
        lines = [w for w in words if 115 <= w.box[0] < 540 and abs(w.y - button.y) < 50]
        title = next((w for w in lines if PROGRESS.search(w.text)), None)
        if not title:
            continue
        progress = PROGRESS.search(title.text)
        subtitle = "".join(
            w.text for w in sorted(lines, key=lambda w: w.x) if w.y > title.y + 22
        )
        result.append(
            Row(
                title.text[: progress.start()],
                subtitle,
                button,
                int(progress[1]),
                int(progress[2]),
                title,
            )
        )
    return result


def home_shortcut(words: list[Word]) -> tuple[Word, int] | None:
    # PP-OCR can join neighbouring home shortcuts into one box. Match the
    # coin label within that line instead of tapping the middle shortcut.
    for word in words:
        match = re.search(r"领淘金币|^淘金币$", word.text)
        if match and 230 <= word.y <= 530 and word.box[3] <= 56:
            position = (match.start() + match.end()) / (2 * len(word.text))
            return word, round((position - 0.5) * word.box[2])
    return None


def balance(words):
    return next(
        (
            int(w.text)
            for w in words
            if w.text.isdigit() and 208 < w.x < 365 and 80 < w.y < 155
        ),
        None,
    )


def center(ui: Device) -> list[Word]:
    entered = False
    left_redirect = False
    for _ in range(6):
        ui.capture()
        words = ui.read((0, 65, 720, max(460, ui.height // 5 + 100)))
        if find(words, PANEL):
            return words
        if not left_redirect and alipay_redirect(words):
            print("返回淘宝后检测到支付宝跳转页，返回金币任务面板", flush=True)
            ui.back()
            left_redirect = True
            continue
        if find(words, "淘金币") and find(words, SIGN + "|" + MORE + "|已签到"):
            # A dimmed header indicates a modal. Only dismiss a recognized ad.
            if ui.frame[68:85, 90:220, 2].mean() < 150:
                advert = ui.read((65, 300, 590, min(840, ui.height - 300)))
                if not any("恭喜你获得加抵金" in w.text for w in advert):
                    raise Stopped("淘金币页面有遮挡，请关闭弹窗后重试")
                ui.back()
                entered = False
                continue
            return words
        if not entered and (tabs := ui.tabs()):
            shortcut = home_shortcut(words)
            if not shortcut:
                home = find(tabs, "首页|淘")
                if not home:
                    raise Stopped("未找到淘宝首页入口")
                ui.tap(home, dy=-37 if home.text == "首页" else 0)
                continue
            word, dx = shortcut
            ui.tap(word, dx=dx, dy=-45, delay=2.5)
            entered = True
        else:
            ui.wait(1)
    raise Stopped("未找到领淘金币入口或未识别到金币页，请手动打开淘金币后重试")


def sign_in(ui, report, path=None):
    words = center(ui)
    if find(words, PANEL):
        ui.back()
        words = center(ui)
    before = balance(words)
    report["balance_before"] = before
    button = find(words, SIGN)
    if button:
        record_balance(path, "签到前", words)
        ui.tap(button, delay=3.2)
        words = center(ui)
        if not find(words, MORE) and not find(words, "已签到|奖励到账啦"):
            raise Stopped("未能确认签到到账，已停止重复点击")
    elif not find(words, MORE) and not find(words, "已签到"):
        raise Stopped("未能确认今日签到状态")
    report["sign_in"] = "signed" if button else "already_signed"
    report["balance_after"] = balance(words)
    record_balance(path, "签到领金币" if button else "已签到", words)
    print("签到成功" if button else "今天已签到", flush=True)
    return words


def milestone(words: list[Word]) -> Word | None:
    """Only the progress strip above the list can contain a milestone reward."""
    header = find(words, PANEL)
    if not header or not find(words, "今日累计奖励|.*完成进度[0-9]+/[0-9]+"):
        return None
    for label in words:
        if label.text != "立即领取" or not 80 < label.y - header.y < 175:
            continue
        for reward in words:
            if (
                abs(reward.x - label.x) < 40
                and 25 < label.y - reward.y < 66
                and re.fullmatch(r"币?\+\d+", reward.text)
            ):
                return reward
    return None


def progress_values(words):
    for w in words:
        match = re.search(r"完成进度(\d+)[/／](\d+)", w.text)
        if match:
            return int(match[1]), int(match[2])
    return None, None


def progress_count(words):
    return progress_values(words)[0]


def record_balance(path, title, words, *, visit=None):
    amount = balance(words)
    if not path or amount is None:
        return
    done, target = progress_values(words)
    event = {
        "at": utc_timestamp(),
        "title": title,
        "balance": amount,
        "progress": done,
        "target": target,
    }
    if visit:
        event.update(
            {
                k: visit[k]
                for k in ("app", "seconds", "swipes", "confirmed")
                if k in visit
            }
        )
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with (path.parent / "coin_history.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"金币历史写入失败，{exc}", flush=True)


def progressed(before, after, task):
    if any(
        r.title == task.title and (r.claim or r.done > task.done)
        for r in task_rows(after)
    ):
        return True
    # A multi-visit task can change its title between visits. Check the
    # daily counter as well as the balance for automatically credited visits.
    for read in (progress_count, balance):
        old, new = read(before), read(after)
        if old is not None and new is not None and new > old:
            return True
    return False


def read_panel(ui):
    ui.capture()
    words = ui.read((0, 65, 720, ui.height - 107))
    if not find(words, PANEL):
        raise Stopped("未识别到赚金币任务面板，已停止点击")
    return words


def open_panel(ui, words):
    if not find(words, PANEL):
        more = find(words, MORE)
        if not more:
            raise Stopped("请先完成淘金币签到")
        ui.tap(more, delay=3)
    return read_panel(ui)


def external_visit(ui: Device, task: Row, visit: dict):
    """A partner visit requires no taps or screenshots in the other app."""
    for _ in range(5):
        app = ui.foreground()
        if app == ALIPAY:
            visit["app"] = app
            print("已进入支付宝，等待后返回淘宝", flush=True)
            ui.wait(task.seconds)
            if ui.foreground() == ALIPAY:
                ui.back(ALIPAY)
            if ui.foreground() == ALIPAY:
                # A WebView may intercept Back or keep the partner home open.
                # Bring the existing Taobao task forward without closing either app.
                ui.launch()
            ui.require_app()
            return
        if app not in (None, PACKAGE):
            raise Stopped("跳转到了未预期的应用，停止操作")
        ui.wait(0.7)
    ui.require_app()
    # Some accounts open an in-app intermediate page instead.
    ui.capture()
    header = ui.read((0, 70, 720, min(ui.height - 90, 1030)))
    if find(header, PANEL + "|" + MORE):
        return
    if not any(re.search("蚂蚁庄园|蚂蚁森林|支付宝农场", w.text) for w in header):
        raise Stopped("未确认进入指定的支付宝活动页，请检查跳转提示")
    ui.wait(task.seconds)
    ui.back()


def browse(ui: Device, task: Row, visit: dict):
    """Stay on the destination and scroll through it until its timer has run."""
    ui.capture()
    words = ui.read((0, 64, 720, min(ui.height - 80, 625)))
    if find(words, PANEL + "|" + MORE):
        return
    delay = task.seconds
    for word in words:
        timer = TIMER.search(word.text)
        if timer and int(timer[1]) <= 60:
            delay = max(delay, int(timer[1]))
    visit["seconds"] = delay
    visit["swipes"] = 0
    # A short first swipe starts timers that only advance after scrolling.
    # Use the wall clock so OCR and controller latency cannot shorten a visit.
    deadline = time.monotonic() + delay + 1
    while time.monotonic() < deadline:
        ui.scroll(0.73, 0.42, duration=530)
        visit["swipes"] += 1
        ui.wait(min(2.5, max(0, deadline - time.monotonic())))
    ui.capture()
    upper = ui.read((100, 270, 480, 240))
    if not find(upper, PANEL + "|" + MORE):
        ui.back()


def return_from_visit(ui, task, visit):
    visit["app"] = PACKAGE
    if task.external:
        external_visit(ui, task, visit)
    else:
        browse(ui, task, visit)
    return open_panel(ui, center(ui))


def run_tasks(ui, report, max_tasks, path=None):
    home = center(ui)
    report["balance_before"] = balance(home)
    words = open_panel(ui, home)
    if (
        not task_rows(words)
        and not milestone(words)
        and not any("已完成" in w.text or "明天再来" in w.text for w in words)
    ):
        raise Stopped("未识别到完整任务行，未点击任何任务")
    attempted = set()
    collected = set()
    seen = set()
    report["progress_before"], report["progress_target"] = progress_values(words)
    record_balance(path, "打开任务面板", words)
    # Allow panel scrolling and claiming after each visit, even with a
    # custom visit limit. Still put a hard bound on non-visit operations.
    for _ in range(20 + 2 * max_tasks):
        report["progress_after"] = progress_count(words)
        report["balance_after"] = balance(words)
        if path:
            report["updated_at"] = utc_timestamp()
            write_json(path, report)
        rows = task_rows(words)
        bonus = milestone(words)
        if bonus:
            title = "累计任务奖励 " + bonus.text
            if title in report["claimed"]:
                raise Stopped("累计奖励未消失，停止重复领取")
            print(f"领取 · {title}", flush=True)
            ui.tap(bonus, delay=3)
            words = read_panel(ui)
            current = milestone(words)
            if current and abs(current.x - bonus.x) < 40:
                raise Stopped("未确认累计奖励到账")
            report["claimed"].append(title)
            record_balance(path, title, words)
            continue
        claim = next(
            (r for r in rows if r.claim and (r.title, r.done) not in collected), None
        )
        if claim:
            print(f"领取奖励 · {claim.title}", flush=True)
            ui.tap(claim.button, delay=3.5, anchor=claim.title_word)
            collected.add((claim.title, claim.done))
            words = read_panel(ui)
            if any(
                r.claim and r.title == claim.title and r.done == claim.done
                for r in task_rows(words)
            ):
                raise Stopped("领取后按钮仍未变化，无法确认奖励")
            report["claimed"].append(claim.title)
            record_balance(path, claim.title, words)
            for visit in report["visits"]:
                if visit["title"] == claim.title:
                    visit["confirmed"] = True
            continue
        if len(attempted) >= max_tasks:
            break
        task = next(
            (r for r in rows if r.seconds and (r.title, r.done) not in attempted), None
        )
        if task:
            attempted.add((task.title, task.done))
            print(f"浏览 · {task.title} · {task.seconds} 秒", flush=True)
            ui.tap(task.button, delay=1.5, anchor=task.title_word)
            visit = {
                "title": task.title,
                "seconds": task.seconds,
                "confirmed": False,
                "balance_before": balance(words),
            }
            report["visits"].append(visit)
            before = words
            words = return_from_visit(ui, task, visit)
            visit["balance_after"] = balance(words)
            visit["confirmed"] = progressed(before, words, task)
            record_balance(path, task.title, words, visit=visit)
            print(
                "已确认任务进度" if visit["confirmed"] else "未确认进度，跳过这一项",
                flush=True,
            )
            seen.clear()
            continue
        signature = tuple((r.title, r.done) for r in rows)
        if not rows or signature in seen or len(seen) >= 5:
            break
        seen.add(signature)
        ui.scroll(0.85, 0.51)
        words = read_panel(ui)
    else:
        raise Stopped("任务面板操作已达上限")

    ui.back()
    after = center(ui)
    if balance(after) != report.get("balance_after"):
        record_balance(path, "返回金币首页", after)
    report["balance_after"] = balance(after)
    confirmed = sum(v["confirmed"] for v in report["visits"])
    print(
        f"访问 {len(report['visits'])} 次，确认进度 {confirmed} 次，"
        f"领取奖励 {len(report['claimed'])} 次，"
        f"当前金币 {report['balance_after']}",
        flush=True,
    )


def collect_coins(ui: Device, tasks: bool, max_tasks=5, root=ROOT):
    path = root / "data" / ("coin_tasks.json" if tasks else "coin_sign.json")
    report = {"started_at": utc_timestamp(), "status": "running"}
    try:
        ui.launch()
        if tasks:
            report.update(visits=[], claimed=[])
            run_tasks(ui, report, max_tasks, path)
        else:
            sign_in(ui, report, path)
        report["status"] = "completed"
    except Exception as exc:
        report.update(status="stopped", reason=str(exc))
        raise
    finally:
        start, end = report.get("balance_before"), report.get("balance_after")
        if start is not None and end is not None:
            report["balance_change"] = end - start
            print(f"金币余额 {start} → {end}（{end - start:+}）", flush=True)
        report["updated_at"] = utc_timestamp()
        write_json(path, report)
        refresh(root)
