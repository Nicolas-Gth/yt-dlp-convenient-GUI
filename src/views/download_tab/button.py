from PySide6.QtWidgets import QPushButton
from PySide6.QtCore import Qt, QSize

from utils.i18n_utils import t
from utils.theme_utils import danger_button_style, primary_button_style, primary_text_color, themed_icon


class DownloadButtonMixin:
    """Mixin that creates the main download button and the stop button."""

    def create_convert_button(self):
        """Create the main convert button."""
        self.convert_button = QPushButton(" " + t("button.download"))
        self.convert_button.setIcon(themed_icon("download", color=primary_text_color()))
        self.convert_button.setIconSize(QSize(18, 18))
        self.convert_button.setCursor(Qt.PointingHandCursor)
        self.convert_button.setStyleSheet(primary_button_style())
        self.convert_button.clicked.connect(self._on_convert_click)
        self.settings_layout.addWidget(self.convert_button, alignment=Qt.AlignCenter)

        self.stop_button = QPushButton(" " + t("button.stop"))
        self.stop_button.setIcon(themed_icon("stop", color="#ffffff"))
        self.stop_button.setIconSize(QSize(16, 16))
        self.stop_button.setCursor(Qt.PointingHandCursor)
        self.stop_button.setStyleSheet(danger_button_style())
        self.stop_button.clicked.connect(self._on_stop_click)
        self.stop_button.hide()
        self.settings_layout.addWidget(self.stop_button, alignment=Qt.AlignCenter)
