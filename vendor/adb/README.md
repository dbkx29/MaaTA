# 随项目提供的 ADB

使用 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) 稳定版 37.0.3 中的 ADB。各平台保留工具包原有的 `NOTICE.txt` 和 `source.properties`。

| 运行平台 | 来源 | 项目内路径 |
| --- | --- | --- |
| Linux x86_64 | [平台工具压缩包](https://dl.google.com/android/repository/platform-tools_r37.0.3-linux.zip) | `linux-x86_64/adb` |
| Windows 10/11 x64 | [平台工具压缩包](https://dl.google.com/android/repository/platform-tools_r37.0.3-win.zip) | `windows/adb.exe`、`AdbWinApi.dll`、`AdbWinUsbApi.dll` |

首次引入时与 [Android 仓库清单](https://dl.google.com/android/repository/repository2-3.xml) 的稳定频道校验值核对。源码目录中的 `tools/bundle_adb.py` 固定了原始 ZIP 的 SHA-256，按文件名提取需要的文件。运行时不会联网下载 ADB，也不会安装系统驱动。
