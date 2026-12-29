from PySide6.QtWidgets import QLabel, QWidget, QSlider, QStyle, QSizePolicy, QPushButton, QLayout
from PySide6.QtGui import QPixmap, QResizeEvent, QPalette
from PySide6.QtCore import Qt, QSize, Signal, QRect, QPoint

from views.common.pixmap_utils import round_pixmap
from utils.i18n_utils import t
from utils.theme_utils import themed_icon, themed_pixmap


class _FlowLayout(QLayout):
    """Flow layout that wraps widgets left-to-right, top-to-bottom."""

    def __init__(self, parent=None, margin=0, spacing=-1):
        super().__init__(parent)
        if spacing >= 0:
            self.setSpacing(spacing)
        self._items = []

    def __del__(self):
        item = self.takeAt(0)
        while item:
            item = self.takeAt(0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margin = self.contentsMargins()
        size += QSize(margin.left() + margin.right(), margin.top() + margin.bottom())
        return size

    def _do_layout(self, rect, test_only):
        x = rect.x()
        y = rect.y()
        line_height = 0
        spacing = self.spacing()
        for item in self._items:
            wid = item.widget()
            space_x = spacing
            space_y = spacing
            next_x = x + item.sizeHint().width() + space_x
            if next_x - space_x > rect.right() and line_height > 0:
                x = rect.x()
                y = y + line_height + space_y
                next_x = x + item.sizeHint().width() + space_x
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))
            x = next_x
            line_height = max(line_height, item.sizeHint().height())
        return y + line_height - rect.y()


class _ResponsiveRowLayout(QLayout):
    """Row layout with a flexible leading widget; trailing widgets wrap
    onto following lines when horizontal space is insufficient."""

    MIN_FLEX_WIDTH = 90

    def __init__(self, parent=None, spacing=-1):
        super().__init__(parent)
        if spacing >= 0:
            self.setSpacing(spacing)
        self._items = []

    def __del__(self):
        item = self.takeAt(0)
        while item:
            item = self.takeAt(0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        if not self._items:
            return QSize()
        margin = self.contentsMargins()
        spacing = self.spacing()
        widths = sum(item.sizeHint().width() for item in self._items)
        widths += spacing * max(0, len(self._items) - 1)
        height = max(item.sizeHint().height() for item in self._items)
        return QSize(
            widths + margin.left() + margin.right(),
            height + margin.top() + margin.bottom(),
        )

    def minimumSize(self):
        if not self._items:
            return QSize()
        margin = self.contentsMargins()
        width = max(item.minimumSize().width() for item in self._items)
        height = max(item.minimumSize().height() for item in self._items)
        return QSize(
            width + margin.left() + margin.right(),
            height + margin.top() + margin.bottom(),
        )

    def _do_layout(self, rect, test_only):
        if not self._items:
            return 0
        margin = self.contentsMargins()
        spacing = self.spacing()
        left = rect.x() + margin.left()
        top = rect.y() + margin.top()
        avail_w = max(0, rect.width() - margin.left() - margin.right())

        flex = self._items[0]
        buttons = self._items[1:]
        flex_hint = flex.sizeHint()
        btn_hints = [item.sizeHint() for item in buttons]

        if not buttons:
            if not test_only:
                flex.setGeometry(QRect(left, top, avail_w, flex_hint.height()))
            return flex_hint.height() + margin.top() + margin.bottom()

        btn_total = sum(hint.width() for hint in btn_hints)
        same_line_need = (
            max(flex.minimumSize().width(), self.MIN_FLEX_WIDTH)
            + spacing * len(buttons) + btn_total
        )

        if same_line_need <= avail_w:
            flex_w = max(0, avail_w - btn_total - spacing * len(buttons))
            row_h = max([flex_hint.height()] + [hint.height() for hint in btn_hints])
            if not test_only:
                flex.setGeometry(QRect(
                    left, top + (row_h - flex_hint.height()) // 2,
                    flex_w, flex_hint.height(),
                ))
                x = left + flex_w + spacing
                for item, hint in zip(buttons, btn_hints):
                    item.setGeometry(QRect(
                        x, top + (row_h - hint.height()) // 2,
                        hint.width(), hint.height(),
                    ))
                    x += hint.width() + spacing
            return row_h + margin.top() + margin.bottom()

        # Not enough room: flexible widget takes a full line, buttons flow below.
        if not test_only:
            flex.setGeometry(QRect(left, top, avail_w, flex_hint.height()))
        y = top + flex_hint.height() + spacing
        x = left
        line_h = 0
        for item, hint in zip(buttons, btn_hints):
            if x > left and x + hint.width() > left + avail_w:
                x = left
                y += line_h + spacing
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(x, y, hint.width(), hint.height()))
            x += hint.width() + spacing
            line_h = max(line_h, hint.height())
        return y + line_h + margin.bottom() - rect.y()


