from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QFrame, QSplitter, QLabel,
    QSizePolicy, QGroupBox, QPushButton, QSlider, QTextEdit,
    QLineEdit, QComboBox, QMessageBox, QCheckBox, QMenu, QStackedWidget, QStyle
)
from PySide6.QtGui import QIcon
from PySide6.QtCore import Qt, QTimer, QFileSystemWatcher, QSize
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from config import INFO_ICON_PATH
from utils.i18n_utils import t
from utils.theme_utils import is_dark_mode
from utils.settings_utils import settings_manager

from .widgets import _ArtworkLabel, _SeekSlider, _ArtworkWrapper, _ArtworkEditable
from ..common.table_style import apply_table_style


class FilesSetupMixin:
    """Mixin that creates the files-tab UI."""

    def setup_files_tab(self):
        """Create the file browser tab and add it to the QTabWidget."""
        self._files_tab = QWidget()
        layout = QVBoxLayout(self._files_tab)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        self._files_splitter = splitter
        self._restoring_files_splitter = False
        self._files_splitter_restored = False
        self._files_splitter_save_timer = QTimer(self)
        self._files_splitter_save_timer.setSingleShot(True)
        self._files_splitter_save_timer.timeout.connect(self._save_files_splitter_position)
        splitter.splitterMoved.connect(self._on_files_splitter_moved)

        # ── Left: file table ──
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 4, 8)
        left_layout.setSpacing(0)

        # ── Operations group (batch + structure) ──
        operations_group = QGroupBox(t("files.operations_title"))
        self._files_operations_group = operations_group
        operations_layout = QVBoxLayout(operations_group)
        operations_layout.setContentsMargins(5, 10, 5, 8)
        operations_layout.setSpacing(8)

        # Batch identification button row
        batch_row = QHBoxLayout()
        batch_row.setSpacing(6)
        self._files_batch_btn = QPushButton(t("batch.button"))
        self._files_batch_btn.setCursor(Qt.PointingHandCursor)
        batch_icon = "assets/ui/search-icon-light.svg" if is_dark_mode() else "assets/ui/search-icon-dark.svg"
        self._files_batch_btn.setIcon(QIcon(batch_icon))
        self._files_batch_btn.setIconSize(QSize(16, 16))
        self._files_batch_btn.clicked.connect(self._on_batch_identify)
        batch_row.addWidget(self._files_batch_btn)

        self._files_normalize_btn = QPushButton(t("files.normalize_volume"))
        self._files_normalize_btn.setCursor(Qt.PointingHandCursor)
        normalize_icon = QIcon.fromTheme("audio-volume-high")
        if normalize_icon.isNull():
            normalize_icon = QIcon.fromTheme("multimedia-volume-control")
        self._files_normalize_btn.setIcon(normalize_icon)
        self._files_normalize_btn.setIconSize(QSize(16, 16))
        self._files_normalize_btn.clicked.connect(self._on_normalize_files)
        batch_row.addWidget(self._files_normalize_btn)

        self._files_remove_empty_btn = QPushButton(t("files.remove_empty_folders"))
        self._files_remove_empty_btn.setCursor(Qt.PointingHandCursor)
        self._files_remove_empty_btn.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        self._files_remove_empty_btn.setIconSize(QSize(16, 16))
        self._files_remove_empty_btn.clicked.connect(self._on_remove_empty_folders)
        batch_row.addWidget(self._files_remove_empty_btn)

        batch_row.addStretch()
        operations_layout.addLayout(batch_row)

        # ── Structure group (inside operations group) ──
        structure_group = QGroupBox(t("files.structure_title"))
        self._files_structure_group = structure_group
        structure_layout = QVBoxLayout(structure_group)
        structure_layout.setContentsMargins(5, 10, 5, 8)
        structure_layout.setSpacing(6)

        structure_row = QHBoxLayout()
        structure_row.setSpacing(6)

        default_template = settings_manager.get_setting("last_output_template", "")
        self._files_template_entry = QLineEdit(default_template or "{artist} - {title}")
        self._files_template_entry.setPlaceholderText(t("format.template_placeholder"))

        self._files_template_presets = QComboBox()
        self._files_template_presets.setCursor(Qt.PointingHandCursor)
        _TEMPLATE_PRESETS = [
            ("{artist} - {title}",          "format.template_preset_default"),
            ("{Y}-{m}-{d} - {artist} - {title}", "format.template_preset_date_artist"),
            ("{Y}{m}{d}_{H}{M}{S}_{title}", "format.template_preset_date_time"),
            ("{tracknumber} - {artist} - {title}", "format.template_preset_track_artist"),
            ("{artist}/{album}/{artist} - {title}", "format.template_preset_artist_album"),
            ("{artist}/{album}/{tracknumber} - {title}", "format.template_preset_album_track"),
            ("{title}",                      "format.template_preset_simple"),
        ]
        for template_val, label_key in _TEMPLATE_PRESETS:
            self._files_template_presets.addItem(t(label_key), template_val)
        self._files_template_presets.addItem(t("format.template_preset_custom"), None)
        self._files_template_presets.currentIndexChanged.connect(self._on_files_template_preset_changed)

        if default_template:
            for i in range(self._files_template_presets.count()):
                if self._files_template_presets.itemData(i) == default_template:
                    self._files_template_presets.blockSignals(True)
                    self._files_template_presets.setCurrentIndex(i)
                    self._files_template_presets.blockSignals(False)
                    break

        self._files_template_info_btn = QPushButton()
        self._files_template_info_btn.setIcon(QIcon(INFO_ICON_PATH))
        self._files_template_info_btn.setIconSize(QSize(14, 14))
        self._files_template_info_btn.setFlat(True)
        self._files_template_info_btn.setCursor(Qt.PointingHandCursor)
        self._files_template_info_btn.setFixedSize(20, 20)
        self._files_template_info_btn.clicked.connect(
            lambda: QMessageBox.information(self, t("format.template_info_title"), t("format.template_info_text"))
        )

        self._files_apply_format_btn = QPushButton(t("files.apply_format"))
        self._files_apply_format_btn.setCursor(Qt.PointingHandCursor)
        self._files_apply_format_btn.clicked.connect(self._on_apply_format_clicked)

        structure_row.addWidget(self._files_template_entry, 1)
        structure_row.addWidget(self._files_template_presets)
        structure_row.addWidget(self._files_template_info_btn)
        structure_row.addWidget(self._files_apply_format_btn)
        structure_layout.addLayout(structure_row)
        operations_layout.addWidget(structure_group)
        left_layout.addWidget(operations_group)

        files_group = QGroupBox("")
        self._files_group = files_group
        files_layout = QVBoxLayout(files_group)
        files_layout.setContentsMargins(5, 10, 5, 8)

        # Search bar + column selector above the file table
        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setSpacing(6)
        self._files_search = QLineEdit()
        self._files_search.setPlaceholderText(t("files.search_placeholder"))
        self._files_search.setClearButtonEnabled(True)
        self._files_search.textChanged.connect(self._on_files_search_changed)
        search_row.addWidget(self._files_search, 1)
        self._files_columns_btn = QPushButton(t("files.columns_label"))
        self._files_columns_btn.setCursor(Qt.PointingHandCursor)
        menu = QMenu(self._files_columns_btn)
        for idx, (key, header_key) in enumerate(self._COLUMNS):
            action = menu.addAction(t(header_key))
            action.setCheckable(True)
            action.setData((idx, key))
            action.toggled.connect(self._toggle_column)
        menu.aboutToShow.connect(self._update_columns_menu)
        self._files_columns_btn.setMenu(menu)
        search_row.addWidget(self._files_columns_btn)

        self._files_refresh_btn = QPushButton(t("files.refresh"))
        self._files_refresh_btn.setCursor(Qt.PointingHandCursor)
        self._files_refresh_btn.setIcon(QIcon(
            "assets/ui/refresh-icon-light.svg" if is_dark_mode() else "assets/ui/refresh-icon-dark.svg"
        ))
        self._files_refresh_btn.clicked.connect(self.refresh_files_list)
        search_row.addWidget(self._files_refresh_btn)
        files_layout.addLayout(search_row)

        self._files_table = QTableWidget(0, 10)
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
        self._files_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._files_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._files_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._files_table.verticalHeader().setVisible(False)
        apply_table_style(self._files_table)
        hdr = self._files_table.horizontalHeader()
        for i in range(10):
            hdr.setSectionResizeMode(i, QHeaderView.Interactive)
        hdr.setStretchLastSection(True)
        hdr.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hdr.sectionResized.connect(self._on_section_resized)
        hdr.sortIndicatorChanged.connect(self._save_sort_column)
        self._files_table.itemSelectionChanged.connect(self._on_file_selected)
        self._files_table.setContextMenuPolicy(Qt.CustomContextMenu)
        self._files_table.customContextMenuRequested.connect(self._on_files_context_menu)

        _h_scroll = self._files_table.horizontalScrollBar()
        _original_scroll_to = self._files_table.scrollTo
        def _no_h_scroll(index, hint=QAbstractItemView.EnsureVisible):
            h = _h_scroll.value()
            _original_scroll_to(index, hint)
            _h_scroll.setValue(h)
        self._files_table.scrollTo = _no_h_scroll
        self._apply_column_visibility()
        files_layout.addWidget(self._files_table, 1)
        left_layout.addWidget(files_group, 1)
        splitter.addWidget(left)

        # ── Right: detail panel ──
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(4, 8, 8, 8)
        right_layout.setSpacing(0)

        detail_group = QGroupBox(t("metadata.group_title"))
        self._detail_group = detail_group
        detail_layout = QVBoxLayout(detail_group)
        detail_layout.setContentsMargins(0, 5, 0, 0)

        self._files_artwork = _ArtworkEditable()
        self._files_artwork.edit_requested.connect(self._on_edit_artwork_clicked)
        self._current_detail_filepath = None

        # Audio/video player
        self._audio_output = QAudioOutput()
        self._media_player = QMediaPlayer()
        self._media_player.setAudioOutput(self._audio_output)
        self._video_widget = QVideoWidget()
        self._video_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._video_widget.setStyleSheet("background: transparent;")
        self._video_widget.hide()
        self._media_player.setVideoOutput(self._video_widget)
        self._media_player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._media_player.positionChanged.connect(self._on_position_changed)
        self._media_player.durationChanged.connect(self._on_duration_changed)
        self._seeking = False

        self._play_btn = QPushButton()
        self._play_btn.setFixedSize(28, 24)
        self._play_btn.setCursor(Qt.PointingHandCursor)
        self._play_btn.setEnabled(False)
        self._play_btn.clicked.connect(self._on_play_clicked)
        self._play_btn.setStyleSheet("QPushButton { padding: 0; text-align: center; }")
        self._update_play_icon(is_playing=False)

        self._seek_slider = _SeekSlider(Qt.Horizontal)
        self._seek_slider.setEnabled(False)
        self._seek_slider.setRange(0, 0)
        self._seek_slider.sliderPressed.connect(self._on_slider_pressed)
        self._seek_slider.sliderReleased.connect(self._on_slider_released)

        self._elapsed_label = QLabel("0:00")
        self._elapsed_label.setStyleSheet("QLabel { color: palette(dark); font-size: 11px; padding: 0; margin: 0; }")
        self._total_label = QLabel("0:00")
        self._total_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._total_label.setStyleSheet("QLabel { color: palette(dark); font-size: 11px; padding: 0; margin: 0; }")

        player_bar = QHBoxLayout()
        player_bar.setContentsMargins(0, 0, 0, 0)
        player_bar.setSpacing(3)
        player_bar.addWidget(self._play_btn)
        player_bar.addWidget(self._elapsed_label)
        player_bar.addWidget(self._seek_slider, 1)
        player_bar.addWidget(self._total_label)

        self._edit_btn_bar = QWidget()
        self._edit_btn_bar.hide()
        ebl = QHBoxLayout(self._edit_btn_bar)
        ebl.setContentsMargins(0, 0, 0, 0)
        ebl.setSpacing(6)
        self._identify_btn = QPushButton(t("button.identify"))
        self._identify_btn.setCursor(Qt.PointingHandCursor)
        identify_icon = "assets/ui/search-icon-light.svg" if is_dark_mode() else "assets/ui/search-icon-dark.svg"
        self._identify_btn.setIcon(QIcon(identify_icon))
        self._identify_btn.setIconSize(QSize(16, 16))
        self._identify_btn.clicked.connect(self._on_identify_metadata)
        ebl.addWidget(self._identify_btn)
        ebl.addStretch()
        self._edit_reset_btn = QPushButton(t("button.reset"))
        self._edit_reset_btn.setCursor(Qt.PointingHandCursor)
        self._edit_reset_btn.clicked.connect(self._on_reset_metadata)
        ebl.addWidget(self._edit_reset_btn)
        self._edit_save_btn = QPushButton(t("button.save"))
        self._edit_save_btn.setCursor(Qt.PointingHandCursor)
        self._edit_save_btn.clicked.connect(self._on_save_metadata)
        ebl.addWidget(self._edit_save_btn)

        artwork_wrapper = _ArtworkWrapper()
        self._artwork_wrapper = artwork_wrapper
        aw = QVBoxLayout(artwork_wrapper)
        aw.setContentsMargins(5, 5, 5, 8)
        aw.setSpacing(6)
        self._video_stack = QStackedWidget()
        self._video_stack.addWidget(self._files_artwork)
        self._video_stack.addWidget(self._video_widget)
        aw.addWidget(self._video_stack)
        aw.addLayout(player_bar)
        aw.addWidget(self._edit_btn_bar)

        self._modified_rows = set()

        self._files_meta = QTableWidget(0, 2)
        self._files_meta.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self._files_meta.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self._files_meta.setSelectionMode(QAbstractItemView.NoSelection)
        self._files_meta.verticalHeader().setVisible(False)
        self._files_meta.horizontalHeader().setVisible(False)
        self._files_meta.setShowGrid(False)
        self._files_meta.setFrameShape(QFrame.NoFrame)
        self._files_meta.setStyleSheet(
            "QTableWidget { border: none; background: transparent; }"
            "QTableWidget::item { padding: 2px 4px; }"
        )
        self._edited = False
        mhdr = self._files_meta.horizontalHeader()
        mhdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        mhdr.setSectionResizeMode(1, QHeaderView.Stretch)

        detail_layout.addWidget(artwork_wrapper)

        # Splitter between meta table and lyrics
        self._meta_splitter = QSplitter(Qt.Vertical)
        self._meta_splitter.setChildrenCollapsible(False)
        self._meta_splitter.addWidget(self._files_meta)

        # Lyrics label + search button + edit
        lyrics_bottom = QWidget()
        lbl = QVBoxLayout(lyrics_bottom)
        lbl.setContentsMargins(0, 4, 0, 0)
        lbl.setSpacing(2)

        lyrics_header = QHBoxLayout()
        self._lyrics_label = QLabel(t("files.lyrics"))
        self._lyrics_label.setStyleSheet("QLabel { color: palette(dark); }")
        self._lyrics_label.hide()
        lyrics_header.addWidget(self._lyrics_label)
        lyrics_header.addStretch()
        self._lyrics_search_btn = QPushButton(t("lyrics.search"))
        self._lyrics_search_btn.setCursor(Qt.PointingHandCursor)
        lyrics_search_icon = "assets/ui/search-icon-light.svg" if is_dark_mode() else "assets/ui/search-icon-dark.svg"
        self._lyrics_search_btn.setIcon(QIcon(lyrics_search_icon))
        self._lyrics_search_btn.setIconSize(QSize(16, 16))
        self._lyrics_search_btn.clicked.connect(self._on_search_lyrics)
        self._lyrics_search_btn.hide()
        lyrics_header.addWidget(self._lyrics_search_btn)
        lbl.addLayout(lyrics_header)

        self._lyrics_edit = QTextEdit()
        self._lyrics_edit.setAcceptRichText(False)
        self._lyrics_edit.setPlaceholderText(t("files.no_lyrics"))
        self._lyrics_edit.textChanged.connect(self._on_lyrics_changed)
        self._lyrics_edit.setStyleSheet("QTextEdit { border: none; background: transparent; }")
        self._lyrics_edit.hide()
        lbl.addWidget(self._lyrics_edit)
        self._meta_splitter.addWidget(lyrics_bottom)
        self._meta_splitter.setSizes([300, 80])

        detail_layout.addWidget(self._meta_splitter, 1)

        right_layout.addWidget(detail_group, 1)
        splitter.addWidget(right)

        splitter.setSizes([400, 200])
        layout.addWidget(splitter, 1)

        self.tabs.addTab(self._files_tab, t("tabs.files"))
        self.tabs.currentChanged.connect(self._on_tab_changed)

        # ── Watcher to avoid full rescans on every tab switch ──
        self._files_last_directory = None
        self._files_pending_refresh = True
        self._files_list_loaded = False
        self._file_watcher = QFileSystemWatcher(self)
        self._file_watcher.directoryChanged.connect(self._on_watcher_changed)
        self._file_watcher.fileChanged.connect(self._on_watcher_changed)
        self.path_entry.textChanged.connect(self._on_download_path_changed)
        self._update_files_group_title()

    def _on_files_splitter_moved(self, *_args):
        if getattr(self, '_restoring_files_splitter', False):
            return
        self._files_splitter_save_timer.start(200)

    def _save_files_splitter_position(self):
        splitter = getattr(self, '_files_splitter', None)
        if splitter is None:
            return
        sizes = splitter.sizes()
        if len(sizes) == 2 and sizes[0] > 0 and sizes[1] > 0:
            settings_manager.set_setting(
                "files_splitter_sizes", [int(sizes[0]), int(sizes[1])]
            )

    def _restore_files_splitter_position(self):
        if getattr(self, '_files_splitter_restored', False):
            return
        self._files_splitter_restored = True
        splitter = getattr(self, '_files_splitter', None)
        if splitter is None:
            return
        saved = settings_manager.get_setting("files_splitter_sizes")
        if not isinstance(saved, (list, tuple)) or len(saved) != 2:
            return
        try:
            left, right = int(saved[0]), int(saved[1])
        except (TypeError, ValueError):
            return
        if left <= 0 or right <= 0:
            return
        self._restoring_files_splitter = True
        splitter.setSizes([left, right])
        self._restoring_files_splitter = False

    def _update_search_icons(self):
        """Update search button icons (identify & lyrics & batch) based on current theme."""
        icon = "assets/ui/search-icon-light.svg" if is_dark_mode() else "assets/ui/search-icon-dark.svg"
        for attr in ('_identify_btn', '_lyrics_search_btn', '_files_batch_btn'):
            btn = getattr(self, attr, None)
            if btn is not None:
                btn.setIcon(QIcon(icon))
        refresh_icon = "assets/ui/refresh-icon-light.svg" if is_dark_mode() else "assets/ui/refresh-icon-dark.svg"
        if hasattr(self, '_files_refresh_btn') and self._files_refresh_btn is not None:
            self._files_refresh_btn.setIcon(QIcon(refresh_icon))

    def _restore_column_widths(self):
        """Restore file table column widths from settings."""
        self._columns_ready = True
        widths = settings_manager.get_setting("files_table_column_widths")
        if not widths or len(widths) != self._files_table.columnCount():
            return
        self._restoring_widths = True
        hdr = self._files_table.horizontalHeader()
        minimums = {7: 70, 8: 110}
        for i, w in enumerate(widths):
            w = max(w, minimums.get(i, 60))
            hdr.resizeSection(i, w)
        self._restoring_widths = False

    def _on_section_resized(self, logical_index, old_size, new_size):
        """Enforce minimum column widths then persist."""
        if getattr(self, '_restoring_widths', False) or not getattr(self, '_columns_ready', False):
            return
        hdr = self._files_table.horizontalHeader()
        minimums = {7: 70, 8: 110}
        min_w = minimums.get(logical_index, 0)
        if min_w and new_size < min_w:
            self._restoring_widths = True
            hdr.resizeSection(logical_index, min_w)
            self._restoring_widths = False
            return
        widths = [hdr.sectionSize(i) for i in range(hdr.count())]
        settings_manager.set_setting("files_table_column_widths", widths)

    def _save_sort_column(self, logical_index, order):
        """Persist sort column and order to settings."""
        if getattr(self, '_restoring_widths', False) or not getattr(self, '_columns_ready', False):
            return
        settings_manager.set_setting("files_table_sort", [logical_index, order.value])

    def _restore_sort_column(self):
        """Restore sort column and order from settings."""
        data = settings_manager.get_setting("files_table_sort")
        if not data or len(data) != 2:
            return
        col, order = data
        if 0 <= col < self._files_table.columnCount():
            self._restoring_widths = True
            hdr = self._files_table.horizontalHeader()
            hdr.setSortIndicator(col, Qt.SortOrder(order))
            self._restoring_widths = False

    _COLUMNS = [
        ("filename", "files.filename"),
        ("title", "files.title"),
        ("artist", "files.artist"),
        ("album", "files.column_album"),
        ("genre", "files.column_genre"),
        ("year", "files.column_year"),
        ("track", "files.column_track"),
        ("lyrics", "files.lyrics"),
        ("size", "files.size"),
        ("modified", "files.modified"),
    ]

    def _apply_column_visibility(self):
        visible = settings_manager.get_setting("files_visible_columns")
        if not visible:
            visible = ["filename", "title", "artist", "lyrics", "size", "modified"]
        for idx, (key, _header) in enumerate(self._COLUMNS):
            self._files_table.setColumnHidden(idx, key not in visible)

    def _update_columns_menu(self):
        visible = settings_manager.get_setting("files_visible_columns")
        if not visible:
            visible = ["filename", "title", "artist", "lyrics", "size", "modified"]
        menu = self._files_columns_btn.menu()
        for action in menu.actions():
            if action.isSeparator():
                continue
            _idx, key = action.data()
            action.blockSignals(True)
            action.setChecked(key in visible)
            action.blockSignals(False)

    def _toggle_column(self, checked):
        action = self.sender()
        if action is None:
            return
        idx, key = action.data()
        self._files_table.setColumnHidden(idx, not checked)
        visible = settings_manager.get_setting("files_visible_columns")
        if not visible:
            visible = ["filename", "title", "artist", "lyrics", "size", "modified"]
        if checked and key not in visible:
            visible.append(key)
        elif not checked and key in visible:
            visible.remove(key)
        settings_manager.set_setting("files_visible_columns", visible)
