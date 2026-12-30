# 数据说明

## 本地看板

`dashboard.html` 由 `./run report` 或任务结束时自动生成，直接在电脑浏览器打开即可。看板按商品名、规格和店铺匹配历史价格，忽略空白和大小写。同一次扫描中出现重复匹配时不推断历史价格。“较上次”对比上一条可匹配的有效标价。日期按北京时间显示，原始记录使用 UTC。页面不需要联网，导出的 CSV 包含当前筛选下的所有页。

## 购物车

AstrBot 只需要读取 `cart_items.json`。该文件沿用版本 4 的有价商品字段。下例为简化的虚构数据。

```json
{
  "schema_version": 4,
  "source": "MaaTA",
  "run_id": "20261230080000",
  "scan_started_at": "2026-12-30T08:00:00+00:00",
  "updated_at": "2026-12-30T08:00:30+00:00",
  "scan_status": "completed",
  "stop_reason": "recommendation_feed_reached",
  "page_count": 2,
  "cart_count": 1,
  "item_count": 1,
  "unavailable_count": 0,
  "total_price": 39.9,
  "summary": "购物车有价 1 件，失效或缺货 0 件，标价合计 ¥39.90，扫描 2 页（recommendation_feed_reached）",
  "items": [
    {
      "product_name": "纯棉短袖",
      "sku": "蓝色 M",
      "category": null,
      "price": 39.9,
      "price_text": "平台加补后¥39.9 ¥45",
      "shop_name": "示例旗舰店",
      "page": 1,
      "ocr_box": [272, 690, 283, 37],
      "recorded_at": "2026-12-30T08:00:00+00:00"
    }
  ],
  "unavailable_items": []
}
```

- 只消费 `scan_status` 为 `completed` 的快照，按 `run_id` 和 `updated_at` 判断新旧。新流程在临时文件中完成写入后替换快照。旧的日志提取工具可能产生 `running` 状态。
- `cart_count` 为标题显示的件数，未读到时为 `null`。读到数字后会与 `item_count + unavailable_count` 比对。件数不符、没有总件数且页面停滞、没有有效结果且未识别到空购物车、超出页数上限或中断均不发布新快照。
- `price` 取列表中商品价格行的首个金额，单位为元。保留原文 `price_text` 供核对。合计为每条标价相加，不乘购买数量，不推算结算时的优惠。缺货或失效项放入 `unavailable_items`，价格为空，不参与合计。
- `category` 保留给下游归类。商品名、规格和店铺来自屏幕，可能包含截断或识别误差。按跨页重叠行去重，同名不同价、不同规格的条目保留。
- `stop_reason` 为 `recommendation_feed_reached`（遇到推荐流）、`bottom_detected`（底部文字或空车）、`no_change`（连续画面相同）。调试文件也可能出现 `max_pages_reached` 或 `ended`。
- `price_history.jsonl` 每次成功追加一个 JSON 对象，保留有价商品、规格、店铺和价格，推荐结合这三个文本字段跟踪单品。原始 OCR 在 `../debug/cart_scan_debug.json`，常规流程无需保存截图或读取 Maa 日志。`.cart_scan_state.json` 仅供旧日志工具使用。

## 淘金币

`coin_sign.json` 记录最近的签到检查。`signed` 表示本次签到成功，`already_signed` 表示此前已签到。`coin_tasks.json` 记录最近一次任务面板执行结果。

- `coin_history.jsonl` 每行记录一次读取到的余额，包含 `at`、`title`、`balance`，可用时附上 `progress` 和 `target`。新访问还会记录应用、计划停留秒数、滑动次数和进度核验结果。相邻余额之差可能包括延迟到账的奖励。
- `status` 为 `completed` 表示本轮流程已结束，`stopped` 时查看 `reason`。处理中每次回到任务面板会保存 `running` 状态及已完成的访问。
- `progress_before` 和 `progress_after` 记录任务面板显示的当天累计完成次数。
- `visits` 记录发起的访问，包含任务标题、计划停留秒数、前台应用、前后余额和进度确认情况，需滑动时也记录滑动次数。`confirmed` 以返回后的进度、奖励按钮或余额变化判断。
- `claimed` 记录手动领取按钮已处理的奖励。自动到账的浏览奖励可能只反映在余额变化中。
- `balance_before`、`balance_after` 为页面显示的余额，未识别到时为 `null`。两者均有值时输出 `balance_change`，表示余额净变化。

## 百亿补贴福袋

`lucky_bag.json` 记录最近一次非预览任务的开始时间 `started_at`、更新时间 `updated_at`、状态 `status` 和说明 `message`。状态为 `joined` 时已识别到组队成功，`already_joined` 表示本轮已经参与，`stopped` 表示任务停止或结果尚未确认。组队结果不代表领奖结果。此文件不保存福袋码、剪贴板内容或截图。
