from typing import List

from PySide6.QtCore import QEvent, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QGroupBox, QHBoxLayout, QHeaderView,
    QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from utils.i18n_utils import t, plural_suffix
from utils.settings_utils import settings_manager

from soulseek.models import SoulseekFile, is_audio
from soulseek.search import normalize_text
from ..common.table_style import apply_table_style
from ..progress_tab.widgets import TextProgressBar

_MAX_DISPLAYED_RESULTS = 500


class _SoulseekResultsTable(QTableWidget):
    """Table that tracks hover, click and drag interactions by row."""

    hoverRowChanged = Signal(int)
    rowPressed = Signal(int, int, int)   # row, column, keyboard modifiers
    rowDragged = Signal(int)             # row currently under the cursor
    dragFinished = Signal()

    def __init__(self, rows: int, columns: int, parent=None):
        super().__init__(rows, columns, parent)
        self._hover_row = -1
        self._last_click_modifiers = Qt.NoModifier
        self._dragging = False
        self._drag_last_row = -1
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.viewport().installEventFilter(self)

    def _set_hover_row(self, row: int):
        if row == self._hover_row:
            return
        self._hover_row = row
        self.viewport().update()
        self.hoverRowChanged.emit(row)

    def watch_row_widget(self, widget: QWidget, row: int):
        widget.setProperty("hover_row", row)
        widget.installEventFilter(self)

    def clear_hover(self):
        self._set_hover_row(-1)

    def last_click_modifiers(self):
        return self._last_click_modifiers

    def eventFilter(self, obj, event):
        event_type = event.type()
        is_viewport = obj is self.viewport()

        if event_type == QEvent.MouseButtonPress:
            self._last_click_modifiers = event.modifiers()
            if is_viewport and event.button() == Qt.LeftButton:
                index = self.indexAt(event.position().toPoint())
                if index.isValid():
                    self._dragging = True
                    self._drag_last_row = index.row()
                    self.rowPressed.emit(
                        index.row(), index.column(), int(event.modifiers().value)
                    )
            else:
                self._dragging = False

        elif event_type in (QEvent.Enter, QEvent.MouseMove):
            row = None
            if is_viewport:
                if hasattr(event, "position"):
                    row = self.indexAt(event.position().toPoint()).row()
            else:
                prop = obj.property("hover_row")
                if prop is not None:
                    row = int(prop)
            if row is not None and row >= 0:
                self._set_hover_row(row)
                if self._dragging and row != self._drag_last_row:
                    self._drag_last_row = row
                    self.rowDragged.emit(row)

        elif event_type == QEvent.MouseButtonRelease:
            if self._dragging:
                self._dragging = False
                self._drag_last_row = -1
                self.dragFinished.emit()

        elif event_type == QEvent.Leave:
            if is_viewport:
                self._set_hover_row(-1)
            elif obj.property("hover_row") is not None:
                self._set_hover_row(-1)

        return super().eventFilter(obj, event)


def _format_size(size: int) -> str:
    if not size:
        return ""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return ""


def _format_duration(seconds: int) -> str:
    seconds = int(seconds or 0)
    if seconds <= 0:
        return ""
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


