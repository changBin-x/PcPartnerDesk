# PcPartnerDesk · 电脑桌面伴侣

PcPartnerDesk 2.0.0 计划用一套桌面应用管理 ET700 和 Pico W，复用同一份主机性能采样。当前处于交互评审阶段。

- [产品范围与验收](docs/requirements.md) 记录已确认的行为、异常路径和平台边界。
- [架构与迁移](docs/architecture.md) 描述采集、设备协议、进程、配网、兼容和发布方案。

## 评审入口

在 `review/ui-v2` 分支打开 `docs/ui_preview/index.html`。单文件可离线双击，无需运行服务。演示数据只在当前页面内生效，刷新会还原。确认设计后再实现原生桌面、设备端及安装包。

现阶段继续使用 UsefulPanel 的 Agent 和 PcPartnerWithRpiPicoW 的原有程序。切勿拿原型当作可连接真机的客户端。