class _ArtworkLabel(QLabel):
    """QLabel that scales its pixmap to fit the label width."""

    _placeholder_pix = None

    def __init__(self):
        super().__init__()
        self._pix = None
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    @classmethod
    def _get_placeholder(cls) -> QPixmap:
        if cls._placeholder_pix is None:
            cls._placeholder_pix = themed_pixmap("image-placeholder", 256, 256, role=QPalette.PlaceholderText)
        return cls._placeholder_pix

    def setArtwork(self, pix):
        if pix is not None and not pix.isNull():
            self._pix = pix
        else:
            self._pix = self._get_placeholder()
        self._apply()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._apply()

    def _apply(self):
        if self._pix and not self._pix.isNull() and self.width() > 4 and self.height() > 4:
            scaled = self._pix.scaled(
                self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if self._pix is not self._get_placeholder():
                scaled = round_pixmap(scaled, radius=4)
            self.setPixmap(scaled)
        else:
            self.clear()

    def minimumSizeHint(self):
        return QSize(20, 20)

    def sizeHint(self):
        w = max(self.width(), 20)
        if not self._pix or self._pix.isNull():
            return QSize(20, 20)
        ratio = self._pix.height() / max(self._pix.width(), 1)
        return QSize(w, int(w * ratio))


class _ArtworkEditable(_ArtworkLabel):
    """QLabel that shows artwork with an edit button on hover."""

    edit_requested = Signal()

    def __init__(self):
        super().__init__()
        self._btn = QPushButton(" " + t("artwork.edit"))
        self._btn.setFixedSize(80, 28)
        self._btn.setCursor(Qt.PointingHandCursor)
        self._btn.setIcon(themed_icon("edit", color="#ffffff"))
        self._btn.setIconSize(QSize(14, 14))
        self._btn.setStyleSheet(
            "QPushButton {"
            "  background-color: rgba(0,0,0,0.6);"
            "  color: white;"
            "  border: none;"
            "  border-radius: 4px;"
            "  font-size: 12px;"
            "  padding: 0 6px;"
            "}"
            "QPushButton:hover { background-color: rgba(0,0,0,0.8); }"
        )
        self._btn.hide()
        self._btn.clicked.connect(self.edit_requested.emit)
        self._btn.setParent(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._btn.move(self.width() - self._btn.width() - 6, 6)

    def enterEvent(self, event):
        super().enterEvent(event)
        self._btn.show()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._btn.hide()

    def retranslate(self):
        self._btn.setText(" " + t("artwork.edit"))


class _SeekSlider(QSlider):
    """Slider that jumps to click position (not just page-step)."""

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setValue(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), event.pos().x(), self.width()))
        super().mousePressEvent(event)


class _ArtworkWrapper(QWidget):
    """Wrapper that caps its height based on content type."""

    def __init__(self):
        super().__init__()
        self._is_video = False

    def set_video_mode(self, is_video: bool):
        self._is_video = is_video

    def resizeEvent(self, event):
        super().resizeEvent(event)
        p = self.parentWidget()
        if p:
            ratio = 0.7 if self._is_video else 0.5
            self.setMaximumHeight(max(int(p.height() * ratio), 80))
