from PySide6.QtWidgets import (
    QButtonGroup, QGroupBox, QHBoxLayout, QLineEdit, QPushButton,
    QRadioButton, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt

from utils import settings_manager
from utils.i18n_utils import t


class DownloadSourceMixin:
    """Mixin that creates the source selector and the Soulseek search widgets."""

    def create_source_selection(self):
        """Create the 'Source' fieldset with radios and the URL/search field."""
        self.source_box = QGroupBox(t("source.label"))
        self.source_layout = QVBoxLayout(self.source_box)
        self.source_layout.setContentsMargins(5, 10, 5, 10)
        self.source_layout.setSpacing(8)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)

        self.source_group = QButtonGroup(self)
        self.source_youtube_radio = QRadioButton(t("source.youtube"))
        self.source_soulseek_radio = QRadioButton(t("source.soulseek"))
        for radio in (self.source_youtube_radio, self.source_soulseek_radio):
            radio.setCursor(Qt.PointingHandCursor)
            self.source_group.addButton(radio)

        if self._source_var == "soulseek":
            self.source_soulseek_radio.setChecked(True)
        else:
            self.source_youtube_radio.setChecked(True)

        self.source_youtube_radio.toggled.connect(self._on_source_changed)
        self.source_soulseek_radio.toggled.connect(self._on_source_changed)

        row.addWidget(self.source_youtube_radio)
        row.addWidget(self.source_soulseek_radio)
        row.addStretch()
        self.source_layout.addLayout(row)

        wrapper = QHBoxLayout()
        wrapper.setContentsMargins(5, 0, 5, 0)
        wrapper.addWidget(self.source_box)
        self.settings_layout.addLayout(wrapper)

    def create_search_input(self):
        """Create the search field used in Soulseek mode."""
        self.search_container = QWidget()
        layout = QVBoxLayout(self.search_container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        row = QHBoxLayout()
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText(t("search.placeholder"))
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.returnPressed.connect(self._on_search_click)
        self.search_button = QPushButton(t("search.button"))
        self.search_button.setCursor(Qt.PointingHandCursor)
        self.search_button.clicked.connect(self._on_search_click)
        row.addWidget(self.search_entry, 1)
        row.addWidget(self.search_button)
        layout.addLayout(row)

        self.search_container.hide()
        self.source_layout.addWidget(self.search_container)

    # ------------------------------------------------------------------
    # Mode switching
    # ------------------------------------------------------------------

    def get_selected_source(self) -> str:
        return "soulseek" if self.source_soulseek_radio.isChecked() else "youtube"

    def _on_source_changed(self, checked: bool = False):
        if not checked:
            return
        new_source = self.get_selected_source()
        old_source = self._source_var
        if old_source != new_source:
            self._remember_format(old_source)
            self._source_var = new_source
            self._restore_format_for(new_source)
        settings_manager.set_last_source(new_source)
        self._apply_source_mode()
        if getattr(self, "_widgets_locked", False):
            return
        if new_source == "youtube":
            self.show_soulseek_results_panel(False)

    def _apply_source_mode(self):
        """Show/hide widgets that only make sense for one source."""
        is_soulseek = self.get_selected_source() == "soulseek"

        self.url_container.setVisible(not is_soulseek)
        self.search_container.setVisible(is_soulseek)
        self.playlist_box.setVisible(not is_soulseek)
        if hasattr(self, "mp4_radio"):
            self.mp4_radio.setVisible(not is_soulseek)
        if hasattr(self, "original_radio"):
            self.original_radio.setVisible(is_soulseek)
            if is_soulseek and self.mp4_radio.isChecked():
                self._check_format_silently(4)
            if not is_soulseek and self.original_radio.isChecked():
                self._check_format_silently(1)
        if hasattr(self, "quality_label"):
            self.quality_label.setText(t("quality.label"))

        if not is_soulseek:
            self.show_soulseek_results_panel(False)
        elif not getattr(self, "_widgets_locked", False):
            self.search_button.setEnabled(True)
            self.show_soulseek_results_panel(True)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_search_click(self):
        query = self.search_entry.text().strip()
        if not query:
            self.search_entry.setFocus()
            return
        if self.on_search_callback:
            self.on_search_callback(query)
