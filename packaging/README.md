# 电脑桌面伴侣打包

在仓库根目录使用目标架构的 Python 3.10 及以上版本。下列示例将虚拟环境和成品放在仓库外。需要离线构建时，先准备目标平台的 wheel 和构建依赖，并为 pip 设置 `PIP_NO_INDEX=1` 与 `PIP_FIND_LINKS`。安装包包含 Python 和 Qt 运行时，启动无需下载组件。

## Ubuntu

在 amd64 或 arm64 目标发行版上分别构建，需要 `dpkg-deb`、`du` 与 Python 虚拟环境支持。构建脚本核对实际架构，用当前系统的 glibc 版本作为依赖下限。建议在所支持的最早 Ubuntu 版本构建。

```sh
python3 -m venv ../venv
../venv/bin/python -m pip install '.[desktop]' 'pyinstaller>=6.12,<7'
../venv/bin/python packaging/build.py --arch amd64 --output ../packages
```

在 Ubuntu ARM64 原生环境中将最后一行的 `--arch amd64` 换成 `--arch arm64`。ARM64 发行前还要验证桌面、托盘与采集。

安装包提供 `/usr/bin/pcpartnerdesk`、应用菜单及图标。Qt 动态库位于 `/usr/lib/pcpartnerdesk/runtime-v2`。无桌面时运行 `pcpartnerdesk --headless`，只查看帮助可用 `pcpartnerdesk --help`。Wi-Fi 配网功能使用 NetworkManager。

## Windows 11 x64

使用 x64 Python 和 Inno Setup 6。在 Inno Setup 安装了 `Languages\ChineseSimplified.isl` 时使用中文向导，缺少该文件时使用内置英文向导。

```powershell
py -3.12 -m venv ..\venv
..\venv\Scripts\python.exe -m pip install ".[desktop]" "pyinstaller>=6.12,<7"
..\venv\Scripts\python.exe packaging\build.py --arch windows-x64 --output ..\packages
```

可追加 `--iscc "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"` 指定编译器。安装程序仅面向当前用户，沿用 Pico W 旧版的 AppId、安装目录、可执行文件名和单实例互斥量。覆盖安装前先退出旧应用。脚本保留旧配置、旧自启动偏好和其他软件，应用负责处理设置迁移。发行前在干净环境和 1.x 升级环境分别验证登录启动、无头模式、托盘、窗口、卸载与配置保留。

## 验收

- 检查自带的 `notices`，发行前逐项复核第三方许可、源码提供方式和平台签名。
- 使用独立测试配置打开应用并检查 QML 加载情况，切换主题，关闭界面后确认后台保持运行。
- 在隔离测试网络运行无头模式。Linux 可检查进程的 `/proc/<pid>/maps`，无头采集不应映射 PySide6 或 Qt 共享库。
- 更新 Qt、PyInstaller 或 QML 模块时一同检查 `hooks/` 的运行时列表和 `headless.py`，重新验证无头与窗口两种入口。
