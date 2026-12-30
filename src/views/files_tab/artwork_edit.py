import os

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QFileDialog, QMessageBox,
    QLayout,
)
from PySide6.QtCore import Qt

from utils.i18n_utils import t

from .metadata import _embed_artwork, _remove_artwork


class FilesArtworkEditMixin:
    """Mixin that handles editing and removing embedded cover art."""

    def _on_edit_artwork_clicked(self):
        """Show a dialog to choose between local file or online search for cover art."""
        multi = list(getattr(self, '_multi_filepaths', None) or [])
        filepath = self._current_detail_filepath or (multi[0] if multi else None)
        if not filepath or not os.path.isfile(filepath):
            return
        targets = multi if len(multi) > 1 else [filepath]
        has_artwork = self._targets_have_artwork(targets)

        dlg = QDialog(self)
        dlg.setWindowTitle(t("artwork.edit_title"))
        layout = QVBoxLayout(dlg)
        layout.setSpacing(12)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        btn_row = QHBoxLayout()
        btn_local = QPushButton(t("artwork.btn_local"))
        btn_local.setCursor(Qt.PointingHandCursor)
        btn_local.clicked.connect(lambda: dlg.done(1))
        btn_row.addWidget(btn_local)

        btn_search = QPushButton(t("artwork.btn_search"))
        btn_search.setCursor(Qt.PointingHandCursor)
        btn_search.clicked.connect(lambda: dlg.done(2))
        btn_row.addWidget(btn_search)

        if has_artwork:
            btn_remove = QPushButton(t("artwork.remove"))
            btn_remove.setCursor(Qt.PointingHandCursor)
            btn_remove.clicked.connect(lambda: dlg.done(3))
            btn_row.addWidget(btn_remove)

        btn_cancel = QPushButton(t("button.cancel"))
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(dlg.reject)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)
        dlg.adjustSize()

        result = dlg.exec()
        if result == 1:
            self._choose_local_artwork(filepath, filepaths=multi or None)
        elif result == 2:
            self._show_cover_selector(filepath, filepaths=multi or None)
        elif result == 3:
            self._remove_artwork_from_targets(targets, filepath)

    def _confirm_apply_artwork_to_selection(self, filepaths):
        """Ask confirmation before applying artwork to multiple files."""
        if len(filepaths) <= 1:
            return True
        reply = QMessageBox.question(
            self,
            t("metadata.apply_to_selection_title"),
            t("metadata.apply_artwork_to_selection", count=len(filepaths)),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def _apply_artwork_to_targets(self, image_data, mime, targets, filepath):
        ok = 0
        for fp in targets:
            if _embed_artwork(fp, image_data, mime):
                ok += 1
        self._invalidate_multi_cache(targets)
        if ok == 0:
            QMessageBox.warning(self, t("artwork.error_title"), t("artwork.error_msg"))
            return False
        if ok < len(targets):
            QMessageBox.warning(self, t("artwork.error_title"), t("artwork.error_msg"))
        if len(targets) > 1:
            self._show_multi_selection_detail(targets)
        else:
            self._show_file_detail(filepath)
        return True

    def _remove_artwork_from_targets(self, targets, filepath):
        if len(targets) > 1:
            reply = QMessageBox.question(
                self,
                t("metadata.apply_to_selection_title"),
                t("metadata.apply_remove_artwork_to_selection", count=len(targets)),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False
        ok = 0
        for fp in targets:
            if _remove_artwork(fp):
                ok += 1
        self._invalidate_multi_cache(targets)
        if ok == 0:
            QMessageBox.warning(self, t("artwork.error_title"), t("artwork.remove_error"))
            return False
        if ok < len(targets):
            QMessageBox.warning(self, t("artwork.error_title"), t("artwork.remove_error"))
        if len(targets) > 1:
            self._show_multi_selection_detail(targets)
        else:
            self._show_file_detail(filepath)
        return True

    def _choose_local_artwork(self, filepath: str, filepaths=None):
        """Let the user pick an image file and embed it."""
        image_path, _ = QFileDialog.getOpenFileName(
            self, t("artwork.file_dialog_title"), "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not image_path or not os.path.isfile(image_path):
            return
        try:
            with open(image_path, 'rb') as f:
                image_data = f.read()
        except Exception as e:
            QMessageBox.warning(self, t("artwork.error_title"), str(e))
            return
        targets = list(filepaths) if filepaths else [filepath]
        if not self._confirm_apply_artwork_to_selection(targets):
            return
        mime = "image/png" if image_path.lower().endswith('.png') else "image/jpeg"
        self._apply_artwork_to_targets(image_data, mime, targets, filepath)
