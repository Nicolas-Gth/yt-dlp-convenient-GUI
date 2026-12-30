import os
import warnings

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QTableWidgetItem

from utils.i18n_utils import t
from views.common.pixmap_utils import qpixmap_from_data

from .artwork import _PLACEHOLDER
from .constants import _FIELD_KEYS, _FIELD_LABELS, MIXED_FLAG_ROLE
from .metadata import (
    _load_audio, _extract_artwork_data, _extract_all_metadata, _tag_label,
)

_MULTI_CACHE_LIMIT = 256


def _file_signature(filepath):
    try:
        st = os.stat(filepath)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


class _MultiDetailWorker(QThread):
    """Extract metadata and raw cover data for a multi-selection off the UI thread."""

    ready = Signal(int, list)

    def __init__(self, token, filepaths, parent=None):
        super().__init__(parent)
        self.token = token
        self.filepaths = list(filepaths)

    def run(self):
        results = []
        for fp in self.filepaths:
            if self.isInterruptionRequested():
                return
            meta = {}
            cover_data = None
            try:
                audio = _load_audio(fp)
                if audio is not None:
                    meta = dict(_extract_all_metadata(audio))
                    cover_data = _extract_artwork_data(audio)
            except Exception:
                pass
            results.append((fp, _file_signature(fp), meta, cover_data))
        if not self.isInterruptionRequested():
            self.ready.emit(self.token, results)


