from PySide6.QtWidgets import (
    QSlider, QStyle, QTextEdit, QStyledItemDelegate, QStyleOptionViewItem,
    QApplication, QToolTip,
)
from PySide6.QtGui import QPainter, QPalette
from PySide6.QtCore import Qt, QEvent


class _MetaLabelDelegate(QStyledItemDelegate):
    """Delegate that caps metadata label width and elides overflowing text."""

    def __init__(self, max_width=140, parent=None):
        super().__init__(parent)
        self._max_width = max_width

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setWidth(min(size.width(), self._max_width))
        return size

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.textElideMode = Qt.ElideRight
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)

    def helpEvent(self, event, view, option, index):
        if event.type() == QEvent.ToolTip:
            text = str(index.data(Qt.DisplayRole) or "")
            if text and option.fontMetrics.horizontalAdvance(text) > option.rect.width():
                QToolTip.showText(event.globalPos(), text, view)
                return True
        return super().helpEvent(event, view, option, index)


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
