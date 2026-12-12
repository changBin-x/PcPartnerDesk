"""原生绘制矢量面板，避免每帧创建异步图片 URL 和图像缓存。"""

from PySide6.QtCore import Property, QByteArray
from PySide6.QtQml import QmlElement
from PySide6.QtQuick import QQuickPaintedItem
from PySide6.QtSvg import QSvgRenderer

QML_IMPORT_NAME = "Desk.Display"
QML_IMPORT_MAJOR_VERSION = 1


@QmlElement
class PanelView(QQuickPaintedItem):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._drawing = ""
        self._renderer = QSvgRenderer(self)
        self.setAntialiasing(True)

    def _draw(self, svg):
        if svg != self._drawing:
            self._drawing = svg
            if svg:
                self._renderer.load(QByteArray(svg.encode()))
            self.update()

    drawing = Property(str, lambda self: self._drawing, _draw)

    def paint(self, painter):
        if self._drawing and self._renderer.isValid():
            self._renderer.render(painter, self.boundingRect())
