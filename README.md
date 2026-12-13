# PcPartnerDesk · 电脑桌面伴侣

2.0.0 开发版。一个后台为多台 ET700 和 Pico W 提供主机指标。桌面窗口按需启动，可在已配对的终端上设置主题、名称、监控主机和网络。设备自己校时和获取天气，电脑关机后仍可独立工作。

## 打开应用

Ubuntu amd64 安装包包含 Python 和 Qt 运行时。安装后从应用菜单打开「电脑桌面伴侣」。从源码运行时，在仓库根目录执行以下命令。

```sh
python3 -m venv ../desk-venv
../desk-venv/bin/python -m pip install '.[desktop]'
../desk-venv/bin/pcpartnerdesk
```

在 Windows 11 x64 使用 `py -3.12 -m venv ..\desk-venv` 和 `..\desk-venv\Scripts\python.exe -m pip install ".[desktop]"`，随后运行 `..\desk-venv\Scripts\pcpartnerdesk.exe`。原生安装包的构建方法见[打包说明](packaging/README.md)。Windows 与 Ubuntu ARM64 仍需平台验收。

| 入口                       | 用途                                                        |
| -------------------------- | ----------------------------------------------------------- |
| `pcpartnerdesk`            | 打开窗口，再次运行会请求激活已有窗口                        |
| `pcpartnerdesk --tray`     | 仅启动托盘，适合登录自启                                    |
| `pcpartnerdesk --headless` | 无 Qt 的后台模式。纯后台可用 `python -m pip install .` 安装 |
| `pcpartnerdesk --once`     | 终端输出一份本机指标，含主机名与网卡名，分享前请检查        |
| `pcpartnerdesk --stop`     | 停止当前用户的后台与窗口                                    |

## 第一次连接

1. 在「网络配网」选择手机扫码、设备热点或 Pico W 的 USB。电脑热点向导会暂时切换 Wi-Fi，完成后尝试恢复。开放热点会明文发送配置，只在可信环境使用。没有无线网卡时优先手机扫码。
2. 电脑和终端接入同一局域网后，点「我的设备 → 发现」，在列表选择终端。ET700 长按返回 1.5 秒并核对指纹前八位。Pico W 点「请求配对」。输入屏幕上的六位临时码。
3. 打开「屏幕主题」试选 A 杏桃晨光、B 赤陶纸页、C 燕麦鼠尾草或 D 曜石纯黑。Pico W 还能选 E NOVA 01。点「应用到设备」才写入，出现版本冲突先核对设备新配置。上方选择器中标注「本地预览」的条目不能下发。
4. 在其他电脑上分别配对，再用「主机管理」拖动排序、保存顺序或指定首选主机。显卡与网卡选项只作用于这台电脑。传感器缺失时使用 N/A，显存占比单独展示。
5. 监控台按本机性能和北京时间绘制，ET700 天气来自终端读回。需要核对屏幕时手动点击「取帧」。Pico W 只提供本地重绘。未授权、离线和旧固件会限制可用操作。

## 显卡读数

Ubuntu 默认读取驱动和 DRM 计数。部分旧款 NVIDIA 显卡在 `nvidia-smi` 中缺少利用率，使用本地 X11 桌面时可通过系统的 NV-CONTROL 库读取图形引擎负载。缺少驱动计数时显示 N/A。显存使用量与利用率分别展示。

## 迁移和维护

- 老版本入口保留在同级 UsefulPanel 的 `agent/` 与 PcPartnerWithRpiPicoW 的 `companion/`。切换前先退出占用相同端口的旧服务。设置中的「兼容旧版监控」默认关闭，启用后可信局域网内的未配对设备也能读取主机指标。
- 初次启动从旧版 PcPartner 配置导入网卡、暂停和自启偏好，旧文件原样保留。设备需重新配对。Windows 使用当前用户的 `%LOCALAPPDATA%\PcPartnerDesk`，Linux 使用 `$XDG_CONFIG_HOME/PcPartnerDesk` 或 `~/.config/PcPartnerDesk`。勿分享配置目录、临时码和私有固件。
- [架构与迁移](docs/architecture.md) · [产品验收范围](docs/requirements.md) · [测试与实测范围](docs/validation.md)。交互评审页保留在 `review/ui-v2` 分支的 `docs/ui_preview/`，和原生程序独立。

开发者邮箱为 bin_chang@qq.com。开源仓库 `https://github.com/changBin-x/PcPartnerDesk` 。
