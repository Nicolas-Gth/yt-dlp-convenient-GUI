from PySide6.QtCore import Qt

from utils.i18n_utils import t

from .metadata import _tag_label
from .constants import MIXED_FLAG_ROLE


class FilesI18nMixin:
    """Mixin that retranslates the files tab."""

    def retranslate_files_tab(self):
        """Update tab and table header labels after a language change."""
        idx = self.tabs.indexOf(self._files_tab)
        if idx >= 0:
            self.tabs.setTabText(idx, t("tabs.files"))
        if hasattr(self, '_files_table') and self._files_table is not None:
            self._files_table.setHorizontalHeaderLabels([
                t("files.filename"),
                t("files.title"),
                t("files.artist"),
                t("files.column_album"),
                t("files.column_genre"),
                t("files.column_year"),
                t("files.column_track"),
                t("files.lyrics"),
                t("files.size"),
                t("files.modified"),
            ])
            for r in range(self._files_table.rowCount()):
                item = self._files_table.item(r, 7)
                if item:
                    lyr_type = item.data(Qt.UserRole)
                    if lyr_type == 'lrc':
                        item.setText('LRC')
                    elif lyr_type == 'txt':
                        item.setText('Txt')
                    else:
                        item.setText(t("table.none"))
        if hasattr(self, '_files_search') and self._files_search is not None:
            self._files_search.setPlaceholderText(t("files.search_placeholder"))
        if hasattr(self, '_files_columns_btn') and self._files_columns_btn is not None:
            menu = self._files_columns_btn.menu()
            if menu is not None:
                for action in menu.actions():
                    if action.isSeparator():
                        continue
                    data = action.data()
                    if data:
                        idx = data[0]
                        if 0 <= idx < len(self._COLUMNS):
                            action.setText(t(self._COLUMNS[idx][1]))
        if hasattr(self, '_files_loading_label') and self._files_loading_label is not None:
            self._files_loading_label.setText(t("files.loading"))
        if hasattr(self, '_files_empty_label') and self._files_empty_label is not None:
            self._files_empty_label.setText(t("files.no_selection"))
        if hasattr(self, '_meta_loading_label') and self._meta_loading_label is not None:
            self._meta_loading_label.setText(t("files.loading"))
        if hasattr(self, '_files_group') and self._files_group is not None:
            self._update_files_group_title()
        if hasattr(self, '_files_operations_group') and self._files_operations_group is not None:
            self._files_operations_group.setTitle(t("files.operations_title"))
        if hasattr(self, '_files_batch_btn') and self._files_batch_btn is not None:
            self._files_batch_btn.setText(t("batch.button"))
        if hasattr(self, '_files_normalize_btn') and self._files_normalize_btn is not None:
            self._files_normalize_btn.setText(t("files.normalize_volume"))
        if hasattr(self, '_files_remove_empty_btn') and self._files_remove_empty_btn is not None:
            self._files_remove_empty_btn.setText(t("files.remove_empty_folders"))
        if hasattr(self, '_files_restructure_folder_btn') and self._files_restructure_folder_btn is not None:
            self._files_restructure_folder_btn.setText(t("files.restructure_folder"))
        if hasattr(self, '_files_columns_btn') and self._files_columns_btn is not None:
            self._files_columns_btn.setText(t("files.columns_label"))
        if hasattr(self, '_files_refresh_btn') and self._files_refresh_btn is not None:
            self._files_refresh_btn.setText(t("files.refresh"))
        if hasattr(self, '_detail_group') and self._detail_group is not None:
            if hasattr(self, '_update_detail_title'):
                self._update_detail_title()
            else:
                self._detail_group.setTitle(t("metadata.group_title"))
        if hasattr(self, '_identify_btn') and self._identify_btn is not None:
            if getattr(self, '_multi_filepaths', None):
                self._identify_btn.setText(t("batch.identify_selected"))
            else:
                self._identify_btn.setText(t("button.identify"))
        if hasattr(self, '_number_tracks_btn') and self._number_tracks_btn is not None:
            self._number_tracks_btn.setText(t("files.number_tracks"))
        if hasattr(self, '_edit_reset_btn') and self._edit_reset_btn is not None:
            self._edit_reset_btn.setText(t("button.reset"))
            self._edit_save_btn.setText(t("button.save"))
        if hasattr(self, '_files_artwork') and self._files_artwork is not None:
            self._files_artwork.retranslate()
        if hasattr(self, '_lyrics_edit') and self._lyrics_edit is not None:
            self._lyrics_edit.setPlaceholderText(t("files.no_lyrics"))
        if hasattr(self, '_lyrics_search_btn') and self._lyrics_search_btn is not None:
            self._lyrics_search_btn.setText(t("lyrics.search"))
        # Retranslate metadata keys (skip row 0 = filename)
        if hasattr(self, '_files_meta') and self._files_meta is not None:
            if self._files_meta.rowCount() > 0:
                if getattr(self, '_multi_filepaths', None):
                    self._files_meta.item(0, 0).setText(t("metadata.files_name"))
                    if self._files_meta.item(0, 1):
                        self._files_meta.item(0, 1).setText(t("metadata.mixed"))
                else:
                    self._files_meta.item(0, 0).setText(t("tag.filename"))
            for r in range(1, self._files_meta.rowCount()):
                item = self._files_meta.item(r, 0)
                if item:
                    raw_key = item.data(Qt.UserRole)
                    if raw_key:
                        item.setText(_tag_label(raw_key))
                if getattr(self, '_multi_filepaths', None):
                    vi = self._files_meta.item(r, 1)
                    if vi and vi.data(MIXED_FLAG_ROLE):
                        vi.setText(t("metadata.mixed"))
