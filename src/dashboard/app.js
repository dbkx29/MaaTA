"use strict";
const { cart, coins, bag } = JSON.parse(document.querySelector("#dataset").textContent);
const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const fmt = (n, d = 0) =>
  n == null
    ? "—"
    : Number(n).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const cash = (n) => (n == null ? "—" : "¥" + fmt(n, 2));
const icon = (id) => `<svg class="icon" aria-hidden="true"><use href="#ico-${id}"/></svg>`;
const dot = '<i class="dot"></i>';
const empty = (title, help = "") =>
  `<div class="none"><strong>${esc(title)}</strong>${esc(help)}</div>`;
function time(at) {
  const d = new Date(at);
  if (!at || isNaN(d)) return "";
  return new Date(d.getTime() + 28800000).toISOString().slice(0, 19).replace("T", " ");
}
if (bag?.message) {
  $("bag-result").textContent = bag.message;
  $("bag-time").textContent = time(bag.updated_at);
  $("bag").classList.toggle("joined", ["joined", "already_joined"].includes(bag.status));
  $("bag").hidden = false;
}
const events = coins.events,
  latest = events.at(-1);
const dates = [...new Set(events.map((e) => time(e.at).slice(0, 10)))].reverse();
const onDate = (day) => events.filter((e) => time(e.at).startsWith(day));
const now = time(new Date()).slice(0, 10);
const labelDay = (day) => (day === now ? "今日" : day?.slice(5).replace("-", "/") || "当日");
const lastProgress = (ev) => ev.findLast((e) => e.progress != null);
const progress = (e) =>
  e?.progress == null ? "—" : fmt(e.progress) + (e.target ? " / " + fmt(e.target) : "");
let day = dates[0],
  selected = 0,
  page = 1,
  filter = "all",
  term = "",
  direction = 0;
const limit = 8;
const items = cart.items.map((p, i) => {
  const prev = p.points.at(-2)?.[1];
  return {
    ...p,
    i,
    delta: p.price != null && prev != null ? Math.round(p.price * 100) - Math.round(prev * 100) : null,
  };
});
const priced = items.filter((p) => p.price != null);
const drops = priced.filter((p) => p.delta < 0);
const inc = priced.filter((p) => p.delta > 0);
const movement = (d) =>
  d == null ? "—" : d === 0 ? "持平" : (d > 0 ? "+" : "−") + cash(Math.abs(d) / 100);
const mood = (d) => (d === 0 || d == null ? "muted" : d < 0 ? "down" : "up");
const fold = (s) =>
  String(s ?? "")
    .replace(/\s/g, "")
    .toLowerCase();
const mobile = matchMedia("(max-width:991px)");

