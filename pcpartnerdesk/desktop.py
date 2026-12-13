"""托盘进程不加载 QML。窗口仅通过本机 IPC 异步操作后台。"""

import base64
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cryptography.exceptions import InvalidTag
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon, QImage

from . import __version__, almanac, ipc

UI = Path(__file__).parent / "ui"


def tray(service, tick):
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    icon = QSystemTrayIcon(QIcon(str(UI / "logo.svg")), app)
    menu = QMenu()
    show = menu.addAction("打开电脑桌面伴侣")
    show.triggered.connect(lambda: service.show.set())
    pause = menu.addAction("暂停指标发送")
    pause.setCheckable(True)
    pause.triggered.connect(lambda checked: service.preferences({"paused": checked}))
    menu.aboutToShow.connect(lambda: pause.setChecked(service.config.data["paused"]))
    menu.addSeparator()
    menu.addAction("退出").triggered.connect(lambda: service.stop.set())
    icon.setContextMenu(menu)
    icon.setToolTip("电脑桌面伴侣")
    icon.activated.connect(
        lambda reason: (
            service.show.set()
            if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick)
            else None
        )
    )
    if icon.isSystemTrayAvailable():
        icon.show()

    def poll():
        tick()
        if service.stop.is_set():
            icon.hide()
            app.quit()

    timer = QTimer(app)
    timer.timeout.connect(poll)
    timer.start(400)
    poll()
    return app.exec()


def screenshot(data):
    raw = base64.b64decode(data, validate=True)
    if len(raw) != 800 * 480 * 2:
        raise ValueError
    image = QImage(raw, 800, 480, 1600, QImage.Format_RGB16)
    output = QByteArray()
    buf = QBuffer(output)
    buf.open(QIODevice.WriteOnly)
    if not image.save(buf, "PNG"):
        raise ValueError
    return "data:image/png;base64," + bytes(output.toBase64()).decode()


class Bridge(QObject):
    """快照及命令各自限一个未完成请求，终端离线也不会阻塞渲染。"""

    changed = Signal("QVariantMap")
    result = Signal(str, "QVariantMap")

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(2)
        self.futures = {}

    @Slot(str, result=str)
    def svg(self, data):
        return "data:image/svg+xml;base64," + base64.b64encode(data.encode()).decode()

    @Slot("QVariantMap")
    def send(self, msg):
        key = msg["op"] == "snapshot"
        old = self.futures.get(key)
        if not old or old.done():
            self.futures[key] = self.pool.submit(self._request, msg)
        elif not key:
            self.result.emit(msg["op"], {"ok": False, "error": "上一项操作仍在进行"})

    def _request(self, msg):
        op = msg["op"]
        try:
            reply = ipc.ask(msg)
            if op == "snapshot" and reply["ok"]:
                data = reply["value"]
                data.update(almanac.clock())
                self.changed.emit(data)
                return
            if op == "shot" and reply["ok"]:
                value = reply["value"]
                value["frame"] = screenshot(value["frame"])
        except (ValueError, KeyError, TypeError, RuntimeError, OSError, InvalidTag):
            reply = {"ok": False, "error": "后台未响应，请重新打开电脑桌面伴侣"}
        self.result.emit(op, reply)


def window():
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle

    from . import display  # noqa: F401 注册原生 QML 预览组件

    QQuickStyle.setStyle("Fusion")
    app = QGuiApplication([sys.argv[0]])
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(UI / "logo.svg")))
    engine = QQmlApplicationEngine()
    bridge = Bridge()
    engine.rootContext().setContextProperty("backend", bridge)
    engine.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    if not engine.rootObjects():
        return 1
    result = app.exec()
    bridge.pool.shutdown(wait=False, cancel_futures=True)
    return result
