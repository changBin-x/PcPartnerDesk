# 2.0.0 开发版验证记录

2026 年 12 月 12 日至 13 日，远程 Ubuntu 24.04 x86_64。桌面使用 PySide6、Qt Quick 离屏软件渲染。临时用户目录和回环网络与正式配置隔离。

## 复验

在仓库根目录运行，使用独立环境。无需授权真实设备。系统 Wi-Fi 命令、串口和试连由测试替身接管。

```sh
python3 -m venv ../desk-test
../desk-test/bin/python -m pip install '.[desktop,test]' ruff
../desk-test/bin/python -B -m pytest -p no:cacheprovider -q
../desk-test/bin/ruff check --no-cache pcpartnerdesk packaging tools tests
../desk-test/bin/ruff format --check --no-cache pcpartnerdesk packaging tools tests
```

- Desk 共 40 项通过。覆盖配置迁移、无头锁、本机 IPC、HTTP 指标访问、暂停、拒绝错码、同机换 IP、同 IP 换机、版本冲突、写后读回、配网恢复、主题草稿和设备切换。实际渲染 ET700 与 Pico W 九套主题，检查今日大历、本周历、月历及班休。两份旧协议测试在同级仓库存在时同时调用旧实现。开发工作树不在同级目录时可设置 `PCPARTNER_PROJECTS`。
- ET700 用户态在宿主通过 11 项 CTest 和 LVGL 自检。旧采集器连同 Desk 契约共 62 项通过。桌面 Python 客户端与 C 服务端回环 TLS 实测配对、主题、状态、单帧和模拟换网请求。组件单独实现的终端联网、按键和恢复入口见 UsefulPanel 的 `docs/ET700_NETWORK.md` 与 `docs/USER_GUIDE.md`。
- Pico W 交叉编译成功，固件宿主测试 23 项通过。旧伴侣 281 项通过，跳过 1 项仅 Windows 适用的测试。C 与 Python 控制协议互通，五套主题两阶段共十个二维码在宿主渲染后成功解码。
- 远程 Ubuntu 读到 Intel HD Graphics 5500 和 NVIDIA GeForce 920M。当前驱动未提供可信的利用率，能读到 NVIDIA 温度和显存。Windows 计数器聚合和 AMD sysfs 使用固定输入测试。尚未实测 AMD、Jetson 或 Windows 驱动。
- Ubuntu amd64 已构建 deb 和 Python wheel。deb 解包后运行单次采样和离屏窗口，确认能连接测试后台、更新快照，无 QML 告警。未在系统安装。Windows 11 x64 与 Ubuntu ARM64 仅备构建流程。

## 资源抽测

测试时没有实际终端，关闭外发发现，使用真实本机传感器和独立回环端口。源码版在同一台机器顺序启动，等待稳定后每段取 10–12 秒。CPU 以一颗逻辑核为 100%，包含已退出的传感器子进程。RSS 含共享映射，PSS 按进程分摊共享页。

| 场景 | CPU | RSS（MiB） | PSS（MiB） |
| --- | ---: | ---: | ---: |
| 无头空闲 | 0.42% | 34.9 | 21.5 |
| 托盘空闲 | 0.42% | 67.4 | 49.6 |
| 开窗时的后台 | 1.30% | 67.5 | 40.3 |
| 独立窗口 | 2.20% | 136.2 | 94.8 |
| 结束界面进程，后台保留 | 0.00% | 67.5 | 49.7 |

最后一项是短时间采样的计时粒度结果。主动结束窗口进程后未发现残留子进程。真实桌面点击关闭、托盘菜单、登录启动和长时资源占用仍需验收。

## 发布前检查

- 多设备同网时测主机切换、恢复和每秒实际发包字节数，对照旧版同负载。核验两端物理像素、设备断电重启、撤销授权与配置持久化。
- 分别在目标系统验证热点切换、旧网络恢复、无网卡回退、手机扫码及管理员策略限制。测试真机冷启动、断网、跨午夜、授时失败和大陆不同运营商网络。单一网络出口的公开服务测试不能代表全国覆盖率。
- 检查驱动不可读、显卡拔出和指标缺失，确认界面不混用其他适配器的数据。旧版 HTTP 指标没有管理通道的加密保护。首次配对和旧协议使用范围限于可信局域网。正式发布前独立审查令牌存储及设备配对协议。
