from PySide6.QtWidgets import (
    QSlider, QStyle, QTextEdit, QStyledItemDelegate, QStyleOptionViewItem,
    QApplication, QToolTip, QWidget, QVBoxLayout, QPushButton,
)
from PySide6.QtGui import QPainter, QPalette, QCursor
from PySide6.QtCore import Qt, QEvent, QPoint, QTimer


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
            if self.orientation() == Qt.Horizontal:
                pos, span = event.pos().x(), self.width()
            else:
                pos, span = self.height() - event.pos().y(), self.height()
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), pos, span))
        super().mousePressEvent(event)


class _VolumePopup(QPushButton):
    """Frameless button-styled popup containing a vertical volume slider."""

    def __init__(self, anchor):
        super().__init__(anchor)
        self.setWindowFlags(Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFocusPolicy(Qt.NoFocus)
        # Same stylesheet as the volume button so it keeps the native button look.
        self.setStyleSheet("QPushButton { padding: 0; text-align: center; }")
        self.setFixedWidth(anchor.width())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 8)
        self.slider = _SeekSlider(Qt.Vertical)
        self.slider.setRange(0, 100)
        self.slider.setFixedSize(20, 96)
        layout.addWidget(self.slider, 0, Qt.AlignCenter)
        self.adjustSize()


class _VolumeButton(QPushButton):
    """Volume button that reveals a vertical slider popup on hover."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(28, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("QPushButton { padding: 0; text-align: center; }")
        self._popup = _VolumePopup(self)
        self._popup.installEventFilter(self)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(220)
        self._hide_timer.timeout.connect(self._maybe_hide)

    @property
    def slider(self):
        return self._popup.slider

    def eventFilter(self, obj, event):
        if obj is self._popup:
            if event.type() == QEvent.Enter:
                self._hide_timer.stop()
            elif event.type() == QEvent.Leave:
                self._hide_timer.start()
        return super().eventFilter(obj, event)

    def enterEvent(self, event):
        self._show_popup()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hide_timer.start()
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._popup.hide()
        super().hideEvent(event)

    def _show_popup(self):
        if not self.isEnabled():
            return
        self._hide_timer.stop()
        self._popup.adjustSize()
        anchor = self.mapToGlobal(QPoint(0, 0))
        x = anchor.x() + (self.width() - self._popup.width()) // 2
        y = anchor.y() - self._popup.height() - 4
        screen = self.screen()
        if screen is not None:
            bounds = screen.availableGeometry()
            x = max(bounds.left(), min(x, bounds.right() - self._popup.width() + 1))
            if y < bounds.top():
                y = anchor.y() + self.height() + 4
        self._popup.move(x, y)
        if not self._popup.isVisible():
            self._popup.show()
        self._popup.raise_()

    def _maybe_hide(self):
        pos = QCursor.pos()
        if self.rect().contains(self.mapFromGlobal(pos)):
            return
        if self._popup.rect().contains(self._popup.mapFromGlobal(pos)):
            return
        self._popup.hide()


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