class SoulseekResultsMixin:
    """Mixin that builds the search results panel in the right-hand column."""

    def create_results_panel(self):
        self.results_container = QWidget()
        self.results_container.setMinimumWidth(250)
        layout = QVBoxLayout(self.results_container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.results_group = QGroupBox(t("soulseek.results.title"))
        group_layout = QVBoxLayout(self.results_group)
        group_layout.setContentsMargins(7, 5, 7, 5)
        group_layout.setSpacing(6)

        # Indeterminate bar shown while slskd collects peer responses.
        self.soulseek_progress = TextProgressBar()
        self.soulseek_progress.setRange(0, 0)
        self.soulseek_progress.setTextVisible(True)
        self.soulseek_progress.setFormat(t("search.searching"))
        self.soulseek_progress.setAlignment(Qt.AlignCenter)
        self.soulseek_progress.hide()
        group_layout.addWidget(self.soulseek_progress)

        self.soulseek_results_table = _SoulseekResultsTable(0, 9)
        self.soulseek_results_table.setHorizontalHeaderLabels([
            "",
            t("soulseek.column.artist"),
            t("soulseek.column.title"),
            t("soulseek.column.album"),
            t("soulseek.column.format"),
            t("soulseek.column.bitrate"),
            t("soulseek.column.size"),
            t("soulseek.column.duration"),
            t("soulseek.column.peer"),
        ])
        self.soulseek_results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.soulseek_results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.soulseek_results_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.soulseek_results_table.setFocusPolicy(Qt.NoFocus)
        self.soulseek_results_table.verticalHeader().setVisible(False)
        self.soulseek_results_table.verticalHeader().setDefaultSectionSize(24)
        apply_table_style(self.soulseek_results_table, min_section_size=24)
        header = self.soulseek_results_table.horizontalHeader()
        for column in range(9):
            header.setSectionResizeMode(column, QHeaderView.Interactive)
        # The checkbox column is fixed: it must never be resized.
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.setStretchLastSection(True)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setSortIndicatorShown(False)
        header.setSectionsClickable(True)
        self.soulseek_results_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.soulseek_results_table.setSortingEnabled(False)

        header.resizeSection(0, 28)
        default_widths = [130, 150, 130, 70, 85, 75, 70, 110]
        for column, width in enumerate(default_widths, start=1):
            header.resizeSection(column, width)

        self._soulseek_restoring_widths = False
        self._soulseek_columns_ready = True
        self._restore_soulseek_column_widths()
        header.sectionResized.connect(self._on_soulseek_section_resized)

        group_layout.addWidget(self.soulseek_results_table, 1)

        layout.addWidget(self.results_group, 1)

        self._soulseek_files: List[SoulseekFile] = []
        self._soulseek_checkboxes: List[QCheckBox] = []
        self._soulseek_holders: List[QWidget] = []
        self._soulseek_result_count = None
        self._soulseek_total_count = None
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder
        self._hover_painted_row = -1
        self._check_anchor = None
        self._suppress_check_updates = False
        self._drag_active = False
        self._drag_target = False
        self._drag_start = -1
        self._drag_range = None
        self._drag_origin_states = []
        self.soulseek_results_table.hoverRowChanged.connect(self._on_results_hover_row)
        self.soulseek_results_table.rowPressed.connect(self._on_results_row_pressed)
        self.soulseek_results_table.rowDragged.connect(self._on_results_row_dragged)
        self.soulseek_results_table.dragFinished.connect(self._on_results_drag_finished)
        header.sectionClicked.connect(self._on_results_header_clicked)

    # ------------------------------------------------------------------
    # Column widths
    # ------------------------------------------------------------------

    def _restore_soulseek_column_widths(self):
        widths = settings_manager.get_setting("soulseek_table_column_widths")
        if not widths or len(widths) != self.soulseek_results_table.columnCount():
            return
        header = self.soulseek_results_table.horizontalHeader()
        self._soulseek_restoring_widths = True
        header.resizeSection(0, 28)
        for column, width in enumerate(widths):
            if column == 0:
                continue
            header.resizeSection(column, max(int(width), 60))
        self._soulseek_restoring_widths = False

    def _on_soulseek_section_resized(self, logical_index, old_size, new_size):
        if self._soulseek_restoring_widths or not self._soulseek_columns_ready:
            return
        if logical_index == 0:
            return
        header = self.soulseek_results_table.horizontalHeader()
        minimum = 60
        if new_size < minimum:
            self._soulseek_restoring_widths = True
            header.resizeSection(logical_index, minimum)
            self._soulseek_restoring_widths = False
            return
        widths = [header.sectionSize(i) for i in range(header.count())]
        settings_manager.set_setting("soulseek_table_column_widths", widths)

    # ------------------------------------------------------------------
    # Visibility
    # ------------------------------------------------------------------

    def show_soulseek_results_panel(self, visible: bool = True):
        if not hasattr(self, "results_container"):
            return
        if visible:
            self.right_stack.setCurrentWidget(self.results_container)
            self.right_stack.show()
            self._ensure_right_panel_size()
        elif self.right_stack.currentWidget() is self.results_container:
            self.hide_right_panel()

    # ------------------------------------------------------------------
    # Population
    # ------------------------------------------------------------------

    def _update_results_title(self, count=None):
        """Show result and selected counts in the group-box title."""
        if count is not None:
            self._soulseek_result_count = count
        count = getattr(self, "_soulseek_result_count", None)
        if count is None:
            self.results_group.setTitle(t("soulseek.results.title"))
            return

        total = getattr(self, "_soulseek_total_count", None) or count
        selected = len(self.get_soulseek_selection())

        if total > count:
            self.results_group.setTitle(
                t(
                    "soulseek.results.title_count_limited",
                    shown=count,
                    shown_s=plural_suffix(count),
                    total=total,
                    selected=selected,
                    selected_s=plural_suffix(selected),
                )
            )
            return

        if count == 0:
            self.results_group.setTitle(
                t("soulseek.results.title_count", count=0, count_s=plural_suffix(0))
            )
            return

        self.results_group.setTitle(
            t(
                "soulseek.results.title_count_selected",
                count=count,
                count_s=plural_suffix(count),
                selected=selected,
                selected_s=plural_suffix(selected),
            )
        )

    def show_soulseek_searching(self):
        self.show_soulseek_results_panel(True)
        self._soulseek_result_count = None
        self._soulseek_total_count = None
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder
        self.soulseek_results_table.horizontalHeader().setSortIndicatorShown(False)
        self._update_results_title()
        self.soulseek_results_table.setRowCount(0)
        self.soulseek_results_table.clear_hover()
        self._hover_painted_row = -1
        self._soulseek_files = []
        self._soulseek_checkboxes = []
        self._soulseek_holders = []
        self._check_anchor = None
        self._suppress_check_updates = False
        self._reset_drag_state()
        self.search_button.setEnabled(False)
        self.soulseek_progress.setFormat(t("search.searching"))
        self.soulseek_progress.setRange(0, 0)
        self.soulseek_progress.show()

    def _stop_soulseek_progress(self):
        self.soulseek_progress.hide()
        self.soulseek_progress.setRange(0, 100)
        self.soulseek_progress.setValue(0)

    def update_soulseek_status(self, text: str):
        if not self.soulseek_progress.isHidden():
            self.soulseek_progress.setFormat(text or t("search.searching"))

    def show_soulseek_error(self, message: str):
        self.search_button.setEnabled(True)
        self._stop_soulseek_progress()
        QMessageBox.critical(self, t("soulseek.error.title"), message)

    def show_soulseek_results(self, files: List[SoulseekFile], groups=None):
        if self.get_selected_source() == "soulseek":
            self.show_soulseek_results_panel(True)
        self.search_button.setEnabled(True)
        self._stop_soulseek_progress()
        # Only audio files belong in the Soulseek results list.
        files = [file for file in files if is_audio(file.filename)]
        self._soulseek_total_count = len(files)
        files = files[:_MAX_DISPLAYED_RESULTS]
        self._soulseek_result_count = len(files)
        self._sort_column = -1
        self._sort_order = Qt.AscendingOrder
        self.soulseek_results_table.horizontalHeader().setSortIndicatorShown(False)
        self._update_results_title()
        self._populate_results(files)

    @staticmethod
    def _file_key(file: SoulseekFile):
        return (file.username or "", (file.filename or "").replace("\\", "/").lower())

    @staticmethod
    def _sort_key(file: SoulseekFile, column: int):
        if column == 1:
            return normalize_text(file.artist)
        if column == 2:
            return normalize_text(file.title or file.basename)
        if column == 3:
            return normalize_text(file.album)
        if column == 4:
            return (file.extension or "").lower()
        if column == 5:
            return file.effective_bitrate
        if column == 6:
            return int(file.size or 0)
        if column == 7:
            return int(file.length or 0)
        if column == 8:
            return normalize_text(file.username)
        return ""

    def _on_results_header_clicked(self, column: int):
        """Sort the results by the clicked column (except the checkbox column)."""
        if column == 0 or not self._soulseek_files:
            return
        if column == self._sort_column:
            self._sort_order = (
                Qt.DescendingOrder
                if self._sort_order == Qt.AscendingOrder
                else Qt.AscendingOrder
            )
        else:
            self._sort_column = column
            self._sort_order = Qt.AscendingOrder

        checked = {self._file_key_from_selection(item) for item in self.get_soulseek_selection()}
        files = sorted(
            self._soulseek_files,
            key=lambda file: self._sort_key(file, column),
            reverse=self._sort_order == Qt.DescendingOrder,
        )
        self._populate_results(files, checked_keys=checked)

        header = self.soulseek_results_table.horizontalHeader()
        header.setSortIndicatorShown(True)
        header.setSortIndicator(column, self._sort_order)

    @staticmethod
    def _file_key_from_selection(item: dict):
        return (
            item.get("username", "") or "",
            str(item.get("filename", "") or "").replace("\\", "/").lower(),
        )

    def _populate_results(self, files: List[SoulseekFile], checked_keys=None):
        table = self.soulseek_results_table
        table.setUpdatesEnabled(False)
        table.setRowCount(0)
        table.clear_hover()
        self._hover_painted_row = -1
        self._soulseek_files = list(files)
        self._soulseek_checkboxes = []
        self._soulseek_holders = []
        self._check_anchor = None
        self._suppress_check_updates = False
        self._reset_drag_state()
        if not files:
            self._update_selection_count()
            table.setUpdatesEnabled(True)
            return

        checked_keys = checked_keys or set()
        table.setRowCount(len(files))
        for row, file in enumerate(files):
            checkbox = QCheckBox()
            checkbox.setChecked(self._file_key(file) in checked_keys)
            checkbox.setCursor(Qt.PointingHandCursor)
            checkbox.setFocusPolicy(Qt.NoFocus)
            checkbox.stateChanged.connect(
                lambda _state, r=row: self._on_checkbox_state_changed(r)
            )

            holder = QWidget()
            holder.setAttribute(Qt.WA_StyledBackground, True)
            holder_layout = QHBoxLayout(holder)
            holder_layout.setContentsMargins(0, 0, 0, 0)
            holder_layout.setAlignment(Qt.AlignCenter)
            holder_layout.addWidget(checkbox, 0, Qt.AlignCenter)
            table.setCellWidget(row, 0, holder)
            table.watch_row_widget(holder, row)
            table.watch_row_widget(checkbox, row)
            self._soulseek_checkboxes.append(checkbox)
            self._soulseek_holders.append(holder)
            table.setRowHeight(row, 24)

            values = [
                file.artist,
                file.title or file.basename,
                file.album,
                file.extension.upper(),
                t("soulseek.lossless") if file.lossless else (
                    f"{file.bitrate} kbps" if file.bitrate else ""
                ),
                _format_size(file.size),
                _format_duration(file.length),
                file.username,
            ]
            for column, value in enumerate(values, start=1):
                item = QTableWidgetItem(str(value or ""))
                table.setItem(row, column, item)

        self._update_selection_count()
        table.setUpdatesEnabled(True)

    # ------------------------------------------------------------------
    # Selection / hover
    # ------------------------------------------------------------------

    def _paint_result_row(self, row: int):
        """Paint hover/selection state for one row (selection wins)."""
        table = self.soulseek_results_table
        if row < 0 or row >= table.rowCount():
            return
        checkboxes = getattr(self, "_soulseek_checkboxes", [])
        checked = row < len(checkboxes) and checkboxes[row].isChecked()
        hovered = row == getattr(table, "_hover_row", -1)
        palette = table.palette()

        if checked:
            background = QBrush(palette.highlight())
            foreground = QBrush(palette.highlightedText())
            holder_style = (
                f"background-color: {palette.highlight().color().name()};"
            )
        elif hovered:
            color = QColor(palette.highlight().color())
            color.setAlpha(40)
            background = QBrush(color)
            foreground = QBrush()
            holder_style = (
                f"background-color: rgba({color.red()}, {color.green()}, "
                f"{color.blue()}, 40);"
            )
        else:
            background = QBrush()
            foreground = QBrush()
            holder_style = ""

        for column in range(1, table.columnCount()):
            item = table.item(row, column)
            if item is not None:
                item.setBackground(background)
                item.setForeground(foreground)

        holders = getattr(self, "_soulseek_holders", [])
        if row < len(holders):
            holders[row].setStyleSheet(holder_style)

    def _on_results_hover_row(self, row: int):
        """Repaint the previous and current row for hover feedback."""
        previous = getattr(self, "_hover_painted_row", -1)
        self._hover_painted_row = row
        if previous != row:
            self._paint_result_row(previous)
        self._paint_result_row(row)

    def refresh_soulseek_highlights(self):
        """Repaint every row (used after a theme change)."""
        for row in range(self.soulseek_results_table.rowCount()):
            self._paint_result_row(row)

    def _clear_current_cell(self):
        """Remove the focus/current-cell highlight left by a click."""
        table = getattr(self, "soulseek_results_table", None)
        if table is not None:
            table.setCurrentIndex(QModelIndex())
            table.clearSelection()

    def _on_checkbox_state_changed(self, row: int):
        if self._suppress_check_updates:
            return
        checkboxes = getattr(self, "_soulseek_checkboxes", [])
        if not (0 <= row < len(checkboxes)):
            return
        shift = bool(self.soulseek_results_table.last_click_modifiers() & Qt.ShiftModifier)
        self._apply_check_range(row, checkboxes[row].isChecked(), shift)

    def _apply_check_range(self, row: int, checked: bool, extend: bool):
        """Apply a checkbox state, extending from the anchor when Shift is held."""
        checkboxes = getattr(self, "_soulseek_checkboxes", [])
        if not (0 <= row < len(checkboxes)):
            return

        anchor = self._check_anchor
        if extend and anchor is not None and 0 <= anchor < len(checkboxes):
            start, end = sorted((anchor, row))
            self._suppress_check_updates = True
            for index in range(start, end + 1):
                checkboxes[index].setChecked(checked)
            self._suppress_check_updates = False
            for index in range(start, end + 1):
                self._paint_result_row(index)
        else:
            checkboxes[row].setChecked(checked)
            self._check_anchor = row
            self._paint_result_row(row)

        self._update_selection_count()
        self._clear_current_cell()

    def _reset_drag_state(self):
        self._drag_active = False
        self._drag_target = False
        self._drag_start = -1
        self._drag_range = None
        self._drag_origin_states = []

    def _on_results_row_pressed(self, row: int, column: int, modifiers: int):
        """A data-cell press starts a click or a drag selection."""
        if column == 0:
            self._reset_drag_state()
            return  # the checkbox handles its own click
        checkboxes = getattr(self, "_soulseek_checkboxes", [])
        if not (0 <= row < len(checkboxes)):
            self._reset_drag_state()
            return

        shift = bool(Qt.KeyboardModifier(modifiers) & Qt.ShiftModifier)
        target = not checkboxes[row].isChecked()
        self._drag_origin_states = [box.isChecked() for box in checkboxes]
        self._apply_check_range(row, target, shift)

        self._drag_active = not shift
        self._drag_target = target
        self._drag_start = row
        self._drag_range = (row, row)

    def _on_results_row_dragged(self, row: int):
        """Extend the drag selection to the row under the cursor."""
        if not self._drag_active:
            return
        checkboxes = getattr(self, "_soulseek_checkboxes", [])
        if not (0 <= row < len(checkboxes)) or self._drag_start < 0:
            return

        start, end = sorted((self._drag_start, row))
        previous = self._drag_range
        self._suppress_check_updates = True
        if previous is not None:
            old_start, old_end = previous
            for index in range(old_start, old_end + 1):
                if index < start or index > end:
                    if 0 <= index < len(self._drag_origin_states):
                        checkboxes[index].setChecked(self._drag_origin_states[index])
        for index in range(start, end + 1):
            checkboxes[index].setChecked(self._drag_target)
        self._suppress_check_updates = False
        self._drag_range = (start, end)
        if previous is not None:
            for index in range(previous[0], previous[1] + 1):
                self._paint_result_row(index)
        for index in range(start, end + 1):
            self._paint_result_row(index)
        self._update_selection_count()
        self._clear_current_cell()

    def _on_results_drag_finished(self):
        self._reset_drag_state()

    def _update_selection_count(self, *_args):
        self._update_results_title()

    def get_soulseek_selection(self) -> List[dict]:
        """Return the checked files as serialisable dicts, in album order."""
        selection = []
        for row, checkbox in enumerate(getattr(self, "_soulseek_checkboxes", [])):
            if not checkbox.isChecked():
                continue
            if row >= len(self._soulseek_files):
                continue
            selection.append(self._soulseek_files[row].as_selection())

        def sort_key(item: dict):
            track = item.get("track_number")
            return (
                (item.get("album") or "").lower(),
                track if track is not None else 0,
                (item.get("filename") or "").lower(),
            )

        selection.sort(key=sort_key)
        return selection

    def retranslate_soulseek_results(self):
        if not hasattr(self, "results_group"):
            return
        self._update_results_title()
        self.soulseek_results_table.setHorizontalHeaderLabels([
            "",
            t("soulseek.column.artist"),
            t("soulseek.column.title"),
            t("soulseek.column.album"),
            t("soulseek.column.format"),
            t("soulseek.column.bitrate"),
            t("soulseek.column.size"),
            t("soulseek.column.duration"),
            t("soulseek.column.peer"),
        ])
        if not self.soulseek_progress.isHidden():
            self.soulseek_progress.setFormat(t("search.searching"))
        self._update_selection_count()