function productIcon(p) {
  const name = p.name + " " + p.sku;
  let type = "misc",
    body = "";
  if (/固态|SSD|NVME/i.test(name)) {
    type = "ssd";
    body =
      '<rect x="3" y="16" width="42" height="17" rx="2" fill="#475366"/><path d="M43 18v13" stroke="#ebbd62" stroke-width="5"/><rect x="9" y="19" width="21" height="11" rx="1.5" fill="#f3f6fa"/><path d="M12 22h14m-14 3h8" stroke="#aab3c1" stroke-width="2"/><rect x="32" y="19" width="7" height="11" rx="1" fill="#202532"/>';
  } else if (/主板|ITX/i.test(name)) {
    type = "board";
    body =
      '<rect x="6" y="6" width="36" height="37" rx="4" fill="#214764"/><rect x="6" y="4" width="36" height="36" rx="4" fill="#457fa1"/><rect x="10" y="8" width="17" height="17" rx="2" fill="#c7e1f2"/><rect x="13" y="11" width="11" height="11" rx="1" fill="#294a60"/><path d="M31 9v18m5-18v18M10 30h14m-14 5h19" stroke="#cee9f5" stroke-width="2.5"/><circle cx="35" cy="34" r="3" fill="#ffd77c"/>';
  } else if (/DDR|内存|RAM|[124]R[X*]|ECC/i.test(name)) {
    type = "ram";
    body =
      '<g transform="rotate(-28 24 24)"><rect x="3" y="17" width="42" height="17" rx="2" fill="#125840"/><path d="M6 33h36" stroke="#e0b552" stroke-width="4" stroke-dasharray="2 1"/><rect x="3" y="14" width="42" height="17" rx="2" fill="#369076"/><path d="M6 17h34" stroke="#75b89e"/>' +
      [7, 15, 23, 31]
        .map((x) => `<rect x="${x}" y="19" width="6" height="9" rx="1" fill="#163c3d"/>`)
        .join("") +
      '<path d="M40 20v7" stroke="#e7eed1" stroke-width="2"/></g>';
  } else if (/CPU|[iI][3579]-?\d|处理器|12100|12400/.test(name)) {
    type = "cpu";
    body =
      '<g transform="rotate(-12 24 24)"><rect x="6" y="8" width="36" height="35" rx="4" fill="#3f5295"/><rect x="6" y="5" width="36" height="35" rx="4" fill="#6880cc"/><rect x="9" y="8" width="30" height="29" rx="3" stroke="#f4cd83" stroke-width="2.5" stroke-dasharray="2 2" fill="none"/><rect x="13" y="12" width="22" height="21" rx="3" fill="#b2bfdf"/><rect x="13" y="11" width="22" height="20" rx="3" fill="#ebf1ff"/><path d="M17 24h13m-13 3h8" stroke="#a8b5d4" stroke-width="1.8"/></g>';
  } else {
    body =
      '<path d="m5 13 19-9 19 9v22l-19 9-19-9z" fill="#e09849"/><path d="m5 13 19 9v22L5 35z" fill="#f6bd71"/><path d="m5 13 19-9 19 9-19 9z" fill="#ffdda3"/><path d="M14 9l19 9v9" stroke="#fff7d9" stroke-width="5" fill="none"/>';
  }
  return `<span class="pic ${type}" aria-hidden="true"><svg viewBox="0 0 48 48">${body}</svg></span>`;
}

