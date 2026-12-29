"""Soulseek settings dialog (credentials, sharing, daemon test)."""
from __future__ import annotations

import shutil
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from utils import settings_manager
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
        temp_dir = tempfile.mkdtemp(prefix="yt-dlp-gui-slskd-test-")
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

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.username_entry = QLineEdit(config.get("soulseek_username", "") or "")
        self.username_entry.setPlaceholderText(t("soulseek.settings.username_placeholder"))
        form.addRow(t("soulseek.settings.username"), self.username_entry)

        self.password_entry = QLineEdit(config.get("soulseek_password", "") or "")
        self.password_entry.setEchoMode(QLineEdit.Password)
        form.addRow(t("soulseek.settings.password"), self.password_entry)

        self.share_check = QCheckBox(t("soulseek.settings.share_enabled"))
        self.share_check.setChecked(bool(config.get("soulseek_share_enabled", False)))
        form.addRow("", self.share_check)

        share_row = QHBoxLayout()
        self.share_entry = QLineEdit(config.get("soulseek_share_dir", "") or "")
        self.share_entry.setPlaceholderText(t("soulseek.settings.share_placeholder"))
        self.share_browse = QPushButton("…")
        self.share_browse.setFixedWidth(32)
        self.share_browse.clicked.connect(self._browse_share)
        share_row.addWidget(self.share_entry, 1)
        share_row.addWidget(self.share_browse)
        form.addRow(t("soulseek.settings.share_dir"), share_row)

        layout.addLayout(form)

        account_note = QLabel(t("soulseek.settings.account_note"))
        account_note.setWordWrap(True)
        layout.addWidget(account_note)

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
        self.setMinimumHeight(height)
        self.resize(width, height)
        self._fitted = True

    def _browse_share(self):
        directory = QFileDialog.getExistingDirectory(
            self, t("soulseek.settings.share_dir"), self.share_entry.text() or ""
        )
        if directory:
            self.share_entry.setText(directory)
            self.share_check.setChecked(True)

    def _current_settings(self) -> dict:
        values = settings_manager.get_soulseek_config()
        values.update({
            "soulseek_username": self.username_entry.text().strip(),
            "soulseek_password": self.password_entry.text(),
            "soulseek_share_enabled": self.share_check.isChecked(),
            "soulseek_share_dir": self.share_entry.text().strip(),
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
        QMessageBox.information(
            self,
            t("soulseek.settings.title"),
            t("soulseek.settings.connected", username=username)
            + "\n\n"
            + t("soulseek.settings.account_note"),
        )

    def _on_test_failed(self, message: str):
        self.test_button.setEnabled(True)
        self.status_label.setText(t("soulseek.settings.connection_failed"))
        QMessageBox.critical(self, t("soulseek.settings.title"), message)

    def _save(self):
        values = self._current_settings()
        settings_manager.save_soulseek_config(
            soulseek_username=values["soulseek_username"],
            soulseek_password=values["soulseek_password"],
            soulseek_share_enabled=values["soulseek_share_enabled"],
            soulseek_share_dir=values["soulseek_share_dir"],
        )
        self.accept()
