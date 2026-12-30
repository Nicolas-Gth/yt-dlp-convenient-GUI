import os
import re
import shutil
import unicodedata
from datetime import datetime

from PySide6.QtWidgets import QMessageBox
from PySide6.QtCore import Qt

from utils.i18n_utils import t
from utils.settings_utils import settings_manager

from .metadata import _extract_template_info


class FilesRestructureMixin:
    """Mixin that provides folder restructuring and template handling."""

    def _prompt_restructure_template(self, filepaths=None):
        """Open the template dialog and return the chosen template (or None)."""
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QPushButton, QLabel
        )
        from PySide6.QtCore import QSize
        from utils.settings_utils import settings_manager
        from utils.theme_utils import muted_icon

        _TEMPLATE_PRESETS = [
            ("{artist} - {title}", "format.template_preset_default"),
            ("{Y}-{m}-{d} - {artist} - {title}", "format.template_preset_date_artist"),
            ("{Y}{m}{d}_{H}{M}{S}_{title}", "format.template_preset_date_time"),
            ("{tracknumber} - {artist} - {title}", "format.template_preset_track_artist"),
            ("{artist}/{album}/{artist} - {title}", "format.template_preset_artist_album"),
            ("{artist}/{album}/{tracknumber} - {title}", "format.template_preset_album_track"),
            ("{title}", "format.template_preset_simple"),
        ]

        dlg = QDialog(self)
        dlg.setWindowTitle(
            t("files.restructure_title") if filepaths else t("files.restructure_folder")
        )
        dlg.setMinimumWidth(620)
        layout = QVBoxLayout(dlg)
        layout.setSpacing(8)

        # Template row: entry + presets dropdown + info button
        template_row = QHBoxLayout()
        template_entry = QLineEdit()
        default_template = settings_manager.get_setting("last_output_template", "")
        template_entry.setText(default_template)
        template_entry.setClearButtonEnabled(True)
        template_row.addWidget(template_entry, 1)

        template_presets = QComboBox()
        template_presets.setCursor(Qt.PointingHandCursor)
        for template_val, label_key in _TEMPLATE_PRESETS:
            template_presets.addItem(t(label_key), template_val)
        template_presets.addItem(t("format.template_preset_custom"), None)
        current_text = template_entry.text().strip()
        idx = template_presets.findData(current_text)
        template_presets.setCurrentIndex(idx if idx >= 0 else template_presets.count() - 1)
        template_presets.currentIndexChanged.connect(
            lambda i: template_entry.setText(template_presets.itemData(i) or template_entry.text())
        )
        template_row.addWidget(template_presets)

        info_btn = QPushButton()
        info_btn.setIcon(muted_icon("info"))
        info_btn.setIconSize(QSize(14, 14))
        info_btn.setFlat(True)
        info_btn.setCursor(Qt.PointingHandCursor)
        info_btn.setFixedSize(20, 20)
        info_btn.clicked.connect(
            lambda: QMessageBox.information(dlg, t("format.template_info_title"), t("format.template_info_text"))
        )
        template_row.addWidget(info_btn)

        layout.addLayout(template_row)

        hint_label = QLabel(t("files.restructure_hint"))
        hint_label.setWordWrap(True)
        layout.addWidget(hint_label)

        if filepaths:
            # Selected files list (max 5, then summary)
            MAX_VISIBLE = 5
            remaining = len(filepaths) - MAX_VISIBLE
            names = [os.path.basename(fp) for fp in filepaths[:MAX_VISIBLE]]
            if remaining > 0:
                names.append(t("files.restructure_more_selected").format(n=remaining))
            files_label = QLabel("\n".join(f"  • {n}" for n in names))
            files_label.setWordWrap(True)
            layout.addWidget(files_label)

        # OK / Cancel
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

        # Prevent Enter from closing without going through accept
        dlg.keyPressEvent_orig = dlg.keyPressEvent
        def _key_handler(event):
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                focused = dlg.focusWidget()
                if focused is template_entry:
                    dlg.accept()
                    return
            dlg.keyPressEvent_orig(event)
        dlg.keyPressEvent = _key_handler

        dlg.ensurePolished()
        dlg.layout().activate()
        dlg.adjustSize()
        fixed_height = max(
            dlg.sizeHint().height(),
            dlg.minimumSizeHint().height(),
            dlg.layout().minimumSize().height(),
        )
        dlg.setFixedHeight(fixed_height)

        # Some window managers still allow a brief vertical drag before
        # applying the fixed-height constraint; snap back immediately.
        def _resize_event(event):
            QDialog.resizeEvent(dlg, event)
            if dlg.height() != fixed_height:
                dlg.resize(dlg.width(), fixed_height)
        dlg.resizeEvent = _resize_event

        if dlg.exec() != QDialog.Accepted:
            return None
        template = template_entry.text().strip()
        if not template:
            return None
        return template

    def _restructure_selected_files(self, rows):
        """Open a template dialog and restructure the selected files."""
        filepaths = self._get_selected_filepaths(rows)
        if not filepaths:
            return
        template = self._prompt_restructure_template(filepaths)
        if not template:
            return
        settings_manager.set_setting("last_output_template", template)
        self._reorganize_selected(filepaths, template)

    def _on_restructure_folder(self):
        """Open a template dialog and restructure all files in the folder."""
        filepaths = []
        for r in range(self._files_table.rowCount()):
            item = self._files_table.item(r, 0)
            if item:
                fp = item.data(Qt.UserRole)
                if fp and os.path.isfile(fp):
                    filepaths.append(fp)
        if not filepaths:
            return
        template = self._prompt_restructure_template()
        if not template:
            return
        settings_manager.set_setting("last_output_template", template)
        self._reorganize_selected(filepaths, template)

    _TEMPLATE_VAR_RE = re.compile(r'\{(\w+)\}')
    _FILENAME_ILLEGAL_RE = re.compile(r'[!?:#%&{}<>|*$@~/\\]')
    _DATE_TOKENS = ('Y', 'y', 'm', 'd', 'H', 'M', 'S', 'B', 'b')

    def _reorganize_selected(self, filepaths: list, template: str):
        """Move/rename the given *filepaths* according to *template*."""
        directory = self.path_entry.text().strip()
        if not directory or not os.path.isdir(directory):
            return
        moved_from = set()
        for filepath in filepaths:
            if not os.path.isfile(filepath):
                continue
            new_relpath = self._resolve_file_template(filepath, template)
            if not new_relpath:
                continue
            new_path = os.path.join(directory, new_relpath)
            new_path = unicodedata.normalize('NFC', new_path)
            orig_ext = os.path.splitext(filepath)[1]
            new_ext = os.path.splitext(new_path)[1]
            if new_ext.lower() != orig_ext.lower():
                new_path += orig_ext
            if os.path.normpath(filepath) == os.path.normpath(new_path):
                continue
            target_dir = os.path.dirname(new_path)
            if target_dir and not os.path.exists(target_dir):
                os.makedirs(target_dir, exist_ok=True)
            if os.path.exists(new_path):
                base, ext = os.path.splitext(new_path)
                counter = 1
                while os.path.exists(new_path):
                    new_path = f"{base} ({counter}){ext}"
                    counter += 1
            try:
                shutil.move(filepath, new_path)
                moved_from.add(os.path.dirname(filepath))
            except Exception as e:
                QMessageBox.warning(
                    self._files_tab, t("files.reorganize_error"),
                    t("files.reorganize_error_detail").format(src=filepath, dst=new_path, error=str(e))
                )
        self._remove_empty_dirs(directory, moved_from)
        self._files_pending_refresh = True
        self.refresh_files_list()

    def _resolve_file_template(self, filepath: str, template: str) -> str:
        """Resolve a filename template using existing file metadata."""
        info = _extract_template_info(filepath)
        mtime = os.path.getmtime(filepath)
        dt = datetime.fromtimestamp(mtime)
        tokens = {t: '' for t in self._DATE_TOKENS}
        for t in self._DATE_TOKENS:
            try:
                tokens[t] = dt.strftime(f'%{t}')
            except (ValueError, OSError):
                tokens[t] = ''

        def replace_var(m):
            name = m.group(1)
            if name in tokens:
                return tokens[name].replace('/', '_').replace('\\', '_')
            if name in info:
                return info[name].replace('/', '_').replace('\\', '_')
            return m.group(0)

        raw_name = self._TEMPLATE_VAR_RE.sub(replace_var, template)
        # sanitize each path component
        sanitized = '/'.join(
            self._sanitize_path_component(part) for part in raw_name.split('/')
        )
        return sanitized

    @staticmethod
    def _sanitize_path_component(component: str) -> str:
        """Strip characters that are illegal in file/directory names."""
        sanitized = FilesRestructureMixin._FILENAME_ILLEGAL_RE.sub('', component)
        s = sanitized.strip()
        if not s or s in ('.', '..'):
            return '_'
        while len(s.encode('utf-8')) > 200:
            s = s[:-1]
        return unicodedata.normalize('NFC', s)

    @staticmethod
    def _remove_empty_dirs(root_dir: str, moved_from: set):
        """Remove directories in *moved_from* that became empty after moves.
        Walks upward until a non-empty directory or *root_dir* is reached."""
        if not root_dir or not os.path.isdir(root_dir):
            return
        root_dir = os.path.normpath(root_dir)
        for src_dir in sorted(moved_from, key=lambda d: d.count(os.sep), reverse=True):
            current = os.path.normpath(src_dir)
            while current and current.startswith(root_dir) and current != root_dir:
                try:
                    if not os.listdir(current):
                        os.rmdir(current)
                        current = os.path.dirname(current)
                    else:
                        break
                except OSError:
                    break