function metric(label, value, note, ic, cls = "") {
  return `<div class="stat"><div class="statlabel">${icon(ic)}${label}</div><div class="number ${cls}">${value}</div><div class="note">${note}</div></div>`;
}
function gold(amount, note, link) {
  const tag = link ? "a" : "div";
  return `<${tag} ${link ? 'href="#coins"' : ""} class="stat coins"><svg class="treasure" aria-hidden="true"><use href="#ico-treasure"/></svg><div class="statlink">淘金币余额 ${link ? icon("arrow") : ""}</div><div class="number">${fmt(amount)}</div><div class="note">${note}</div></${tag}>`;
}
function header(title, at) {
  $("heading").textContent = title;
  $("time").textContent = at ? "更新于 " + time(at).slice(0, 16) : "暂无记录";
  document.title = title + " · MaaTA";
}
function chart(id, points, isCoin = false) {
  const root = $(id);
  if (!points.length) {
    root.innerHTML = empty("暂无可用数据");
    return;
  }
  const wide = isCoin && !matchMedia("(max-width:570px)").matches,
    W = wide ? 520 : 340,
    H = wide ? 240 : 175,
    L = 61,
    R = W - 16,
    T = 22,
    B = H - 30;
  const values = points.map((p) => p[1]),
    min = Math.min(...values),
    max = Math.max(...values);
  const span = max - min || Math.max(1, Math.ceil(max * 0.02));
  const padding = max === min ? span : span * 0.18;
  const lo = Math.max(0, min - padding),
    hi = max + padding;
  const times = points.map((p) => Date.parse(p[0])),
    dt = times.at(-1) - times[0];
  const x = (i) =>
    points.length === 1
      ? (L + R) / 2
      : L + (R - L) * (dt > 0 ? (times[i] - times[0]) / dt : i / (points.length - 1));
  const y = (v) => B - ((B - T) * (v - lo)) / (hi - lo);
  const label = (v) => (isCoin ? fmt(v) : "¥" + fmt(v, Math.abs(v - Math.round(v)) < 0.001 ? 0 : 2));
  const ticks = isCoin ? 4 : 2,
    tone = isCoin ? "#ee9808" : "#fc602c";
  const path = values.map((v, i) => (i ? "L" : "M") + x(i) + " " + y(v)).join(" ");
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${isCoin ? "金币余额" : "商品标价"}，共 ${points.length} 条记录"><defs><linearGradient id="g${id}" x2="0" y2="1"><stop stop-color="${tone}" stop-opacity=".19"/><stop offset="1" stop-color="${tone}" stop-opacity=".015"/></linearGradient></defs>`;
  for (let i = 0; i <= ticks; i++) {
    const v = lo + ((hi - lo) * i) / ticks;
    svg += `<path d="M${L} ${y(v)} H${R}" stroke="#e5e8ed" stroke-dasharray="4 4"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${label(v)}</text>`;
  }
  svg += `<path d="${path} L${x(values.length - 1)} ${B} H${x(0)} Z" fill="url(#g${id})"/><path d="${path}" fill="none" stroke="${tone}" stroke-width="2.6" stroke-linejoin="round"/>`;
  values.forEach((v, i) => {
    const dayChange = time(points[0][0]).slice(0, 10) !== time(points.at(-1)[0]).slice(0, 10);
    if (values.length <= 45 || i === 0 || i === values.length - 1)
      svg += `<circle cx="${x(i)}" cy="${y(v)}" r="${isCoin ? 3.3 : 4.4}" fill="#fff" stroke="${tone}" stroke-width="2.4"/>`;
    if (i === 0 || i === values.length - 1)
      svg += `<text x="${x(i)}" y="${B + 21}" text-anchor="${values.length === 1 ? "middle" : i === 0 ? "start" : "end"}">${time(points[i][0]).slice(dayChange ? 5 : 11, 16)}</text>`;
  });
  root.innerHTML =
    svg +
    `<circle id="cursor${id}" cy="0" cx="0" r="5" fill="${tone}" stroke="white" stroke-width="2" opacity="0"/></svg><div class="tip"></div>`;
  const tip = root.querySelector(".tip"),
    cursor = $("cursor" + id);
  root.onpointermove = (e) => {
    const r = root.querySelector("svg").getBoundingClientRect(),
      px = ((e.clientX - r.left) * W) / r.width;
    let i = 0;
    for (let n = 1; n < values.length; n++) if (Math.abs(px - x(n)) < Math.abs(px - x(i))) i = n;
    cursor.setAttribute("cx", x(i));
    cursor.setAttribute("cy", y(values[i]));
    cursor.setAttribute("opacity", 1);
    tip.textContent =
      time(points[i][0]).slice(5) + "   " + (isCoin ? fmt(values[i]) + " 枚" : cash(values[i]));
    tip.style.opacity = 1;
    tip.style.left =
      Math.max(
        0,
        Math.min(root.clientWidth - tip.offsetWidth, (x(i) * r.width) / W - tip.offsetWidth / 2),
      ) + "px";
    tip.style.top = (y(values[i]) * r.width) / W - 39 + "px";
  };
  root.onpointerleave = () => {
    tip.style.opacity = 0;
    cursor.setAttribute("opacity", 0);
  };
}

