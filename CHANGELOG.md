# PcPartnerDesk 更新日志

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
