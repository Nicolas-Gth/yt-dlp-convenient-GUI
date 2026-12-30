from typing import Mapping, Optional, Sequence

from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QHeaderView, QMenu, QTableWidget,
)
from PySide6.QtGui import QKeySequence

from utils.i18n_utils import t
from utils.settings_utils import settings_manager

from .table_style import apply_table_style


class CopyableTableWidget(QTableWidget):
    """QTableWidget that supports Ctrl+C to copy selected cells."""

    def __init__(self, *args, copyable: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        self._copyable = copyable

    def keyPressEvent(self, event):
        if self._copyable and event.matches(QKeySequence.Copy):
            self._copy_selection()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if not self._copyable:
            super().contextMenuEvent(event)
            return
        menu = QMenu(self)
        copy_action = menu.addAction(t("table.copy"))
        copy_action.setEnabled(bool(self.selectedIndexes()))
        action = menu.exec(event.globalPos())
        if action == copy_action:
            self._copy_selection()

    def _copy_selection(self):
        selected = self.selectedIndexes()
        if not selected:
            return
        rows = sorted(set(idx.row() for idx in selected))
        cols = sorted(set(idx.column() for idx in selected))
        lines = []
        for r in rows:
            cells = []
            for c in cols:
                item = self.item(r, c)
                cells.append(item.text() if item else '')
            lines.append('\t'.join(cells))
        QApplication.clipboard().setText('\n'.join(lines))


class AppTableWidget(CopyableTableWidget):
    """Reusable application table with optional persistent column widths.

    The widget centralises the shared table styling and the column-width
    plumbing (defaults, minimum widths, fixed columns, restore/save).  Views
    keep only their own behaviour: selection mode, sorting, checkboxes, etc.
    """

    def __init__(
        self,
        rows: int = 0,
        columns: int = 0,
        parent=None,
        *,
        settings_key: Optional[str] = None,
        default_widths: Optional[Sequence[int]] = None,
        min_widths: Optional[Mapping[int, int]] = None,
        fixed_widths: Optional[Mapping[int, int]] = None,
        minimum_width: int = 60,
        column_modes: Optional[Sequence[QHeaderView.ResizeMode]] = None,
        stretch_last: bool = True,
        copyable: bool = True,
    ):
        super().__init__(rows, columns, parent, copyable=copyable)
        self._width_settings_key = settings_key
        self._default_widths = tuple(default_widths or ())
        self._min_widths = dict(min_widths or {})
        self._fixed_widths = dict(fixed_widths or {})
        self._minimum_width = int(minimum_width)
        self._restoring_widths = False
        self._columns_ready = False

        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verticalHeader().setVisible(False)

        allowed_minimums = [self._minimum_width, *self._min_widths.values()]
        if self._fixed_widths:
            allowed_minimums.append(min(self._fixed_widths.values()))
        apply_table_style(self, min_section_size=min(allowed_minimums))

        header = self.horizontalHeader()
        header.setSortIndicatorShown(False)
        if column_modes is not None:
            for column, mode in enumerate(column_modes[:self.columnCount()]):
                header.setSectionResizeMode(column, mode)
        else:
            for column in range(self.columnCount()):
                header.setSectionResizeMode(column, QHeaderView.Interactive)
        for column, width in self._fixed_widths.items():
            if 0 <= column < self.columnCount():
                header.setSectionResizeMode(column, QHeaderView.Fixed)
                header.resizeSection(column, int(width))
        header.setStretchLastSection(bool(stretch_last))
        for column, width in enumerate(self._default_widths[:self.columnCount()]):
            if column in self._fixed_widths:
                continue
            header.resizeSection(column, int(width))

        self._restoring_widths = False
        if self._width_settings_key:
            header.sectionResized.connect(self._on_section_resized)

    @property
    def columns_ready(self) -> bool:
        """True once persisted column widths have been restored (or skipped)."""
        return self._columns_ready

    def _column_minimum(self, column: int) -> int:
        if column in self._fixed_widths:
            return int(self._fixed_widths[column])
        return int(self._min_widths.get(column, self._minimum_width))

    def restore_column_widths(self) -> None:
        """Restore saved widths (if any) and enable width persistence."""
        self._columns_ready = True
        if not self._width_settings_key:
            return
        widths = settings_manager.get_setting(self._width_settings_key)
        if not widths or len(widths) != self.columnCount():
            return
        header = self.horizontalHeader()
        self._restoring_widths = True
        try:
            for column, width in enumerate(widths):
                if column in self._fixed_widths:
                    header.resizeSection(column, int(self._fixed_widths[column]))
                    continue
                try:
                    value = int(width)
                except (TypeError, ValueError):
                    continue
                header.resizeSection(column, max(value, self._column_minimum(column)))
        finally:
            self._restoring_widths = False

    def resize_columns_to_contents(self) -> None:
        """Fit columns to their contents without persisting the result."""
        self._restoring_widths = True
        try:
            self.horizontalHeader().resizeSections(QHeaderView.ResizeToContents)
        finally:
            self._restoring_widths = False

    def _on_section_resized(self, logical_index, old_size, new_size):
        if self._restoring_widths or not self._columns_ready:
            return
        if logical_index in self._fixed_widths:
            return
        header = self.horizontalHeader()
        minimum = self._column_minimum(logical_index)
        if new_size < minimum:
            self._restoring_widths = True
            try:
                header.resizeSection(logical_index, minimum)
            finally:
                self._restoring_widths = False
            return
        widths = [header.sectionSize(i) for i in range(header.count())]
        settings_manager.set_setting(self._width_settings_key, widths)