function matches() {
  const list = items.filter(
    (p) =>
      (filter === "all" ||
        (filter === "priced" && p.price != null) ||
        (filter === "down" && p.delta < 0) ||
        (filter === "invalid" && p.price == null)) &&
      fold([p.name, p.sku, p.shop].join(" ")).includes(fold(term)),
  );
  if (direction)
    list.sort((a, b) =>
      a.price == null
        ? Number(b.price != null)
        : b.price == null
          ? -1
          : (a.price - b.price) * direction,
    );
  return list;
}
function productView() {
  header("购物车价格", cart.at);
  const count = items.length,
    status = lastProgress(onDate(dates[0] || ""));
  $("stats").innerHTML =
    metric(
      "标价合计",
      cart.total == null ? "—" : '<small class="yen">¥</small>' + fmt(cart.total, 2),
      `${priced.length} 件有价商品 ${dot} 共扫描 ${cart.pages || 0} 页`,
      "tag",
      "price",
    ) +
    metric(
      "购物车商品",
      count + "<small>件</small>",
      `有效 ${priced.length} ${dot} 缺货或失效 ${count - priced.length}`,
      "cart",
    ) +
    metric(
      "降价商品",
      drops.length + "<small>件</small>",
      `涨价 ${inc.length} ${dot} 持平 ${items.filter((p) => p.delta === 0).length} ${dot} 新增 ${priced.filter((p) => p.delta == null).length}`,
      "plot",
    ) +
    gold(
      latest?.balance,
      latest ? labelDay(dates[0]) + "任务 " + progress(status) : "还没有金币记录",
      true,
    );
  const filters = [
    ["all", "全部", count],
    ["priced", "有价", priced.length],
    ["down", "降价", drops.length],
    ["invalid", "失效", count - priced.length],
  ];
  $("content").innerHTML =
    `<div class="layout"><section class="panel"><div class="switch"><div class="filters">${filters.map(([id, label, num]) => `<button data-filter="${id}">${label}<small>${num}</small></button>`).join("")}</div><label class="field">${icon("search")}<input type="search" id="query" aria-label="搜索商品、规格或店铺" placeholder="搜索商品、规格或店铺"></label></div>
 <table class="products"><thead><tr><th>商品 / 规格</th><th>店铺</th><th><button id="sort" class="sort" title="按标价排序">标价 ${icon("sort")}</button></th><th>较上次</th><th></th></tr></thead><tbody id="rows"></tbody></table><div id="empty"></div><div id="pager" class="pager"></div></section>
 <aside id="detail" class="panel detail" aria-live="polite"></aside></div>`;
  $("query").value = term;
  $("query").oninput = (e) => {
    term = e.target.value;
    page = 1;
    table();
  };
  document.querySelectorAll("[data-filter]").forEach(
    (b) =>
      (b.onclick = () => {
        filter = b.dataset.filter;
        page = 1;
        table();
      }),
  );
  $("sort").onclick = () => {
    direction = direction === 0 ? 1 : direction === 1 ? -1 : 0;
    page = 1;
    table();
  };
  $("rows").onclick = (e) => {
    const row = e.target.closest("tr");
    if (!row) return;
    selected = Number(row.dataset.row);
    highlight();
    if (mobile.matches) {
      detail("sheet", items[selected]);
      $("modal").showModal();
    }
  };
  $("pager").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    page = Number(b.dataset.page);
    table();
    document.querySelector(".switch").scrollIntoView({ block: "nearest" });
  };
  $("export").onclick = () =>
    download("购物车", [
      ["商品", "规格", "店铺", "标价（元）", "较上次（元）", "页面原文", "扫描时间"],
      ...matches().map((p) => [
        p.name,
        p.sku,
        p.shop,
        p.price,
        p.delta == null ? "" : p.delta / 100,
        p.raw,
        time(cart.at),
      ]),
    ]);
  table();
}
function table() {
  const list = matches(),
    pages = Math.ceil(list.length / limit),
    slice = list.slice((page - 1) * limit, page * limit);
  if (!slice.some((p) => p.i === selected)) selected = slice[0]?.i ?? -1;
  document
    .querySelectorAll("[data-filter]")
    .forEach((b) => b.setAttribute("aria-pressed", b.dataset.filter === filter));
  $("sort").parentNode.setAttribute(
    "aria-sort",
    direction === 0 ? "none" : direction === 1 ? "ascending" : "descending",
  );
  $("sort").classList.toggle("on", !!direction);
  $("sort").innerHTML = "标价 " + (direction ? (direction === 1 ? "↑" : "↓") : icon("sort"));
  $("export").disabled = !list.length;
  $("rows").innerHTML = slice
    .map(
      (p) =>
        `<tr data-row="${p.i}"><td><button class="rowbutton" title="${esc([p.name, p.sku, p.shop].filter(Boolean).join(" · "))}">${productIcon(p)}<span class="itemtext"><strong>${esc(p.name)}</strong><small>${esc(p.sku || p.shop || "未识别到规格")}</small></span></button></td><td><span class="shop" title="${esc(p.shop)}">${esc(p.shop || "—")}</span></td><td class="right amount">${p.price == null ? '<span class="nil">失效 / 缺货</span>' : cash(p.price)}<span class="mobile-delta ${mood(p.delta)}" style="display:none">${movement(p.delta)}</span></td><td class="right ${mood(p.delta)}">${movement(p.delta)}</td><td class="arrow">${icon("arrow")}</td></tr>`,
    )
    .join("");
  $("empty").innerHTML = list.length
    ? ""
    : !items.length
      ? empty("还没有购物车记录", "在 MXU 中运行「记录购物车价格」")
      : filter === "down" && !term
        ? empty("本次没有降价商品", "可切换到「全部」查看价格记录")
        : empty("没有匹配的商品", "请更换关键词或筛选条件");
  const step = (n, txt, label) =>
    `<button data-page="${n}" aria-label="${label}" ${n === page ? 'aria-current="page"' : ""} ${n < 1 || n > pages ? "disabled" : ""}>${txt}</button>`;
  let buttons = "";
  for (
    let n = Math.max(1, Math.min(page - 1, pages - 2));
    n <= Math.min(pages, Math.max(3, page + 1));
    n++
  )
    buttons += step(n, n, "第 " + n + " 页");
  $("pager").innerHTML =
    `<span>共 ${list.length} 件商品</span><div>${pages > 1 ? step(page - 1, "‹", "上一页") + buttons + step(page + 1, "›", "下一页") : ""}</div>`;
  highlight();
}
function highlight() {
  document.querySelectorAll("[data-row]").forEach((row) => {
    const active = Number(row.dataset.row) === selected;
    row.classList.toggle("active", active);
    row.querySelector("button").setAttribute("aria-pressed", active);
  });
  detail("detail", items[selected]);
}
const fact = (k, v) => `<p><span>${esc(k)}</span><span>${esc(v || "—")}</span></p>`;
function detail(id, p) {
  const head = `<div class="line"><h2>${icon("plot")}标价走势</h2><span class="tiny">${p ? p.points.length + " 次记录" : ""}</span></div>`;
  if (!p) {
    $(id).innerHTML = head + empty("未选中商品");
    return;
  }
  const amounts = p.points.map((q) => q[1]);
  const summary =
    p.price == null
      ? '<span class="chip">缺货或失效</span>'
      : `<strong class="price">${cash(p.price)}</strong><span class="chip ${mood(p.delta)}">${p.delta == null ? "首次记录" : p.delta === 0 ? "与上次持平" : "较上次 " + movement(p.delta)}</span>`;
  $(id).innerHTML =
    head +
    `<div class="detailbox"><h3>${esc(p.name)}</h3><p class="sku">${esc(p.sku)}</p><div class="feature">${summary}</div>
 ${amounts.length ? `<div class="chart" id="chart${id}"></div><div class="range"><div>历史最低<strong>${cash(Math.min(...amounts))}</strong></div><div>历史最高<strong>${cash(Math.max(...amounts))}</strong></div></div>` : empty("暂无有效标价", "该商品不计入本次合计")}
 <div class="facts">${fact("所属店铺", p.shop)}${fact("页面原文", p.raw)}${fact("最近扫描", time(cart.at).slice(5))}${p.page ? fact("购物车位置", "第 " + p.page + " 页") : ""}</div></div>`;
  if (amounts.length) chart("chart" + id, p.points);
}

