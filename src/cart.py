"""Collect complete cart pages with overlap, then publish one verified snapshot."""

from __future__ import annotations

import re
from dataclasses import asdict

from tools.extract_cart_items import (
    append_history,
    build_outputs,
    default_state,
    utc_timestamp,
    write_json,
)

from .device import ROOT, Device, Stopped, find
from .report import refresh

TITLE = r"购物车\s*(?:[(（]\s*(\d+)\s*[)）])?"
EMPTY = re.compile("购物车还是空的|空空如也|购物车为空|购物车空空|还没有加购")


def open_cart(ui: Device):
    tabs = ui.navigation()
    if not find(ui.read((0, 60, 400, 145)), TITLE):
        ui.tap(find(tabs, r"购物车[0-9+]*"), dy=-40, delay=1.8)
    for _ in range(4):
        ui.capture()
        if find(ui.read((0, 60, 400, 145)), TITLE):
            break
        ui.wait(1)
    else:
        raise Stopped("进入购物车失败，未识别到购物车标题")
    for _ in range(5):
        header = ui.read((0, 150, 720, 115))
        if find(header, "筛选|分组|降价|超级立减"):
            return
        top = find(ui.read((571, ui.height - 480, 149, 260)), "顶部|回顶部")
        if top:
            ui.tap(top)
        else:
            ui.scroll(0.30, 0.78, 420)
        ui.capture()
        if not find(ui.read((0, 60, 400, 145)), TITLE):
            raise Stopped("回到顶部时离开了购物车")
        # Some versions have no filter bar or floating shortcut.
        if not top and not find(
            ui.read((571, ui.height - 480, 149, 260)), "顶部|回顶部"
        ):
            return
    raise Stopped("未能回到购物车顶部")


def validate_scan(output, pages, expected):
    count = output["item_count"] + output["unavailable_count"]
    if expected is not None and count != expected:
        raise Stopped(f"购物车显示 {expected} 件，仅核对到 {count} 件，未更新快照")
    if not count and not any(
        EMPTY.search(r["text"]) for p in pages for r in p["result"]["detail"]["all"]
    ):
        raise Stopped("未找到价格或空购物车提示，未更新快照")
    if output["stop_reason"] in {"max_pages_reached", "ended"} or (
        output["stop_reason"] == "no_change" and expected is None
    ):
        raise Stopped("未确认购物车已到底，未更新快照")


def scan_cart(ui: Device, max_pages: int, root=ROOT):
    open_cart(ui)
    state = default_state(utc_timestamp())
    state["max_pages"] = max_pages
    pages = []
    expected = None
    debug_path = root / "debug/cart_scan_debug.json"
    for index in range(1, max_pages + 1):
        if index > 1:
            ui.scroll(0.73, 0.42, 740)
            ui.capture()
        words = ui.read((0, 65, 720, ui.height - 290), node="CartLoopOCR")
        title = find([r for r in words if r.y < 190], TITLE)
        if not title:
            raise Stopped("未识别到购物车标题，已停止扫描")
        n = re.fullmatch(TITLE, title.text).group(1)
        if n:
            if expected is not None and expected != int(n):
                raise Stopped("扫描中购物车数量发生变化，请重试")
            expected = int(n)
        rows = [asdict(w) for w in words if 166 <= w.y < ui.height - 235]
        if not rows:
            raise Stopped("购物车内容识别为空，已保留上次结果")
        pages.append({"page": index, "result": {"detail": {"all": rows}}})
        output, debug = build_outputs(pages, state, "running")
        debug["expected_count"] = expected
        write_json(debug_path, debug)
        print(
            f"第 {index} 页，累计有价 {output['item_count']} 件，缺货或失效 {output['unavailable_count']} 件",
            flush=True,
        )
        if output["stop_reason"] != "ended" or any(
            EMPTY.search(r["text"]) for r in rows
        ):
            break

    if not pages:
        raise Stopped("扫描页数必须大于 0")
    validate_scan(output, pages, expected)
    ui.check()
    output["scan_status"] = debug["scan_status"] = "completed"
    output["cart_count"] = expected
    append_history(root / "data/price_history.jsonl", output)
    write_json(root / "data/cart_items.json", output)
    write_json(debug_path, debug)
    refresh(root)
    print(output["summary"], flush=True)
