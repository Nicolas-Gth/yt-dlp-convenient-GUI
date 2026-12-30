from PySide6.QtWidgets import QSlider, QStyle, QTextEdit
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtCore import Qt


class _SeekSlider(QSlider):
    """Slider that jumps to click position (not just page-step)."""

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), event.pos().x(), self.width()))
        super().mousePressEvent(event)


class _LyricsEdit(QTextEdit):
    """QTextEdit with a centered placeholder drawn when empty."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._placeholder_text = ""

    def setPlaceholderText(self, text):
        self._placeholder_text = text or ""
        self.viewport().update()

    def placeholderText(self):
        return self._placeholder_text

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.toPlainText() or not self._placeholder_text:
            return
        painter = QPainter(self.viewport())
        painter.setPen(self.palette().color(QPalette.PlaceholderText))
        painter.setFont(self.font())
        painter.drawText(self.viewport().rect(), Qt.AlignCenter, self._placeholder_text)
        painter.end()
