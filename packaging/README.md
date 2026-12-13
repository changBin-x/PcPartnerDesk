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
py -3.11 -m venv ..\venv
..\venv\Scripts\python.exe -m pip install ".[desktop]" "pyinstaller>=6.12,<7"
..\venv\Scripts\python.exe packaging\build.py --arch windows-x64 --output ..\packages
```

可追加 `--iscc "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"` 指定编译器。安装程序仅面向当前用户。安装前退出正在运行的应用，使用 Desk 自身的设置。发行前验证登录启动、无头模式、托盘、窗口、卸载与配置保留。

### Windows 发布

1. 在 `main` 更新版本和 [更新日志](../CHANGELOG.md)。用通过测试的提交构建，`2.0.0rc2` 对应标签 `v2.0.0-rc.2` 和 `pcpartnerdesk-2.0.0-rc.2-windows-x64-setup.exe`。
2. 在交互桌面用普通用户安装。核对开始菜单、已安装版本、安装目录的 `CHANGELOG.md`、`LICENSE` 和 `notices`，测试升级和卸载。`packaging/licenses/` 包含 [LGPL 3.0](https://www.gnu.org/licenses/lgpl-3.0.txt) 和 [pySerial 3.5 许可](https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt)。
3. 如有签名，在计算 SHA-256 前完成签名。将最终安装包的哈希和文件名以两个空格分隔写入 `SHA256SUMS`。发布同一提交的标签、安装包、校验文件和更新日志。标明预发布状态及签名情况，重新下载校验。

### ET700 预览数据

仓库包含月相表，常规构建无需固件仓库。设备月相算法变更时，在同级目录准备对应版本的 UsefulPanel。在 Visual Studio x64 开发者命令行或装有 C 编译器的 Linux 环境中，从 Desk 根目录运行 `python tools/moon_data.py ../UsefulPanel`，再运行历表和窗口回归测试。表内每分钟占两字节，以北京时间索引。

## Ubuntu 发布

1. 在 `main` 更新 `pcpartnerdesk/__init__.py` 中的版本和 [更新日志](../CHANGELOG.md)。Python 发行元数据与关于页都读取同一版本。
2. 从已测试的 `main` 提交构建。Debian 候选版使用 `~rc` 后缀，使正式版可以正常升级。核对架构、版本和依赖，解包检查 `/usr/share/doc/pcpartnerdesk/CHANGELOG.md` 与仓库内容一致。
3. 使用该提交创建版本标签，上传安装包、`SHA256SUMS` 和 `CHANGELOG.md`。将当期变更写入发布说明，候选版标记为预发布。下载后再核对校验和。

## 验收

- 检查自带的 `notices`，发行前逐项复核第三方许可、源码提供方式和平台签名。
- 使用独立测试配置打开应用并检查 QML 加载情况，切换主题，关闭界面后确认后台保持运行。
- 在隔离测试网络运行无头模式。Linux 可检查进程的 `/proc/<pid>/maps`，无头采集不应映射 PySide6 或 Qt 共享库。
- 更新 Qt、PyInstaller 或 QML 模块时一同检查 `hooks/` 的运行时列表和 `headless.py`，重新验证无头与窗口两种入口。