class FilesMultiDetailMixin:
    """Mixin that handles multi-selection metadata and artwork stacks."""

    def _cancel_multi_scan(self):
        """Invalidate any pending multi-selection scan."""
        self._multi_scan_token = getattr(self, '_multi_scan_token', 0) + 1
        worker = getattr(self, '_multi_worker', None)
        if worker is not None and worker.isRunning():
            worker.requestInterruption()
        return self._multi_scan_token

    def _invalidate_multi_cache(self, filepaths):
        cache = getattr(self, '_multi_detail_cache', None)
        if not cache:
            return
        for fp in filepaths:
            cache.pop(fp, None)

    def _store_multi_cache_entry(self, filepath, entry):
        cache = getattr(self, '_multi_detail_cache', None)
        if cache is None:
            cache = {}
            self._multi_detail_cache = cache
        cache[filepath] = entry
        while len(cache) > _MULTI_CACHE_LIMIT:
            cache.pop(next(iter(cache)), None)

    def _get_cached_multi_entry(self, filepath):
        cache = getattr(self, '_multi_detail_cache', None)
        if not cache:
            return None
        sig = _file_signature(filepath)
        if sig is None:
            return None
        entry = cache.get(filepath)
        if entry is not None and entry[0] == sig:
            return entry
        return None

    def _show_multi_selection_detail(self, filepaths):
        """Populate the detail panel for a multi-file selection."""
        filepaths = [fp for fp in filepaths if fp and os.path.isfile(fp)]
        if not filepaths:
            self._show_file_detail(None)
            return
        if len(filepaths) == 1:
            self._show_file_detail(filepaths[0])
            return

        token = self._cancel_multi_scan()
        self._media_player.stop()
        self._multi_filepaths = list(filepaths)
        self._current_detail_filepath = None
        self._current_is_video = False
        self._update_detail_title()
        self._identify_btn.setText(t("batch.identify_selected"))
        self._artwork_wrapper.set_video_mode(False)
        self._video_stack.setCurrentWidget(self._files_artwork)
        self._artwork_wrapper.show()
        self._player_bar_widget.hide()
        self._play_btn.setEnabled(False)
        self._seek_slider.setEnabled(False)
        self._seek_slider.setValue(0)
        self._elapsed_label.setText("0:00")
        self._total_label.setText("0:00")
        # No lyrics block for a multi-file selection.
        self._set_lyrics_panel_visible(False)
        self._lyrics_label.hide()
        self._lyrics_edit.hide()
        self._lyrics_search_btn.hide()

        cache = getattr(self, '_multi_detail_cache', None)
        if cache is None:
            cache = {}
            self._multi_detail_cache = cache
        entries = []
        missing = []
        for fp in filepaths:
            entry = self._get_cached_multi_entry(fp)
            entries.append(entry)
            if entry is None:
                missing.append(fp)

        if missing:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore', RuntimeWarning)
                try:
                    self._files_meta.itemChanged.disconnect(self._on_meta_item_changed)
                except (TypeError, RuntimeError):
                    pass
            self._clear_meta_panel()
            self._meta_stack.setCurrentWidget(self._meta_loading_label)
            self._modified_rows.clear()
            self._edited = False
            self._edit_reset_btn.hide()
            self._edit_save_btn.hide()
            self._edit_btn_bar.show()
            worker = _MultiDetailWorker(token, missing, self)
            worker.ready.connect(self._on_multi_detail_data_ready)
            worker.finished.connect(lambda w=worker: self._clear_multi_worker(w))
            worker.finished.connect(worker.deleteLater)
            self._multi_worker = worker
            worker.start()
            return

        self._populate_multi_selection_detail(filepaths, entries)

    def _clear_multi_worker(self, worker):
        if getattr(self, '_multi_worker', None) is worker:
            self._multi_worker = None

    def _on_multi_detail_data_ready(self, token, results):
        if token != getattr(self, '_multi_scan_token', None):
            return
        filepaths = list(getattr(self, '_multi_filepaths', None) or [])
        if not filepaths:
            return
        by_fp = {}
        for fp, sig, meta, cover_data in results:
            entry = [sig, meta, cover_data, None]
            if sig is not None:
                self._store_multi_cache_entry(fp, entry)
            by_fp[fp] = entry
        entries = []
        for fp in filepaths:
            entry = by_fp.get(fp) or self._get_cached_multi_entry(fp)
            entries.append(entry)
        self._populate_multi_selection_detail(filepaths, entries)

    def _populate_multi_selection_detail(self, filepaths, entries):
        all_meta = []
        cover_items = []
        for idx, fp in enumerate(filepaths):
            entry = entries[idx] if idx < len(entries) else None
            md = entry[1] if entry and entry[1] else {}
            all_meta.append(md)
            if len(cover_items) < 10:
                pix = None
                if entry and entry[2]:
                    pix = entry[3]
                    if pix is None:
                        pix = qpixmap_from_data(entry[2])
                        entry[3] = pix
                if pix is None or pix.isNull():
                    pix = _PLACEHOLDER
                cover_items.append((fp, pix))
        self._files_artwork.setArtworkPile(
            [pix for _fp, pix in cover_items],
            keys=[fp for fp, _pix in cover_items],
        )

        fixed_fields = ('title', 'artist', 'album', 'year', 'tracknumber', 'genre')
        fixed_rows = []
        for field in fixed_fields:
            vals = set()
            for md in all_meta:
                val = ''
                for cand in _FIELD_KEYS[field]:
                    if md.get(cand):
                        val = md[cand]
                        break
                vals.add(val)
            is_mixed = len(vals) != 1
            value = t("metadata.mixed") if is_mixed else next(iter(vals))
            fixed_rows.append((field, t(_FIELD_LABELS[field]), value, is_mixed))

        rem_per_file = []
        for md in all_meta:
            d = dict(md)
            for field in fixed_fields:
                for cand in _FIELD_KEYS[field]:
                    d.pop(cand, None)
            rem_per_file.append(d)
        remaining_keys = sorted(
            set().union(*(set(d.keys()) for d in rem_per_file)) if rem_per_file else set(),
            key=lambda k: k.lower(),
        )
        remaining_rows = []
        for key in remaining_keys:
            vals = {d.get(key, '') for d in rem_per_file}
            is_mixed = len(vals) != 1
            value = t("metadata.mixed") if is_mixed else next(iter(vals))
            remaining_rows.append((key, _tag_label(key), value, is_mixed))

        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)
            try:
                self._files_meta.itemChanged.disconnect(self._on_meta_item_changed)
            except (TypeError, RuntimeError):
                pass
        self._files_meta.blockSignals(True)
        self._clear_meta_panel()
        self._meta_stack.setCurrentWidget(self._files_meta)
        self._modified_rows.clear()
        self._edited = False
        self._edit_reset_btn.hide()
        self._edit_save_btn.hide()
        self._edit_btn_bar.show()

        self._files_meta.setRowCount(1 + len(fixed_rows) + len(remaining_rows))
        row = 0
        self._files_meta.setRowHeight(row, 22)
        ki = QTableWidgetItem(t("metadata.files_name"))
        ki.setFlags(Qt.NoItemFlags)
        self._files_meta.setItem(row, 0, ki)
        vi = QTableWidgetItem(t("metadata.mixed"))
        vi.setFlags(Qt.ItemIsEnabled)
        vi.setData(MIXED_FLAG_ROLE, True)
        self._files_meta.setItem(row, 1, vi)
        row += 1

        for key, label, value, is_mixed in fixed_rows:
            self._files_meta.setRowHeight(row, 22)
            ki = QTableWidgetItem(label)
            ki.setFlags(Qt.NoItemFlags)
            ki.setData(Qt.UserRole, key)
            self._files_meta.setItem(row, 0, ki)
            vi = QTableWidgetItem(value)
            vi.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
            vi.setData(Qt.UserRole, key)
            if is_mixed:
                vi.setData(MIXED_FLAG_ROLE, True)
            self._files_meta.setItem(row, 1, vi)
            row += 1

        for key, label, value, is_mixed in remaining_rows:
            self._files_meta.setRowHeight(row, 22)
            ki = QTableWidgetItem(label)
            ki.setFlags(Qt.NoItemFlags)
            ki.setData(Qt.UserRole, key)
            self._files_meta.setItem(row, 0, ki)
            vi = QTableWidgetItem(value)
            vi.setFlags(Qt.ItemIsEnabled | Qt.ItemIsEditable)
            vi.setData(Qt.UserRole, key)
            if is_mixed:
                vi.setData(MIXED_FLAG_ROLE, True)
            self._files_meta.setItem(row, 1, vi)
            row += 1

        self._files_meta.blockSignals(False)
        self._files_meta.itemChanged.connect(self._on_meta_item_changed)

    def _targets_have_artwork(self, targets):
        for fp in targets:
            entry = self._get_cached_multi_entry(fp)
            if entry is not None:
                if entry[2]:
                    return True
                continue
            try:
                audio = _load_audio(fp)
                if audio is not None and _extract_artwork_data(audio):
                    return True
            except Exception:
                pass
        return False

