# MaaTA

用 MaaFramework 连接安卓手机，记录购物车标价、签到领淘金币、完成浏览任务，还可以单独参与拼多多百亿补贴福袋组队。图形界面和命令行共用同一套任务，价格、金币历史和组队状态保存在电脑上。适用于简体中文界面。

## 下载与启动

从 [GitHub Releases](https://github.com/dbkx29/MaaTA/releases/latest) 下载与电脑系统匹配的文件。两个发行版均含 MXU、Python、MaaFramework、PP-OCRv6 small 模型和 [ADB 37.0.3](vendor/adb/README.md)。首次启动会把运行文件展开到当前用户目录，无需管理员权限。

| 系统 | 打开图形界面 | 应用目录 |
| --- | --- | --- |
| Windows 10/11 AMD64 | 双击 `MaaTA-v0.3.0-windows-amd64.exe` | `%LOCALAPPDATA%\MaaTA` |
| Linux x86_64 | 给 AppImage 添加执行权限后运行 | `$XDG_DATA_HOME/MaaTA`，默认 `~/.local/share/MaaTA` |

Linux 图形界面需要 glibc 2.39 或更高版本、GTK 3、WebKitGTK 4.1 和 OpenSSL 3。进入下载目录运行以下命令。

```sh
chmod +x MaaTA-v0.3.0-linux-x86_64.AppImage
./MaaTA-v0.3.0-linux-x86_64.AppImage
```

如果环境不支持 FUSE，在上面最后一行末尾加上 `--appimage-extract-and-run`。在 Windows 或 Linux 上，给发行文件加上 `self-test` 参数即可离线验证 ADB 与 Maa 回放，无需手机。

连接手机前先开启 USB 调试，解锁后在手机上允许本机调试。保持竖屏、亮屏，提前登录购物应用。首次打开 MXU 后刷新设备列表，选择目标手机。执行任务时请勿切换页面。

应用目录里的 `data/` 保存价格、金币、组队记录和看板，`config/` 保存 MXU 设置。升级前请先退出程序。从 v0.2.0 升级时，若新目录尚不存在，程序会沿用旧应用目录。首次启动图形界面会复制旧版 MXU 设置，已有新配置时跳过。发行版和源码目录各自保存数据。迁移时可在退出程序后将先前的 `data/` 备份并复制到新应用目录，请先确认不会覆盖已有记录。

## 图形界面与看板

- **运行任务**　打开 MXU，选择已连接的手机，勾选任务，点击“开始任务”。可从“添加任务”中添加“查看本地看板”，放在列表末尾并勾选，任务完成后会在电脑浏览器打开结果。
- **查看数据**　直接用浏览器打开应用目录中的 `data/dashboard.html`，或使用 `report` 命令重新生成并打开。查看数据不需要手机。无图形环境时只生成文件并打印路径。使用 `report --no-open` 可禁止自动打开。
- **对比价格**　选择商品查看历史走势、最低价、最高价和页面识别原文。支持搜索名称、规格或店铺，按标价排序，筛选降价或失效商品，导出筛选后的 CSV。
- **查看金币**　点击“淘金币”切换到余额走势和明细，可选择日期。净增按当天首次和最后一次读数计算。图表和时间均按北京时间显示。

每次购物车成功扫描、签到检查或任务执行结束后会重新生成看板。已打开的页面点击右上角刷新即可。看板是本地 HTML 文件，包含购物记录和余额，未开启网络服务。请勿公开分享。

## 百亿补贴福袋组队

在安卓手机上准备好 Chrome 和拼多多，手动完成登录。活动入口是手机 Chrome 中的 [闪助力福袋页](https://cv.intgold.cn/pdd)，由第三方提供。页面可能需要人工验证，跳转时可能会覆盖手机剪贴板。

- **仅检查入口**　运行 `./run pdd --preview`。程序会打开或复用活动页，按需下滑寻找可用码，不点击按钮、不更新上次结果。
- **参与一次**　在 MXU 的“添加任务”里选择“百亿补贴 · 加入抽福袋”，单独勾选运行，或执行 `./run pdd`。此任务默认关闭，也不包含在 `all` 中。
- **确认结果**　程序优先使用可用列表中的一条记录，识别“复制并跳转”或“点击并跳转”，在拼多多确认组队邀请后点击“立即加入抽福袋”。每次运行最多领一个码、提交一次加入申请。出现名额失效、付费、分享、授权、验证或未知应用时停止。若结果未确认，请先查看手机，避免重复参与。
- **领取奖励**　组队成功后程序停在结果页。按活动提示自行解锁或领奖。组队成功不代表已中奖或奖励已到账。

## 命令行

以下示例以源码目录的 `./run` 为例。使用发行版时，把 `./run` 换成下载的可执行文件路径。发行版不带参数时打开图形界面。运行 `all` 会依次记录购物车、签到并做任务。源码启动脚本不带参数时默认执行 `all`。

```powershell
.\MaaTA-v0.3.0-windows-amd64.exe adb devices
.\MaaTA-v0.3.0-windows-amd64.exe cart
```

```sh
./MaaTA-v0.3.0-linux-x86_64.AppImage coins
./MaaTA-v0.3.0-linux-x86_64.AppImage report
```

| 命令 | 用途 |
| --- | --- |
| `./run gui` | 打开 MXU 图形界面 |
| `./run adb devices` | 列出设备和授权状态 |
| `./run adb version` | 查看实际使用的 ADB 版本和路径 |
| `./run report` | 打开本地看板 |
| `./run all` | 顺序执行购物车记价、签到和浏览任务 |
| `./run cart` | 记录购物车里的商品、规格、店铺和标价 |
| `./run sign` | 签到，已签到时跳过 |
| `./run tasks` | 进入“赚更多金币”，领取奖励并做任务，需已签到 |
| `./run tasks --max-tasks 10` | 本轮最多访问 10 次。可指定 0 到 20，0 表示仅领取已有奖励 |
| `./run coins` | 签到并做任务 |
| `./run pdd --preview` | 打开手机活动页，仅查找福袋入口 |
| `./run pdd` | 尝试加入一次免费抽福袋组队 |
| `./run init` | 打开购物应用并验证底栏 |
| `./run cart --serial 设备序列号` | 多台手机连接时指定设备 |

已有配置如缺少新任务，可用“添加任务”添加“签到领淘金币”和“做浏览任务领淘金币”。命令行按 Ctrl+C 停止，MXU 用“停止任务”。同一台手机同时只运行一个实例。

## 查看结果

- 购物车快照 `data/cart_items.json` 供 AstrBot 读取。只在扫描完整并通过校验后替换。上次扫描失败时请核对 `updated_at`。
- 价格历史 `data/price_history.jsonl` 每次成功追加一行。金额为列表显示的价格，非订单应付金额。缺货、失效的条目单独记录。
- 签到结果 `data/coin_sign.json`和任务结果 `data/coin_tasks.json` 包含时间、余额、领取和进度信息。金币页的余额可能延迟刷新，应以手机上实际到账为准。
- 福袋结果 `data/lucky_bag.json` 记录最近一次运行的时间与组队状态。看板会显示相同的结果。
- [字段说明](data/README.md) 介绍快照结构和调试文件。以上结果在首次运行对应任务后生成，时间戳用 UTC。

## 浏览任务如何工作

从首页“领淘金币”进入。签到后打开“赚更多金币”，识别任务面板中每行的标题、说明、进度与按钮，优先领取已有奖励和累计奖励。

- 应用内的浏览任务按任务行标注的秒数停留，定期向上滑动以浏览下方内容。未标秒数的指定好物任务默认停留 15 秒。如果目标页顶部识别出更长的倒计时，就延长停留。OCR 耗时另计。
- 回到面板后核对当日完成次数、单项进度、奖励按钮和余额，保存本轮结果。多次浏览的任务会按更新后的进度继续，未确认的同一进度不会反复点击。达到累计奖励门槛时优先领取。
- 对面板中标有“点击去逛”的蚂蚁庄园、蚂蚁森林、支付宝农场任务，支持跳转到支付宝。确认支付宝在前台后等待并返回，无需读取支付宝内容或在支付宝内点击。其他未知应用、系统授权和登录验证需要人工处理。
- 跳过下单、支付、开卡、关注、评价、分享、邀请等任务。每轮默认最多发起 5 次访问，可在 [金币流程](resource/pipeline/coins.json) 的 `max_tasks` 调整。还想继续时可以再次运行 `./run tasks`，程序会读取最新进度。当天剩余项目取决于账号和活动。

## 从源码运行与构建

Linux 开发环境建议使用 Python 3.13。以下命令安装依赖、下载校验过的 ADB、运行测试，再执行离线回放。源码目录不包含用户数据、运行环境、MXU 或 ADB 二进制文件。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/bundle_adb.py
.venv/bin/python -m unittest discover -s tests -v
./run self-test
```

源码模式可直接运行命令行任务。如需图形界面，先按 [MXU 说明](docs/MXU.md) 在根目录放置 MXU 2.5.0 和 `maafw/`，再运行 `./run gui`。Windows 便携 ZIP 可双击 `Start.cmd`，或在解压目录用 `.\run.cmd` 运行命令。直接打开 MXU 会跳过启动脚本的 ADB 路径设置。已有界面需退出后重新启动，必要时刷新设备并重选手机。

在 Linux x86_64 上安装 Python 3.12+、Go 1.22+、GNU binutils 和带 Zstandard 的 squashfs-tools 后，可从源码根目录构建两个发行文件。构建程序会检查 [Windows 依赖](tools/windows.lock.json) 和 [Linux 依赖](tools/linux.lock.json) 的 SHA-256。运行任务时无需下载 ADB。

```sh
python3 tools/build_release.py
(cd dist && sha256sum --check SHA256SUMS)
```

可指定 `--platform linux` 或 `--platform windows` 单独构建。Windows 目录式 ZIP 可在准备好 ADB 后运行 `python3 tools/build_windows.py` 生成。依赖下载到本地 `cache/`，产物位于 `dist/`。

## 排查

- `unauthorized` 表示手机尚未允许调试。能截图但无法点击时，检查系统的 USB 调试输入权限。
- Linux 提示 `no permissions` 时请检查 USB 设备访问权限。Windows 未列出手机时，检查数据线、USB 调试和[厂商 USB 驱动](https://developer.android.com/studio/run/oem-usb)。如界面提示缺少 WebView2，可安装 [Microsoft WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。
- 未找到入口时，关闭遮挡内容，切到购物应用首页后重试。也可直接打开购物车或淘金币页面，单独运行相应命令。
- 适配基准是安卓竖屏、截图短边 720。字体缩放、活动弹窗和应用改版可能影响 OCR。请将识别错误与实际价格核对。
- `debug/` 包含本地识别日志，可能包含购物记录、活动码或其他页面文字。分享问题日志前请脱敏。

## 来源与许可

项目采用 [AGPL-3.0](LICENSE)。感谢 [MaaFramework](https://github.com/MaaXYZ/MaaFramework)、[MXU](https://github.com/MaaXYZ/MXU/tree/v2.5.0)、[MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets) 和 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)。各第三方组件保留原许可，见发行包中的许可文件及 [第三方声明](docs/licenses)。
