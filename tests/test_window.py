"""离屏运行原生窗口，检查九个主题、真实像素、草稿与设备隔离。"""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from pcpartnerdesk import almanac, display
from pcpartnerdesk.desktop import UI, Bridge
from pcpartnerdesk.metrics import Sampler


def process(app, ms=60):
    end = time.monotonic() + ms * 0.001
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def test_window(monkeypatch):
    QQuickStyle.setStyle("Fusion")
    app = QGuiApplication.instance() or QGuiApplication([])
    engine = QQmlApplicationEngine()
    bridge = Bridge()
    events = []
    metrics = Sampler().collect({})
    et = {
        "id": "a" * 64,
        "kind": "et",
        "model": "ET700",
        "online": True,
        "paired": True,
        "ip": "127.0.0.1",
        "caps": ["theme", "shot", "brightness", "wifi", "hosts", "name", "revoke"],
        "name": "实验屏",
        "theme": "B",
        "revision": 3,
        "brightness": 90,
        "hosts": ["f" * 32, "b" * 32],
        "manual": "",
        "status": {"temp_c": -12, "wind": "东北风2级", "city": "宁波", "condition": "雪"},
    }
    pico = {
        "id": "PICO-1234567890ABCDEF",
        "kind": "pico",
        "model": "Pico W",
        "online": True,
        "paired": True,
        "caps": ["theme", "hosts", "name", "wifi"],
        "theme": "E",
        "revision": 1,
    }

    def reply(payload):
        if payload["op"] != "snapshot":
            events.append(payload)
            return {"ok": True, "value": "ok"}
        return {
            "ok": True,
            "value": dict(
                metrics=metrics,
                settings={"host": "f" * 32, "appearance": "light"},
                history=[],
                issues=[],
                devices=[et, pico],
                activate=0,
                **almanac.clock(),
            ),
        }

    from pcpartnerdesk import ipc

    monkeypatch.setattr(ipc, "ask", reply)
    errors = []
    engine.warnings.connect(lambda items: errors.extend(item.description() for item in items))
    engine.rootContext().setContextProperty("backend", bridge)
    engine.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    win = engine.rootObjects()[0]
    win.resize(1200, 820)
    try:
        process(app, 350)

        def drawing():
            for item in win.findChildren(display.PanelView, "panel"):
                if item.isVisible():
                    return item.property("drawing")
            raise AssertionError("没有可见面板")

        assert "data-work-status" in drawing()
        for page in [1, 2, 3, 4, 5, 6, 7, 0]:
            win.setProperty("page", page)
            process(app)
            assert not win.grabWindow().isNull()
        for key, letter in ((et, "ABCD"), (pico, "ABCDE")):
            win.select(key["id"], key == pico)
            process(app, 100)
            for theme in letter:
                win.chooseTheme(theme)
                process(app)
                svg = drawing()
                assert "—℃" in svg or key == pico
                assert f" {theme} · " in svg
                assert not win.grabWindow().isNull()
                if theme == "D":
                    assert 'fill="#000000"' in svg
            if key == et:
                assert "-12℃" in drawing()
                for i, marker in [(1, "GPU"), (2, "冲煞"), (3, "本周历"), (4, "月历")]:
                    win.setProperty("tab", i)
                    process(app)
                    assert marker in drawing()
                win.setProperty("page", 4)
                process(app)
                win.moveHost(0, 1)
                process(app)
                win.setProperty("page", 0)
        assert all(e["op"] == "get" for e in events)
        win.select("", False)
        process(app)
        assert not win.property("draft") and win.property("tab") == 0
        assert not errors, errors
    finally:
        win.close()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        bridge.pool.shutdown()
