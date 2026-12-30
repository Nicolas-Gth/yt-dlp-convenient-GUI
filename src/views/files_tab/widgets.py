from PySide6.QtWidgets import QSlider, QStyle
from PySide6.QtCore import Qt


class _SeekSlider(QSlider):
    """Slider that jumps to click position (not just page-step)."""

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), event.pos().x(), self.width()))
        super().mousePressEvent(event)