function coinView() {
  const ev = day ? onDate(day) : [],
    first = ev[0],
    last = ev.at(-1),
    task = lastProgress(ev),
    amount = last?.balance;
  header("淘金币记录", last?.at);
  const delta = last ? amount - first.balance : null;
  const signed =
    day &&
    ((day === time(coins.signAt).slice(0, 10) && coins.sign) ||
      ev.some((e) => /^(签到领金币|已签到|签到后)/.test(e.title)));
  const info = first
    ? time(first.at).slice(11, 16) + " 至 " + time(last.at).slice(11, 16)
    : "暂无余额记录";
  const net = (n) => (n == null ? "—" : (n > 0 ? "+" : "") + fmt(n));
  $("stats").innerHTML =
    gold(amount, last ? labelDay(day) + "最后一次读取" : "暂无余额记录", false) +
    metric(labelDay(day) + "净增", net(delta), info, "plot", "price") +
    metric(
      "任务进度",
      task ? fmt(task.progress) + (task.target ? `<small>/ ${fmt(task.target)}</small>` : "") : "—",
      task?.target
        ? `<div class="track"><div style="width:${Math.min(100, Math.max(0, (task.progress / task.target) * 100))}%"></div></div>`
        : "没有读取到目标次数",
      "box",
    ) +
    metric(
      "签到状态",
      signed ? "已签到" : "未确认",
      day || "暂无签到记录",
      "coin",
      signed ? "good" : "",
    );
  const rows = ev.map((e, i) => ({ ...e, d: i > 0 ? e.balance - ev[i - 1].balance : null }));
  $("export").disabled = !rows.length;
  $("export").onclick = () =>
    download("淘金币-" + day, [
      ["读取时间", "操作", "任务进度", "余额变化", "余额", "停留秒数", "滑动次数"],
      ...rows.map((e) => [time(e.at), e.title, progress(e), e.d, e.balance, e.seconds, e.swipes]),
    ]);
  if (!rows.length) {
    $("content").innerHTML =
      `<div class="panel">${empty("还没有金币记录", "在 MXU 中运行「签到领淘金币」或「做浏览任务领淘金币」")}</div>`;
    return;
  }
  const warning =
    day === dates[0] && coins.status === "stopped"
      ? `<div class="warning">最近一次任务已停止。${esc(coins.reason)}</div>`
      : "";
  const log = rows
    .slice()
    .reverse()
    .map((e) => {
      const meta = [
        e.app?.includes("Alipay") ? "支付宝" : e.app ? "购物应用" : "",
        e.seconds ? e.seconds + " 秒" : "",
        e.swipes ? "下滑 " + e.swipes + " 次" : "",
        e.confirmed === false ? "未确认进度" : "",
      ]
        .filter(Boolean)
        .join(" · ");
      return `<tr><td class="muted">${time(e.at).slice(11)}</td><td>${esc(e.title)}${meta ? `<div class="tiny">${esc(meta)}</div>` : ""}</td><td class="right amount ${e.d > 0 ? "money" : e.d < 0 ? "down" : "muted"}">${net(e.d)}</td><td class="right amount">${fmt(e.balance)}</td></tr>`;
    })
    .join("");
  $("content").innerHTML =
    warning +
    `<div class="ledger"><section class="balance panel"><div class="line"><h2>${icon("plot")}金币余额走势</h2><select aria-label="选择记录日期" id="day" class="day">${dates.map((d) => `<option ${d === day ? "selected" : ""}>${esc(d)}</option>`).join("")}</select></div>
 <div class="chart" id="balance"></div><div class="facts">${fact("起始余额", fmt(first.balance) + " 枚")}${fact("最新余额", fmt(amount) + " 枚")}<p class="last">净增按当天首次和最后一次余额计算。奖励可能延迟到账，明细中的变化表示两次读取之间的差额。</p></div></section>
 <section class="panel history"><div class="line"><h2>金币明细</h2><span class="tiny">${rows.length} 条记录</span></div><table><thead><tr><th>时间</th><th>操作</th><th>变化</th><th>余额</th></tr></thead><tbody>${log}</tbody></table></section></div>`;
  $("day").onchange = (e) => {
    day = e.target.value;
    coinView();
  };
  chart(
    "balance",
    ev.map((e) => [e.at, e.balance]),
    true,
  );
}
function download(name, rows) {
  const encode = (v) => {
    let text = String(v ?? "");
    if (typeof v === "string" && /^\s*[+\-=@]/.test(text)) text = "'" + text;
    return '"' + text.replaceAll('"', '""') + '"';
  };
  const text = rows.map((row) => row.map(encode).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\ufeff", text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function route() {
  $("modal").close();
  const isCoin = location.hash === "#coins";
  for (const tab of ["cart", "coins"]) {
    const active = (tab === "coins") === isCoin;
    if (active) $("nav" + tab).setAttribute("aria-current", "page");
    else $("nav" + tab).removeAttribute("aria-current");
  }
  if (isCoin) coinView();
  else productView();
  window.scrollTo(0, 0);
}
$("reload").onclick = () => location.reload();
$("close").onclick = () => $("modal").close();
$("modal").onclick = (e) => {
  if (e.target === $("modal")) $("modal").close();
};
window.addEventListener("hashchange", route);
mobile.addEventListener("change", () => $("modal").close());
route();
