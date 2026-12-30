import os
import re
from datetime import datetime

from PySide6.QtWidgets import QTableWidgetItem
from PySide6.QtCore import Qt, QTimer

from utils.i18n_utils import t, plural_suffix

from .scanner import FileScanner


class _NumericItem(QTableWidgetItem):
    """QTableWidgetItem that sorts by an internal numeric value."""

    def __init__(self, text: str, value: float):
        super().__init__(text)
        self._sort_value = value

    def __lt__(self, other):
        if isinstance(other, _NumericItem):
            return self._sort_value < other._sort_value
        return super().__lt__(other)


def _track_sort_value(tracknumber: str) -> float:
    """Parse a track-number string into a numeric sort key."""
    match = re.search(r'\d+', tracknumber or "")
    return float(match.group()) if match else 0.0


class FilesListMixin:
    """Mixin that provides file-list scanning and selection."""

    def _on_tab_changed(self, index):
        """Refresh file list only when necessary (first visit or external changes)."""
        if self.tabs.widget(index) is self._files_tab:
            if not getattr(self, '_files_splitter_restored', False):
                QTimer.singleShot(0, self._restore_files_splitter_position)
            current_dir = self.path_entry.text().strip()
            if current_dir != getattr(self, '_files_last_directory', None):
                self._files_pending_refresh = True
                self._files_list_loaded = False

            if not self._files_list_loaded or self._files_pending_refresh:
                # Preserve the file currently shown in the detail panel
                # so that music keeps playing and the panel is not cleared.
                saved = self._current_detail_filepath
                if saved and os.path.isfile(saved):
                    self._files_saved_selection = saved
                self.refresh_files_list()

    def refresh_files_list(self):
        """Scan the output directory recursively in a background thread."""
        directory = self.path_entry.text().strip()
        previous_directory = getattr(self, '_files_last_directory', None)
        directory_changed = previous_directory != directory
        self._files_last_directory = directory
        self._files_pending_refresh = False
        self._files_list_loaded = True

        # If nobody pre-set the file to restore (editor, tab switch…),
        # fall back to the table's current selection. Never carry a selection
        # over when switching to a different folder.
        if directory_changed:
            self._files_saved_selection = None
        elif not getattr(self, '_files_saved_selection', None):
            rows = set(idx.row() for idx in self._files_table.selectedIndexes())
            if rows:
                item = self._files_table.item(min(rows), 0)
                if item:
                    self._files_saved_selection = item.data(Qt.UserRole)

        # Reset watcher
        if hasattr(self, '_file_watcher'):
            dirs = self._file_watcher.directories()
            if dirs:
                self._file_watcher.removePaths(dirs)
            files = self._file_watcher.files()
            if files:
                self._file_watcher.removePaths(files)

        if not directory or not os.path.isdir(directory):
            self._files_table.setRowCount(0)
            self._files_table.setEnabled(True)
            self._files_stack.setCurrentWidget(self._files_table)
            self._show_file_detail(None)
            self._update_files_group_title()
            return

        # Avoid duplicate scans for the same directory
        if getattr(self, '_scanner', None) is not None and self._scanner.isRunning():
            if getattr(self, '_scanner_target_dir', None) == directory:
                return
            # Different directory: stop old thread and start new one
            self._scanner.requestInterruption()
            self._scanner.wait(5000)

        self._scanner_target_dir = directory
        self._scanner = FileScanner(directory, self)
        self._scanner.results_ready.connect(self._on_scanner_finished)

        # Show the centered loading page on first visit or when switching to
        # another folder. On subsequent refreshes of the same folder keep
        # existing rows visible to avoid flicker, selection loss and music
        # interruption.
        self._files_table.setSortingEnabled(False)
        if directory_changed or self._files_table.rowCount() == 0:
            self._files_table.setRowCount(0)
            self._files_stack.setCurrentWidget(self._files_loading_label)
        else:
            self._files_stack.setCurrentWidget(self._files_table)

        self._scanner.start()

    def _on_scanner_finished(self, results, scanned_directory):
        """Populate the file table from the background thread results."""
        # Ignore stale results if the directory changed while scanning
        current_dir = self.path_entry.text().strip()
        if scanned_directory != current_dir:
            return

        selected_filepath = getattr(self, '_files_saved_selection', None)
        current_detail = getattr(self, '_current_detail_filepath', None)
        watched_dirs = set()

        # Build map of existing rows by filepath
        existing_rows = {}
        for r in range(self._files_table.rowCount()):
            item = self._files_table.item(r, 0)
            if item:
                existing_rows[item.data(Qt.UserRole)] = r

        new_files = [r[0] for r in results]
        same_set = set(existing_rows.keys()) == set(new_files)

        # In-place update: same files, only metadata may have changed.
        # No row clearing → no flicker, no selection loss, no music stop.
        if same_set and len(existing_rows) == len(results):
            self._files_table.blockSignals(True)
            self._files_table.setSortingEnabled(False)
            for idx, (filepath, relpath, artist, title, album, genre, year, tracknumber, lyrics, lyr_type, size, mtime) in enumerate(results):
                watched_dirs.add(os.path.dirname(filepath))
                row = existing_rows[filepath]
                self._files_table.item(row, 0).setText(relpath)
                self._files_table.item(row, 1).setText(title)
                self._files_table.item(row, 2).setText(artist)
                self._files_table.item(row, 3).setText(album)
                self._files_table.item(row, 4).setText(genre)
                self._files_table.item(row, 5).setText(year)
                track_item = self._files_table.item(row, 6)
                track_item.setText(tracknumber)
                if isinstance(track_item, _NumericItem):
                    track_item._sort_value = _track_sort_value(tracknumber)
                l_item = self._files_table.item(row, 7)
                l_item.setText(lyrics)
                l_item.setData(Qt.UserRole, lyr_type)
                s_item = self._files_table.item(row, 8)
                if isinstance(s_item, _NumericItem):
                    s_item.setText(_format_size(size))
                    s_item._sort_value = size
                m_item = self._files_table.item(row, 9)
                if isinstance(m_item, _NumericItem):
                    m_item.setText(datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M"))
                    m_item._sort_value = mtime
            self._files_table.resize_columns_to_contents()
            self._files_table.setSortingEnabled(True)
            self._files_table.blockSignals(False)
            self._restore_column_widths()
        else:
            # Full rebuild (files added/removed/reordered)
            self._files_table.blockSignals(True)
            self._files_table.setSortingEnabled(False)
            self._files_table.setRowCount(0)
            self._files_table.setRowCount(len(results))
            ROW_HEIGHT = 24
            selected_row = -1

            for idx, (filepath, relpath, artist, title, album, genre, year, tracknumber, lyrics, lyr_type, size, mtime) in enumerate(results):
                self._files_table.setRowHeight(idx, ROW_HEIGHT)
                watched_dirs.add(os.path.dirname(filepath))

                if selected_filepath and filepath == selected_filepath:
                    selected_row = idx

                name_item = QTableWidgetItem(relpath)
                name_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                name_item.setData(Qt.UserRole, filepath)
                self._files_table.setItem(idx, 0, name_item)

                title_item = QTableWidgetItem(title)
                title_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 1, title_item)

                artist_item = QTableWidgetItem(artist)
                artist_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 2, artist_item)

                album_item = QTableWidgetItem(album)
                album_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 3, album_item)

                genre_item = QTableWidgetItem(genre)
                genre_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 4, genre_item)

                year_item = QTableWidgetItem(year)
                year_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 5, year_item)

                track_item = _NumericItem(tracknumber, _track_sort_value(tracknumber))
                track_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 6, track_item)

                lyrics_item = QTableWidgetItem(lyrics)
                lyrics_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                lyrics_item.setData(Qt.UserRole, lyr_type)
                self._files_table.setItem(idx, 7, lyrics_item)

                size_item = _NumericItem(_format_size(size), size)
                size_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 8, size_item)

                mtime_item = _NumericItem(datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M"), mtime)
                mtime_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self._files_table.setItem(idx, 9, mtime_item)

            self._files_table.resize_columns_to_contents()
            self._restore_sort_column()
            self._files_table.setSortingEnabled(True)
            self._files_table.setEnabled(True)
            self._files_table.blockSignals(False)
            self._restore_column_widths()

            # Restore selection by filepath — row index may have changed due to sorting.
            if selected_filepath:
                self._select_file_in_table(selected_filepath)

            # Only update the detail panel if the selected file changed or was deleted.
            if selected_filepath:
                file_still_exists = any(r[0] == selected_filepath for r in results)
                if file_still_exists:
                    if current_detail != selected_filepath:
                        self._show_file_detail(selected_filepath)
                else:
                    if current_detail == selected_filepath:
                        self._show_file_detail(None)
            elif current_detail is None:
                # No saved selection and panel is empty → show the empty state
                self._show_file_detail(None)

        # Watch directories so we know when to refresh without scanning every time
        if watched_dirs and hasattr(self, '_file_watcher'):
            try:
                self._file_watcher.addPaths(list(watched_dirs))
            except Exception:
                pass

        # Clear the saved selection so the next refresh reads from the table again.
        self._files_saved_selection = None

        # Re-apply search filter if one is active
        if hasattr(self, '_files_search'):
            current_search = self._files_search.text()
            if current_search:
                self._on_files_search_changed(current_search)

        self._files_stack.setCurrentWidget(self._files_table)
        self._update_files_group_title()

    def _update_files_group_title(self):
        """Set the files group title to include the current file count."""
        count = self._files_table.rowCount()
        self._files_group.setTitle(
            t("files.group_title", count=count, count_s=plural_suffix(count))
        )

    def _on_file_selected(self):
        """Show detail for the current file selection."""
        rows = set(idx.row() for idx in self._files_table.selectedIndexes())
        current = {}
        for row in sorted(rows):
            item = self._files_table.item(row, 0)
            if item:
                fp = item.data(Qt.UserRole)
                if fp and os.path.isfile(fp):
                    current[row] = fp
        current_paths = set(current.values())
        order = [
            fp for fp in getattr(self, '_selected_filepaths_order', [])
            if fp in current_paths
        ]
        known = set(order)
        for row in sorted(current):
            fp = current[row]
            if fp not in known:
                order.append(fp)
                known.add(fp)
        self._selected_filepaths_order = order
        if not order:
            self._show_file_detail(None)
            return
        if len(order) > 1:
            self._show_multi_selection_detail(order)
            return
        self._show_file_detail(order[0])

    def _on_files_search_changed(self, text):
        """Filter the file table rows based on the search text."""
        query = text.lower().strip()
        for row in range(self._files_table.rowCount()):
            if not query:
                self._files_table.setRowHidden(row, False)
                continue
            match = False
            for col in range(self._files_table.columnCount()):
                if self._files_table.isColumnHidden(col):
                    continue
                item = self._files_table.item(row, col)
                if item and query in item.text().lower():
                    match = True
                    break
            self._files_table.setRowHidden(row, not match)

    def _on_watcher_changed(self, path):
        """Mark file list as stale — refresh will happen on next explicit request."""
        self._files_pending_refresh = True

    def _on_download_path_changed(self, text):
        """Invalidate cache when download path changes."""
        self._files_pending_refresh = True
        self._files_list_loaded = False
        cache = getattr(self, '_multi_detail_cache', None)
        if cache:
            cache.clear()
        self._selected_filepaths_order = []
        if self.tabs.currentWidget() is self._files_tab:
            self.refresh_files_list()

    def _select_file_in_table(self, filepath):
        """Select the row matching *filepath* in the files table."""
        for r in range(self._files_table.rowCount()):
            item = self._files_table.item(r, 0)
            if item and item.data(Qt.UserRole) == filepath:
                self._files_table.selectRow(r)
                self._files_table.scrollToItem(item)
                return

def _format_size(size: int) -> str:
    """Return a human-readable file size string (e.g. '3.5 MB')."""
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if size < 1024:
            if unit == 'B':
                return f"{size} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"
