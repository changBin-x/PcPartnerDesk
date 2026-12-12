"""按 desktop.window 和 Main.qml 的实际导入选择 Qt Quick 运行时。"""

from pathlib import Path

from PyInstaller.utils.hooks.qt import add_qt6_dependencies, pyside6_library_info


def required(item):
    """Windows 的根目录为 PySide6/qml，Linux 为 PySide6/Qt/qml。"""
    parts = Path(item[1]).parts
    module = "/".join(parts[parts.index("qml") + 1 :])
    return module in {
        "QtCore",
        "QtQml",
        "QtQml/Models",
        "QtQml/WorkerScript",
        "QtQuick",
        "QtQuick/Controls",
        "QtQuick/Controls/impl",
        "QtQuick/Controls/Basic",
        "QtQuick/Controls/Basic/impl",
        "QtQuick/Controls/Fusion",
        "QtQuick/Controls/Fusion/impl",
        "QtQuick/Layouts",
        "QtQuick/Templates",
        "QtQuick/Window",
        "QtQuick/Shapes",
        "QtQuick/Effects",
    }


hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
qml_plugins, qml_files = pyside6_library_info.collect_qtqml_files()
binaries.extend(filter(required, qml_plugins))
datas.extend(filter(required, qml_files))
