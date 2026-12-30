import os

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QSpinBox, QComboBox,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMessageBox, QLabel, QLayout,
)
from PySide6.QtCore import Qt

from utils.i18n_utils import t
from utils.settings_utils import settings_manager

from ..common.table_style import apply_table_style
from .editor import _apply_tags_to_audio
from .metadata import (
    _load_audio, _extract_all_metadata, _fixed_field_value,
)


class FilesTrackNumberingMixin:
    """Mixin that provides easy track-number assignment for a selection."""

    def _collect_track_records(self, filepaths):
        records = []
        for filepath in filepaths:
            meta = {}
            entry = self._get_cached_multi_entry(filepath)
            if entry is not None and entry[1]:
                meta = entry[1]
            else:
                audio = _load_audio(filepath)
                if audio is not None:
                    meta = dict(_extract_all_metadata(audio))
            name = os.path.basename(filepath)
            title = _fixed_field_value(meta, 'title')
            artist = _fixed_field_value(meta, 'artist')
            records.append({
                'path': filepath,
                'name': name,
                'title': title or os.path.splitext(name)[0],
                'artist': artist,
            })
        return records

    @staticmethod
    def _order_track_records(records, mode):
        if mode == 'filename':
            return sorted(records, key=lambda r: (r['name'].casefold(), r['path']))
        if mode == 'title':
            return sorted(records, key=lambda r: (
                r['title'].casefold(), r['name'].casefold(), r['path']
            ))
        if mode == 'artist':
            return sorted(records, key=lambda r: (
                r['artist'].casefold(), r['title'].casefold(), r['path']
            ))
        return list(records)

    def _on_number_tracks_clicked(self):
        filepaths = list(getattr(self, '_multi_filepaths', None) or [])
        if len(filepaths) < 2:
            return
        self._prompt_track_numbering(filepaths)

    def _on_number_tracks_selected(self, rows):
        filepaths = self._get_selected_filepaths(sorted(rows))
        if not filepaths:
            return
        order = getattr(self, '_selected_filepaths_order', None) or []
        selected_set = set(filepaths)
        ordered = [fp for fp in order if fp in selected_set]
        for fp in filepaths:
            if fp not in ordered:
                ordered.append(fp)
        if ordered:
            filepaths = ordered
        self._prompt_track_numbering(filepaths)

    def _prompt_track_numbering(self, filepaths):
        if not filepaths:
            return
        records = self._collect_track_records(filepaths)

        dlg = QDialog(self)
        dlg.setWindowTitle(t("files.number_tracks"))
        layout = QVBoxLayout(dlg)
        layout.setSpacing(10)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        form = QFormLayout()
        form.setSpacing(8)

        start_spin = QSpinBox()
        start_spin.setRange(0, 9999)
        start_spin.setValue(int(settings_manager.get_setting("track_numbering_start", 1)))
        form.addRow(t("track_numbering.start"), start_spin)

        step_spin = QSpinBox()
        step_spin.setRange(1, 99)
        step_spin.setValue(int(settings_manager.get_setting("track_numbering_step", 1)))
        form.addRow(t("track_numbering.step"), step_spin)

        order_combo = QComboBox()
        order_combo.addItem(t("track_numbering.order_selection"), "selection")
        order_combo.addItem(t("tag.filename"), "filename")
        order_combo.addItem(t("files.title"), "title")
        order_combo.addItem(t("files.artist"), "artist")
        saved_order = settings_manager.get_setting("track_numbering_order", "selection")
        order_index = order_combo.findData(saved_order)
        if order_index >= 0:
            order_combo.setCurrentIndex(order_index)
        form.addRow(t("track_numbering.order"), order_combo)
        layout.addLayout(form)

        layout.addWidget(QLabel(t("track_numbering.preview")))
        preview = QTableWidget(0, 2)
        preview.setHorizontalHeaderLabels([
            t("track_numbering.column_number"), t("files.title"),
        ])
        preview.verticalHeader().setVisible(False)
        preview.setEditTriggers(QAbstractItemView.NoEditTriggers)
        preview.setSelectionMode(QAbstractItemView.NoSelection)
        apply_table_style(preview)
        preview.setFixedSize(380, 180)
        preview.verticalHeader().setDefaultSectionSize(24)
        preview_header = preview.horizontalHeader()
        preview_header.setMinimumSectionSize(24)
        preview_header.setSectionResizeMode(0, QHeaderView.Fixed)
        preview.setColumnWidth(0, 28)
        preview_header.setSectionResizeMode(1, QHeaderView.Stretch)
        layout.addWidget(preview)

        def _numbered_records():
            ordered = self._order_track_records(records, order_combo.currentData())
            start = start_spin.value()
            step = step_spin.value()
            numbered = []
            for idx, record in enumerate(ordered):
                number = start + idx * step
                numbered.append((record, number))
            return numbered

        def _refresh_preview():
            numbered = _numbered_records()
            preview.setRowCount(len(numbered))
            for row, (record, number) in enumerate(numbered):
                preview.setItem(row, 0, QTableWidgetItem(str(number)))
                preview.setItem(row, 1, QTableWidgetItem(record['title']))

        start_spin.valueChanged.connect(lambda _v: _refresh_preview())
        step_spin.valueChanged.connect(lambda _v: _refresh_preview())
        order_combo.currentIndexChanged.connect(lambda _i: _refresh_preview())
        _refresh_preview()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton(t("button.cancel"))
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(dlg.reject)
        btn_row.addWidget(cancel_btn)
        apply_btn = QPushButton(t("artwork.apply"))
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.clicked.connect(dlg.accept)
        apply_btn.setDefault(True)
        btn_row.addWidget(apply_btn)
        layout.addLayout(btn_row)

        if dlg.exec() != QDialog.Accepted:
            return

        reply = QMessageBox.question(
            self,
            t("metadata.apply_to_selection_title"),
            t("metadata.apply_track_numbers_to_selection", count=len(filepaths)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        settings_manager.set_setting("track_numbering_start", start_spin.value())
        settings_manager.set_setting("track_numbering_step", step_spin.value())
        settings_manager.set_setting("track_numbering_order", order_combo.currentData())

        errors = []
        for record, number in _numbered_records():
            filepath = record['path']
            audio = _load_audio(filepath)
            if audio is None or not _apply_tags_to_audio(
                audio, [('tracknumber', str(number))]
            ):
                errors.append(os.path.basename(filepath))
                continue
            try:
                audio.save()
            except Exception:
                errors.append(os.path.basename(filepath))

        self._invalidate_multi_cache(filepaths)
        if errors:
            QMessageBox.warning(
                self,
                t("artwork.error_title"),
                t("metadata.track_number_error", files="\n".join(f" • {n}" for n in errors)),
            )
        self._show_multi_selection_detail(filepaths)
        self.refresh_files_list()
