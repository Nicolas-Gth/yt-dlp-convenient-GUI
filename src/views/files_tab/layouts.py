from PySide6.QtWidgets import QLayout
from PySide6.QtCore import Qt, QSize, QRect, QPoint


class _BaseLayout(QLayout):
    """Shared item-management boilerplate for the custom layouts."""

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


class _FlowLayout(_BaseLayout):
    """Flow layout that wraps widgets left-to-right, top-to-bottom."""

    def __init__(self, parent=None, margin=0, spacing=-1):
        super().__init__(parent, spacing)

    def _visible_items(self):
        return [
            item for item in self._items
            if item.widget() is None or not item.widget().isHidden()
        ]

    def sizeHint(self):
        items = self._visible_items()
        if not items:
            return QSize()
        margin = self.contentsMargins()
        spacing = self.spacing()
        widths = sum(item.sizeHint().width() for item in items)
        widths += spacing * max(0, len(items) - 1)
        height = max(item.sizeHint().height() for item in items)
        return QSize(
            widths + margin.left() + margin.right(),
            height + margin.top() + margin.bottom(),
        )

    def minimumSize(self):
        items = self._visible_items()
        if not items:
            return QSize()
        size = QSize()
        for item in items:
            size = size.expandedTo(item.minimumSize())
        margin = self.contentsMargins()
        size += QSize(margin.left() + margin.right(), margin.top() + margin.bottom())
        return size

    def _do_layout(self, rect, test_only):
        x = rect.x()
        y = rect.y()
        line_height = 0
        spacing = self.spacing()
        for item in self._visible_items():
            space_x = spacing
            space_y = spacing
            next_x = x + item.sizeHint().width() + space_x
            if next_x - space_x > rect.x() + rect.width() and line_height > 0:
                x = rect.x()
                y = y + line_height + space_y
                next_x = x + item.sizeHint().width() + space_x
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))
            x = next_x
            line_height = max(line_height, item.sizeHint().height())
        return y + line_height - rect.y()


class _ResponsiveRowLayout(_BaseLayout):
    """Row layout with a flexible leading widget; trailing widgets wrap
    onto following lines when horizontal space is insufficient."""

    MIN_FLEX_WIDTH = 90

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


class _RightGroupRowLayout(_BaseLayout):
    """Row with one left widget and a right-aligned group that wraps below
    the left widget when horizontal space runs out."""

    def _visible_items(self):
        return [
            item for item in self._items
            if item.widget() is None or not item.widget().isHidden()
        ]

    def sizeHint(self):
        items = self._visible_items()
        if not items:
            return QSize()
        margin = self.contentsMargins()
        spacing = self.spacing()
        widths = sum(item.sizeHint().width() for item in items)
        widths += spacing * max(0, len(items) - 1)
        height = max(item.sizeHint().height() for item in items)
        return QSize(
            widths + margin.left() + margin.right(),
            height + margin.top() + margin.bottom(),
        )

    def minimumSize(self):
        items = self._visible_items()
        if not items:
            return QSize()
        margin = self.contentsMargins()
        width = max(item.minimumSize().width() for item in items)
        height = max(item.minimumSize().height() for item in items)
        return QSize(
            width + margin.left() + margin.right(),
            height + margin.top() + margin.bottom(),
        )

    def _do_layout(self, rect, test_only):
        items = self._visible_items()
        if not items:
            return 0
        margin = self.contentsMargins()
        spacing = self.spacing()
        left = rect.x() + margin.left()
        top = rect.y() + margin.top()
        avail_w = max(0, rect.width() - margin.left() - margin.right())

        left_item = items[0]
        right_items = items[1:]
        left_hint = left_item.sizeHint()
        right_hints = [item.sizeHint() for item in right_items]

        def _left_height(width):
            widget = left_item.widget()
            if widget is not None and widget.hasHeightForWidth():
                return max(left_hint.height(), widget.heightForWidth(width))
            return left_hint.height()

        if not right_items:
            left_w = min(left_hint.width(), avail_w)
            left_h = _left_height(left_w)
            if not test_only:
                left_item.setGeometry(QRect(left, top, left_w, left_h))
            return left_h + margin.top() + margin.bottom()

        right_total = sum(h.width() for h in right_hints)
        right_total += spacing * (len(right_items) - 1)
        if left_hint.width() + spacing + right_total <= avail_w:
            row_h = max([left_hint.height()] + [h.height() for h in right_hints])
            if not test_only:
                left_item.setGeometry(QRect(
                    left, top + (row_h - left_hint.height()) // 2,
                    left_hint.width(), left_hint.height(),
                ))
                x = left + avail_w - right_total
                for item, hint in zip(right_items, right_hints):
                    item.setGeometry(QRect(
                        x, top + (row_h - hint.height()) // 2,
                        hint.width(), hint.height(),
                    ))
                    x += hint.width() + spacing
            return row_h + margin.top() + margin.bottom()

        left_w = min(left_hint.width(), avail_w)
        left_h = _left_height(left_w)
        if not test_only:
            left_item.setGeometry(QRect(left, top, left_w, left_h))
        y = top + left_h + spacing
        x = left
        line_h = 0
        for item, hint in zip(right_items, right_hints):
            if x > left and x + hint.width() > left + avail_w:
                x = left
                y += line_h + spacing
                line_h = 0
            if not test_only:
                item.setGeometry(QRect(x, y, hint.width(), hint.height()))
            x += hint.width() + spacing
            line_h = max(line_h, hint.height())
        return y + line_h + margin.bottom() - rect.y()
