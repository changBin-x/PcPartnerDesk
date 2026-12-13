"""离屏运行原生窗口，检查九个主题、真实像素、草稿与设备隔离。"""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication, QEvent, QPointF, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from pcpartnerdesk import almanac, display
from pcpartnerdesk.desktop import UI, Bridge
from pcpartnerdesk.metrics import Sampler


def process(app, ms=60):
    end = time.monotonic() + ms * 0.001
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture(scope="module")
def gui():
    QQuickStyle.setStyle("Fusion")
    return QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture
def window(gui, monkeypatch):
    app = gui
    engine = QQmlApplicationEngine()
    bridge = Bridge()
    events = []
    metrics = Sampler().collect({})
    monkeypatch.setattr(almanac, "moon", lambda _: {"phase": 1, "lit": 162, "waning": False})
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
        "host_names": {"f" * 32: "测试主机"},
        "status": {
            "host": "f" * 32,
            "temp_c": -12,
            "wind": "东北风2级",
            "city": "宁波",
            "condition": "雪",
        },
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
            if payload["op"] == "set":
                device = next(d for d in (et, pico) if d["id"] == payload["device"])
                if payload["revision"] != device["revision"]:
                    return {"ok": False, "error": "配置已更新"}
                device.update(payload["values"])
                device["revision"] += 1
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

        yield app, win, et, pico, events
        assert not errors, errors
    finally:
        win.close()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        bridge.pool.shutdown()


def test_window(window):
    app, win, et, pico, events = window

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
            assert 'data-block="moon"' in drawing()
            assert "峨眉月" in drawing() and "16.2%" in drawing()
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


def click(app, win, label, field="text"):
    """通过真实鼠标事件走 QML 点击路径，包括跨语言参数转换。"""

    def buttons(parent):
        for child in parent.childItems():
            if not child.isVisible():
                continue
            if hasattr(child, "clicked") and child.property(field) == label:
                yield child
            yield from buttons(child)

    (button,) = buttons(win.contentItem())
    assert button.isEnabled()
    center = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, center.toPoint())
    process(app, 100)


def test_apply_theme(window):
    app, win, et, pico, events = window
    win.select(et["id"], False)
    process(app, 150)
    click(app, win, "切换主题")
    assert win.property("page") == 2
    click(app, win, "D", "modelData")
    assert win.property("draft") == "D"
    assert [e["op"] for e in events] == ["get"]
    click(app, win, "应用到设备")
    assert events[1:] == [
        {"op": "set", "device": et["id"], "revision": 3, "values": {"theme": "D"}}
    ]
    assert win.isVisible() and not win.property("busy")
    assert not win.property("draft") and win.property("selectedTheme") == "D"
    assert pico["theme"] == "E"


def test_theme_conflict_after_preview(window):
    app, win, et, _, events = window
    win.select(et["id"], False)
    process(app, 150)
    click(app, win, "切换主题")
    click(app, win, "A", "modelData")
    # 另一台主机已提交配置，切换预览不能重置草稿的原始版本。
    et.update(theme="C", revision=4)
    win.sample()
    process(app, 150)
    click(app, win, "D", "modelData")
    click(app, win, "应用到设备")
    assert [e["op"] for e in events] == ["get", "set"]
    assert events[-1]["revision"] == 3
    assert win.property("bad") and not win.property("busy")
    assert not win.property("draft") and win.property("selectedTheme") == "C"


def test_escape_closes_native_size_preview(window):
    app, win, *_ = window
    click(app, win, "原尺寸")
    panels = win.findChildren(display.PanelView, "panel")
    assert any(p.isVisible() and p.width() == 800 for p in panels)
    QTest.keyClick(win, Qt.Key_Escape)
    process(app, 250)
    click(app, win, "切换主题")
    assert win.property("page") == 2


def test_dashboard_host_label(window):
    app, win, et, *_ = window
    win.select(et["id"], False)
    process(app, 150)
    assert any(
        item.isVisible() and item.property("text") == "测试主机"
        for item in win.findChildren(QQuickItem)
    )
