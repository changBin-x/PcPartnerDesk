# PcPartnerDesk 更新日志

## v2.0.0-rc.3 · 2026-12-13

Windows 11 x64 候选版，应用内版本 `2.0.0rc3`。本次修复 Pico W 偶发读写超时，沿用现有配对和偏好，无需刷写固件。

### 修复与验证

- 普通握手和读取配置首次等待 1 秒，超时后各可再试一次，第二次最多等待 4 秒。每次读取使用新序号。
- 修改主题、名称和主机顺序时只发送一次写入命令。若回执超时，Desk 重新读取配置，核对版本变化及每个目标字段。无法确认时提示用户先读回。
- 已在 Windows 上联调配对后的 ET700 和 Pico W。ET700 四套主题均已取帧，Pico W 五套主题均已通过 USB 核对。补充了丢包、回执丢失、版本冲突与离线回归测试。

### 安装与升级

下载 `pcpartnerdesk-2.0.0-rc.3-windows-x64-setup.exe` 与 `SHA256SUMS`。本版未签名，在 PowerShell 中核对两行哈希值。确认一致后，从托盘退出旧版，再双击安装程序。安装向导为英文，开始菜单入口为「电脑桌面伴侣」。

```powershell
(Get-FileHash .\pcpartnerdesk-2.0.0-rc.3-windows-x64-setup.exe -Algorithm SHA256).Hash
Get-Content .\SHA256SUMS
```

Ubuntu 24.04 amd64 仍可下载 [v2.0.0-rc.1](https://github.com/changBin-x/PcPartnerDesk/releases/tag/v2.0.0-rc.1)。

## v2.0.0-rc.2 · 2026-12-13

首个 Windows 11 x64 候选安装包，应用内版本为 `2.0.0rc2`。包含 Python 和 Qt 运行时，安装到当前用户。Ubuntu 24.04 amd64 请继续使用 [v2.0.0-rc.1](https://github.com/changBin-x/PcPartnerDesk/releases/tag/v2.0.0-rc.1)。

### 修复与改进

- 修复 Windows 磁盘采样的路径类型错误，恢复主机指标采集与窗口数据刷新。
- 识别 AMD 集成显卡和 NVIDIA 独立显卡，过滤借用显卡名称的虚拟显示设备。驱动没有提供的温度等读数显示为 `N/A`。
- ET700 主页预览按北京时间逐分钟更新月相图案和照亮比例。使用从设备算法生成的 2025–2035 年离线数据，无需额外联网。
- 安装目录包含 `CHANGELOG.md`、`LICENSE` 和 `notices`。配置独立保存在 `%LOCALAPPDATA%\PcPartnerDesk`。

### 安装与升级

从本次发布下载 `pcpartnerdesk-2.0.0-rc.2-windows-x64-setup.exe` 和 `SHA256SUMS`。本版未签名。请在下载目录打开 PowerShell，确认两行哈希值相同后再运行安装程序。

```powershell
(Get-FileHash .\pcpartnerdesk-2.0.0-rc.2-windows-x64-setup.exe -Algorithm SHA256).Hash
Get-Content .\SHA256SUMS
```

升级前从托盘退出旧版。安装向导使用英文，安装后从开始菜单打开「电脑桌面伴侣」。如需卸载，请先关闭应用内的登录启动，再退出托盘，从 Windows 的「设置 → 应用 → 已安装的应用」卸载。卸载保留用户配置。

## v2.0.0-rc.1 · 2026-12-13

这是首个 Ubuntu 24.04 **amd64** 候选发布包。仅适用于 x86_64 电脑。应用内含 Python 和 Qt 运行时。

### 安装与升级

在同一目录下载 `pcpartnerdesk-2.0.0-rc.1-ubuntu24.04-amd64.deb` 和 `SHA256SUMS`。退出正在运行的桌面伴侣和采集服务，再执行以下命令。

```sh
sha256sum -c SHA256SUMS &&
sudo apt install ./pcpartnerdesk-2.0.0-rc.1-ubuntu24.04-amd64.deb
pcpartnerdesk
```

安装后也可从应用菜单打开「电脑桌面伴侣」。Debian 包版本为 `2.0.0~rc1`，本文件位于 `/usr/share/doc/pcpartnerdesk/CHANGELOG.md`。

### 新增与修复

- 在一个窗口发现、配对并分别管理 ET700 和 Pico W。设备更换 IP 后，按身份重新确认连接。
- 提供 A–D 四套主题，Pico W 另有 NOVA 01。修复在 ET700 上应用主题时窗口退出的问题。配置写入后读回确认。
- 多台终端共用一份 CPU、GPU、内存与网络采样。支持选择显卡和网卡，传感器缺值与零值分开显示。
- 支持设备热点、扫码配网指引与 Pico W USB 配网，提供托盘和 `--headless` 后台运行方式。

### 兼容性变化

- 仅支持带 Desk 配对功能的 ET700 和指令集 3 及以上的 Pico W。升级设备固件后，在「我的设备」分别配对。
- 不再读取旧版 PcPartner 配置，不提供未配对监控。首次使用请在 Desk 选择网卡并设置自启。已有 Desk 配对与偏好继续使用。
- 本次只发布 Ubuntu amd64 安装包。Windows 11 和 Ubuntu ARM64 尚待对应平台验收。请在可信局域网使用，ET700 指标通过 HTTP 传输。

[本版源码](https://github.com/changBin-x/PcPartnerDesk/tree/v2.0.0-rc.1) · [使用说明](https://github.com/changBin-x/PcPartnerDesk/blob/v2.0.0-rc.1/README.md) · [验证记录](https://github.com/changBin-x/PcPartnerDesk/blob/v2.0.0-rc.1/docs/validation.md)
