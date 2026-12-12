"""仅保留桌面窗口、托盘图标和图片预览需要的 Qt 平台与格式插件。"""

from pathlib import Path

from PyInstaller.utils.hooks.qt import add_qt6_dependencies


def required(plugin):
    path = Path(plugin[0])
    name = path.stem.removeprefix("lib")
    if path.parent.name == "imageformats":
        return name in {"qico", "qsvg", "qjpeg"}
    if path.parent.name == "platforms":
        return name.startswith(("qwindows", "qxcb", "qwayland", "qoffscreen", "qminimal"))
    return True


hiddenimports, plugins, datas = add_qt6_dependencies(__file__)
binaries = list(filter(required, plugins))
