"""Soulseek settings dialog (credentials, sharing, daemon test)."""
from __future__ import annotations

import shutil
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QSize, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from utils import settings_manager
from utils.theme_utils import muted_icon
from utils.i18n_utils import t

from soulseek.daemon import SlskdDaemon


class _TestSignals(QObject):
    status = Signal(str)
    ok = Signal(str)
    failed = Signal(str)


class _ConnectionTest(threading.Thread):
    """Start slskd, wait for the Soulseek login, then stop the test daemon."""

    def __init__(self, settings: dict, signals: _TestSignals):
        super().__init__(daemon=True)
        self.settings = settings
        self.signals = signals

    def run(self):
        daemon = None
        temp_dir = tempfile.mkdtemp(prefix="libretto-slskd-test-")
        try:
            # Use an isolated runtime directory so testing credentials can never
            # kill, reuse, or overwrite the daemon of the main application.
            daemon = SlskdDaemon(self.settings, app_dir=Path(temp_dir))
            client = daemon.ensure_running(progress_cb=self._status)
            self.signals.status.emit(t("soulseek.settings.waiting_login"))

            state = client.wait_for_login(timeout=30.0)
            if state:
                username = (
                    state.get("username")
                    or self.settings.get("soulseek_username", "")
                )
                self.signals.ok.emit(str(username))
                return

            tail = daemon.log_tail()
            message = t("soulseek.settings.login_failed")
            if tail:
                message += "\n\n" + tail
            self.signals.failed.emit(message)
        except Exception as exc:
            self.signals.failed.emit(str(exc))
        finally:
            if daemon is not None and not daemon._reused_local:
                daemon.stop()
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _status(self, status: str):
        if status == "download":
            self.signals.status.emit(t("soulseek.settings.downloading_daemon"))
        elif status == "start":
            self.signals.status.emit(t("soulseek.settings.starting_daemon"))
        elif status.startswith("download:"):
            parts = status.split(":")
            if len(parts) == 3 and parts[2].isdigit() and int(parts[2]) > 0:
                percent = int(parts[1]) * 100 // int(parts[2])
                self.signals.status.emit(
                    t("soulseek.settings.downloading_daemon_percent", percent=percent)
                )


class SoulseekSettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("soulseek.settings.title"))
        self.setMinimumWidth(460)
        self._thread = None

        config = settings_manager.get_soulseek_config()
        raw_custom_share_dir = settings_manager.get_setting("soulseek_share_dir", "") or ""
        use_download_dir = bool(config.get("soulseek_share_use_download_dir", True))
        self._custom_share_dir = raw_custom_share_dir
        self._auto_share_active = False

        layout = QVBoxLayout(self)

        account_group = QGroupBox(t("soulseek.settings.account_group"))
        account_layout = QVBoxLayout(account_group)
        account_form = QFormLayout()

        self.username_entry = QLineEdit(config.get("soulseek_username", "") or "")
        self.username_entry.setPlaceholderText(t("soulseek.settings.username_placeholder"))
        account_form.addRow(t("soulseek.settings.username"), self.username_entry)

        self.password_entry = QLineEdit(config.get("soulseek_password", "") or "")
        self.password_entry.setEchoMode(QLineEdit.Password)
        account_form.addRow(t("soulseek.settings.password"), self.password_entry)
        account_layout.addLayout(account_form)

        account_note = QLabel(t("soulseek.settings.account_note"))
        account_note.setWordWrap(True)
        account_layout.addWidget(account_note)
        layout.addWidget(account_group)

        share_group = QGroupBox(t("soulseek.settings.share_group"))
        share_layout = QVBoxLayout(share_group)

        self.share_check = QCheckBox(t("soulseek.settings.share_enabled"))
        self.share_check.setChecked(bool(config.get("soulseek_share_enabled", False)))
        self.share_info_btn = QPushButton()
        self.share_info_btn.setIcon(muted_icon("info"))
        self.share_info_btn.setIconSize(QSize(14, 14))
        self.share_info_btn.setFlat(True)
        self.share_info_btn.setCursor(Qt.PointingHandCursor)
        self.share_info_btn.setFixedSize(20, 20)
        self.share_info_btn.clicked.connect(self._show_share_info)
        share_header = QHBoxLayout()
        share_header.setContentsMargins(0, 0, 0, 0)
        share_header.setSpacing(4)
        share_header.addWidget(self.share_check)
        share_header.addWidget(self.share_info_btn)
        share_header.addStretch()
        share_layout.addLayout(share_header)

        self.share_use_download_check = QCheckBox(t("soulseek.settings.use_download_dir"))
        self.share_use_download_check.setChecked(use_download_dir)
        share_layout.addWidget(self.share_use_download_check)

        self.share_entry = QLineEdit(raw_custom_share_dir)
        self.share_entry.setPlaceholderText(t("soulseek.settings.share_placeholder"))
        share_layout.addWidget(self.share_entry)

        share_warning = QLabel(t("soulseek.settings.share_warning"))
        share_warning.setWordWrap(True)
        share_layout.addWidget(share_warning)
        layout.addWidget(share_group)

        self.share_check.toggled.connect(self._update_share_controls)
        self.share_use_download_check.toggled.connect(self._update_share_controls)
        self._update_share_controls()

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        test_row = QHBoxLayout()
        self.test_button = QPushButton(t("soulseek.settings.test"))
        self.test_button.setCursor(Qt.PointingHandCursor)
        self.test_button.clicked.connect(self._test_connection)
        test_row.addWidget(self.test_button)
        test_row.addStretch()
        layout.addLayout(test_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._fitted = False
        self.setMinimumWidth(500)
        self._fit_content()
        # Recompute once after the dialog is shown with the final font metrics.
        self._fitted = False

    def showEvent(self, event):
        super().showEvent(event)
        if not self._fitted:
            # Word-wrapped labels report a wrong height until their final
            # width is known; recompute once the dialog has a real size.
            self._fit_content()

    def _fit_content(self):
        """Size the dialog so word-wrapped notes are never clipped."""
        layout = self.layout()
        if layout is None:
            return
        layout.activate()
        width = max(500, self.minimumWidth())
        margins = layout.contentsMargins()
        available = max(200, width - margins.left() - margins.right())

        for label in self.findChildren(QLabel):
            if label.wordWrap():
                height = label.heightForWidth(available)
                if height > 0:
                    label.setMinimumHeight(height)

        layout.activate()
        height = max(self.sizeHint().height(), 360)
        self.setFixedSize(width, height)
        self._fitted = True

    def _show_share_info(self):
        QMessageBox.information(
            self,
            t("soulseek.settings.share_info_title"),
            t("soulseek.settings.share_info_text"),
        )

    def _download_dir(self) -> str:
        return settings_manager.get_last_download_directory() or ""

    def _update_share_controls(self, *_args):
        auto = self.share_use_download_check.isChecked()
        if auto:
            if not self._auto_share_active:
                self._custom_share_dir = self.share_entry.text().strip()
                self._auto_share_active = True
            self.share_entry.setText(self._download_dir())
            self.share_entry.setReadOnly(True)
            self.share_entry.setEnabled(False)
        else:
            if self._auto_share_active:
                self.share_entry.setText(self._custom_share_dir)
                self._auto_share_active = False
            self.share_entry.setReadOnly(False)
            self.share_entry.setEnabled(True)

    def _current_settings(self) -> dict:
        values = settings_manager.get_soulseek_config()
        use_download_dir = self.share_use_download_check.isChecked()
        share_dir = (
            self._download_dir() if use_download_dir
            else self.share_entry.text().strip()
        )
        values.update({
            "soulseek_username": self.username_entry.text().strip(),
            "soulseek_password": self.password_entry.text(),
            "soulseek_share_enabled": self.share_check.isChecked(),
            "soulseek_share_use_download_dir": use_download_dir,
            "soulseek_share_dir": share_dir,
        })
        return values

    def _test_connection(self):
        settings = self._current_settings()
        if not settings.get("soulseek_username") or not settings.get("soulseek_password"):
            QMessageBox.warning(
                self, t("soulseek.settings.title"), t("soulseek.settings.credentials_required")
            )
            return

        self.test_button.setEnabled(False)
        self.status_label.setText(t("soulseek.settings.starting_daemon"))

        self._signals = _TestSignals()
        self._signals.status.connect(self.status_label.setText)
        self._signals.ok.connect(self._on_test_ok)
        self._signals.failed.connect(self._on_test_failed)
        self._thread = _ConnectionTest(settings, self._signals)
        self._thread.start()

    def _on_test_ok(self, username: str):
        self.test_button.setEnabled(True)
        self.status_label.setText(t("soulseek.settings.connected", username=username))

    def _on_test_failed(self, message: str):
        self.test_button.setEnabled(True)
        self.status_label.setText(t("soulseek.settings.connection_failed"))
        QMessageBox.critical(self, t("soulseek.settings.title"), message)

    def _save(self):
        values = self._current_settings()
        use_download_dir = self.share_use_download_check.isChecked()
        custom_dir = (
            self._custom_share_dir if use_download_dir
            else self.share_entry.text().strip()
        )
        settings_manager.save_soulseek_config(
            soulseek_username=values["soulseek_username"],
            soulseek_password=values["soulseek_password"],
            soulseek_share_enabled=values["soulseek_share_enabled"],
            soulseek_share_use_download_dir=use_download_dir,
            soulseek_share_dir=custom_dir,
        )
        self.accept()
