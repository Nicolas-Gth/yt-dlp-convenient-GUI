import os
import warnings

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import QTableWidgetItem

from utils.i18n_utils import t

from .metadata import (
    _load_audio, _extract_artwork, _extract_all_metadata, _extract_lyrics_text,
    _tag_label, _is_vorbis_comments,
)
from .constants import _FIELD_KEYS, _FIELD_LABELS


class FilesDetailMixin:
    """Mixin that populates the right-side detail panel."""

    def _clear_meta_panel(self):
        """Remove all rows and cell widgets from the metadata table."""
        for r in range(self._files_meta.rowCount()):
            if self._files_meta.cellWidget(r, 1):
                self._files_meta.removeCellWidget(r, 1)
        self._files_meta.setRowCount(0)

    def _set_lyrics_panel_visible(self, visible: bool):
        """Show or hide the lyrics pane and its splitter handle."""
        if not hasattr(self, '_lyrics_panel'):
            return
        if visible:
            self._lyrics_panel.show()
            self._meta_splitter.setHandleWidth(self._meta_splitter_handle_width)
            if self._meta_splitter_sizes:
                self._meta_splitter.setSizes(self._meta_splitter_sizes)
        else:
            sizes = self._meta_splitter.sizes()
            if self._lyrics_panel.isVisible() and len(sizes) == 2 and sizes[1] > 0:
                self._meta_splitter_sizes = sizes
            self._lyrics_panel.hide()
            self._meta_splitter.setHandleWidth(0)

    def _update_detail_title(self):
        """Update the detail group title for single/empty or multi selection."""
        if not hasattr(self, '_detail_group') or self._detail_group is None:
            return
        multi = getattr(self, '_multi_filepaths', None) or []
        if multi:
            self._detail_group.setTitle(
                t("metadata.multi_title", count=len(multi), count_s="s" if len(multi) != 1 else "")
            )
        else:
            self._detail_group.setTitle(t("metadata.group_title"))

    def _show_empty_detail(self):
        if self._current_detail_filepath or getattr(self, '_multi_filepaths', None):
            return  # a file or selection was set since the timer was scheduled
        self._set_lyrics_panel_visible(False)
        self._meta_stack.setCurrentWidget(self._files_empty_label)

    _VIDEO_EXTENSIONS = {'.mp4', '.webm', '.mkv', '.avi', '.mov', '.flv', '.wmv'}

    def _show_file_detail(self, filepath):
        """Populate the right panel with artwork and metadata."""
        self._cancel_multi_scan()
        if filepath is None or not os.path.isfile(filepath):
            self._clear_meta_panel()
            self._files_artwork.setArtwork(None)
            self._artwork_wrapper.set_video_mode(False)
            self._video_stack.setCurrentWidget(self._files_artwork)
            self._artwork_wrapper.hide()
            self._current_detail_filepath = None
            self._current_is_video = False
            self._multi_filepaths = []
            self._update_detail_title()
            self._identify_btn.setText(t("button.identify"))
            self._play_btn.setEnabled(False)
            self._seek_slider.setEnabled(False)
            self._seek_slider.setValue(0)
            self._elapsed_label.setText("0:00")
            self._total_label.setText("0:00")
            self._player_bar_widget.hide()
            self._edit_btn_bar.hide()
            self._lyrics_label.hide()
            self._lyrics_edit.hide()
            self._lyrics_search_btn.hide()
            QTimer.singleShot(0, self._show_empty_detail)
            return

        self._multi_filepaths = []
        self._update_detail_title()
        self._identify_btn.setText(t("button.identify"))
        self._player_bar_widget.show()
        self._artwork_wrapper.show()

        is_video = os.path.splitext(filepath)[1].lower() in self._VIDEO_EXTENSIONS

        if self._current_detail_filepath != filepath:
            self._media_player.stop()
            self._video_stack.setCurrentWidget(self._files_artwork)
            self._media_player.setSource(QUrl.fromLocalFile(filepath))
            self._seek_slider.setValue(0)
        self._current_detail_filepath = filepath
        self._current_is_video = is_video
        self._play_btn.setEnabled(True)
        self._seek_slider.setEnabled(True)

        audio = _load_audio(filepath)
        if audio is None:
            self._clear_meta_panel()
            self._files_artwork.setArtwork(None)
            self._edit_btn_bar.hide()
            self._lyrics_search_btn.hide()
            self._set_lyrics_panel_visible(False)
            return

        # Artwork
        pix = _extract_artwork(audio)
        self._files_artwork.setArtwork(pix if pix and not pix.isNull() else None)

        # Metadata table — clear old cell widgets first
        self._clear_meta_panel()
        self._meta_stack.setCurrentWidget(self._files_meta)
        self._modified_rows.clear()
        self._edited = False
        self._edit_btn_bar.show()
        self._edit_reset_btn.hide()
        self._edit_save_btn.hide()
        self._files_meta.blockSignals(True)

        # Extract values for always-shown fields
        meta_dict = {}
        for k, v in _extract_all_metadata(audio):
            meta_dict[k] = v

        fixed = []
        for field_name in ('title', 'artist', 'album', 'year', 'tracknumber', 'genre'):
            val = ''
            raw_key = ''
            for candidate in _FIELD_KEYS[field_name]:
                if candidate in meta_dict and meta_dict[candidate]:
                    val = meta_dict[candidate]
                    raw_key = candidate
                    break
            fixed.append((field_name, raw_key, val))
            # Remove from meta_dict so they don't appear twice
            for candidate in _FIELD_KEYS[field_name]:
                meta_dict.pop(candidate, None)

        # Remaining tags (sorted alphabetically)
        remaining = sorted(meta_dict.items(), key=lambda r: r[0].lower())

        num_rows = 1 + len(fixed) + len(remaining)  # filename + fixed + remaining
        self._files_meta.setRowCount(num_rows)

        row = 0
        # Filename
        self._files_meta.setRowHeight(row, 22)
        ki = QTableWidgetItem(t("tag.filename"))
        ki.setFlags(Qt.NoItemFlags)
        self._files_meta.setItem(row, 0, ki)
        vi = QTableWidgetItem(os.path.basename(filepath))
        vi.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
        vi.setData(Qt.UserRole, '_filename_')
        self._files_meta.setItem(row, 1, vi)
        row += 1

        # Fixed fields
        for field_name, raw_key, val in fixed:
            self._files_meta.setRowHeight(row, 22)
            ki = QTableWidgetItem(t(_FIELD_LABELS[field_name]))
            ki.setFlags(Qt.NoItemFlags)
            self._files_meta.setItem(row, 0, ki)
            vi = QTableWidgetItem(val)
            vi.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
            vi.setData(Qt.UserRole, field_name)  # store field name, not tag key
            self._files_meta.setItem(row, 1, vi)
            row += 1

        # Remaining tags
        for key, val in remaining:
            self._files_meta.setRowHeight(row, 22)
            ki = QTableWidgetItem(_tag_label(key))
            ki.setFlags(Qt.NoItemFlags)
            ki.setData(Qt.UserRole, key)
            self._files_meta.setItem(row, 0, ki)
            vi = QTableWidgetItem(val)
            vi.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
            vi.setData(Qt.UserRole, key)
            self._files_meta.setItem(row, 1, vi)
            row += 1

        # Lyrics — separate widget below the table
        self._set_lyrics_panel_visible(True)
        lyrics_text = _extract_lyrics_text(audio)
        self._lyrics_edit.blockSignals(True)
        self._lyrics_edit.setPlainText(lyrics_text or '')
        self._lyrics_edit.blockSignals(False)
        self._lyrics_edit.setVisible(True)
        self._lyrics_label.setVisible(True)
        self._lyrics_search_btn.setVisible(True)

        self._files_meta.blockSignals(False)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)
            try:
                self._files_meta.itemChanged.disconnect(self._on_meta_item_changed)
            except (TypeError, RuntimeError):
                pass
        self._files_meta.itemChanged.connect(self._on_meta_item_changed)
