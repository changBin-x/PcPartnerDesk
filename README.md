# PcPartnerDesk · 电脑桌面伴侣

**简体中文** · [English](README.en.md) · [验证记录](docs/validation.md) · [GPL v3](LICENSE)

把电脑的 CPU、GPU、内存和网络状态放到桌上的小屏幕上。PcPartnerDesk 在同一个窗口里管理 **ET700** 和 **Raspberry Pi Pico W**，可以给每块屏幕单独选主题、指定优先监控的电脑。电脑关机后，运行兼容固件的终端仍能自己联网校时、更新日历和天气。

![监控台使用燕麦鼠尾草主题预览 ET700，右侧显示设备状态，下方显示电脑的四项指标](docs/images/dashboard.png)

*截图来自原生桌面应用，设备信息、天气和性能读数均为演示数据。*

## 快速开始

当前为 **2.0.0 开发版**。已在 Ubuntu 24.04 x86_64 上与 ET700 真机联调。Windows 11 x64 和 Ubuntu ARM64 已有构建流程，仍待对应平台实测。

从源码运行需要 Git 和 Python 3.10 或更高版本。如果已下载源码，直接在仓库根目录执行对应平台的命令。

```sh
git clone https://github.com/changBin-x/PcPartnerDesk.git
cd PcPartnerDesk
```

### Ubuntu

```sh
python3 -m venv ../desk-venv
../desk-venv/bin/python -m pip install '.[desktop]'
../desk-venv/bin/pcpartnerdesk
```

### Windows 11 · PowerShell

以下示例使用 Python 3.12。

```powershell
py -3.12 -m venv ..\desk-venv
..\desk-venv\Scripts\python.exe -m pip install ".[desktop]"
..\desk-venv\Scripts\pcpartnerdesk.exe
```

**还没有设备也能试用。** 在窗口右上角选择「ET700 · 本地预览」或「Pico W · 本地预览」，切换页面和主题即可查看效果。要制作原生安装包，请参阅[打包说明](packaging/README.md)。

## 连接第一台终端

终端需要运行兼容的固件。若设备已经联网，可直接从第 2 步开始。

1. **配网。** 打开「网络配网」，按提示用手机扫码，或用电脑连接设备热点。Pico W 也支持 USB 配网。目标网络需支持 2.4 GHz。电脑切换热点时会暂时断开原 Wi-Fi，向导结束后会尝试恢复。开放热点会明文传输网络配置，请仅在可信环境下使用。
2. **发现。** 让电脑和终端接入同一局域网。在「我的设备」点击「发现」，选择目标终端。
3. **配对。** 在 ET700 上长按「返回」约 1.5 秒，核对屏幕指纹的前八位。使用 Pico W 时，在电脑上点击「请求配对」。输入终端显示的六位临时码，点击「确认配对」。
4. **检查连接。** 回到「监控台」，确认右上角已选中真实设备，状态为「在线」。日常预览由电脑绘制，ET700 的天气从设备读回。需要核对实际画面时，点击「取帧」。

| 设备管理 | Pico W 主题预览 |
| --- | --- |
| [![已配对的两台设备，以及 ET700 的名称、亮度和配置选项](docs/images/devices.png)](docs/images/devices.png) | [![深色桌面窗口中，Pico W 正在预览 D，设备仍使用 NOVA 01](docs/images/pico.png)](docs/images/pico.png) |
| ET700 为 800 × 480 横屏，可调亮度、读取单帧。 | Pico W 为 128 × 160 竖屏，提供本地预览，可从 Desk 切换主题。 |

## 预览并应用主题

在「屏幕主题」点击「对比」，并排查看 **A 杏桃晨光、B 赤陶纸页、C 燕麦鼠尾草、D 曜石纯黑**。Pico W 还保留 **E NOVA 01**。桌面应用的浅色、深色和跟随系统设置独立于终端主题。

![ET700 四套主题对比，上排为杏桃晨光和赤陶纸页，下排为燕麦鼠尾草和曜石纯黑](docs/images/themes.png)

**预览只在电脑上生效。** 点击「应用到设备」后，Desk 才会写入选中的终端并读回配置核对。如果按钮不可用，请确认已选择在线且已配对的终端、固件支持主题切换，并且新主题与当前主题不同。另一台电脑先修改了配置时，请核对最新设置后再应用。

## 管理主机与采集

- 在每台电脑上分别配对，然后在「主机管理」拖动排序并保存，或设定首选主机。首选主机离线时，终端可以切换到下一台可用电脑。
- 显卡和网卡按电脑保存，支持自动选择或手动指定。Intel、AMD 和 NVIDIA 可读指标取决于驱动。显存占用与 GPU 利用率分开显示，缺失读数标为 `N/A`。Ubuntu 的本地 X11 会话可通过 NV-CONTROL 补读部分旧款 NVIDIA 显卡的图形负载。
- 发现不到终端时，检查路由器的客户端隔离，在「诊断」查看端口是否被旧版监控服务占用。「兼容旧版监控」默认关闭，开启后同一局域网内未配对的设备也能读取主机指标。

### 启动选项

开启「设置 → 关闭窗口后继续采集」后，关窗会释放界面资源，后台继续工作。下表使用虚拟环境中的命令名。

| 入口                       | 用途                                                        |
| -------------------------- | ----------------------------------------------------------- |
| `pcpartnerdesk`            | 打开窗口，再次运行会请求激活已有窗口                        |
| `pcpartnerdesk --tray`     | 仅启动托盘，适合登录自启                                    |
| `pcpartnerdesk --headless` | 无 Qt 的后台模式。纯后台可用 `python -m pip install .` 安装 |
| `pcpartnerdesk --once`     | 终端输出一份本机指标，含主机名与网卡名，分享前请检查        |
| `pcpartnerdesk --stop`     | 停止当前用户的后台与窗口                                    |

### 迁移与隐私

首次启动会尝试从旧版 PcPartner 导入网卡、暂停和自启偏好，保留旧配置。请逐台重新配对。旧客户端入口分别位于 UsefulPanel 的 `agent/` 和 PcPartnerWithRpiPicoW 的 `companion/`。

Windows 配置位于 `%LOCALAPPDATA%\PcPartnerDesk`，Linux 配置位于 `$XDG_CONFIG_HOME/PcPartnerDesk` 或 `~/.config/PcPartnerDesk`。请勿公开配置目录、配对凭据或含有密钥的固件。

## 项目与许可

[产品与验收](docs/requirements.md) · [架构与迁移](docs/architecture.md) · [验证记录](docs/validation.md) · [构建安装包](packaging/README.md) · [交互原型](https://github.com/changBin-x/PcPartnerDesk/tree/review/ui-v2/docs/ui_preview)

项目采用 [GNU GPL v3](LICENSE)。第三方组件沿用各自的许可证。

[GitHub 仓库](https://github.com/changBin-x/PcPartnerDesk) · [反馈问题](https://github.com/changBin-x/PcPartnerDesk/issues) · [bin_chang@qq.com](mailto:bin_chang@qq.com)
