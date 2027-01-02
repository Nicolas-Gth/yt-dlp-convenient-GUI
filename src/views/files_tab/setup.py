from pathlib import Path

from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QWidget, QTableWidget,
    QHeaderView, QAbstractItemView, QFrame, QSplitter, QLabel,
    QSizePolicy, QGroupBox, QPushButton,
    QLineEdit, QMenu, QStackedWidget
)
from PySide6.QtCore import Qt, QFileSystemWatcher, QSize
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from utils.i18n_utils import t
from utils.settings_utils import settings_manager
from utils.theme_utils import themed_icon

from .artwork import _ArtworkWrapper, _ArtworkEditable
from .layouts import _FlowLayout, _ResponsiveRowLayout, _RightGroupRowLayout
from .widgets import _SeekSlider, _LyricsEdit, _MetaLabelDelegate, _VolumeButton
from ..common.splitter_state import PersistedSplitter
from ..common.table_widgets import AppTableWidget


def _silence_qt_ffmpeg_logs():
    """Raise FFmpeg's log level to errors so media metadata dumps stay quiet.

    Called after Qt has loaded its FFmpeg multimedia plugin and the bundled
    libavutil, since the plugin resets the log level when initialising.
    """
    import ctypes
    import PySide6

    pyside_paths = list(getattr(PySide6, "__path__", []) or [])
    if pyside_paths:
        pyside_root = Path(pyside_paths[0])
    elif getattr(PySide6, "__file__", None):
        pyside_root = Path(PySide6.__file__).resolve().parent
    else:
        return
    qt_root = pyside_root / "Qt"
    candidates = []
    for subdir in ("lib", "bin", "plugins/multimedia"):
        directory = qt_root / subdir
        if not directory.is_dir():
            continue
        for pattern in ("libavutil.so*", "libavutil*.dylib", "avutil*.dll"):
            candidates.extend(sorted(directory.glob(pattern)))
    for path in candidates:
        try:
            lib = ctypes.CDLL(str(path))
            lib.av_log_set_level(16)  # AV_LOG_ERROR
            return
        except (OSError, AttributeError):
            continue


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
        splitter.setHandleWidth(12)
        self._files_splitter = splitter
        self._files_splitter_restored = False
        self._files_splitter_state = PersistedSplitter(
            splitter, "files_splitter_sizes", owner=self
        )

        # ── Left: file table ──
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 0, 8)
        left_layout.setSpacing(0)

        # ── Download folder selector (linked with the download tab) ──
        path_group = QGroupBox(t("files.selected_folder"))
        self._files_path_box = path_group
        path_box_layout = QVBoxLayout(path_group)
        path_box_layout.setContentsMargins(5, 10, 5, 10)
        path_box_layout.setSpacing(0)

        path_row = QHBoxLayout()
        path_row.setContentsMargins(0, 0, 0, 0)
        self._files_path_entry = QLineEdit()
        self._files_path_entry.setReadOnly(True)
        self._files_path_entry.setCursor(Qt.PointingHandCursor)
        self._files_path_entry.setText(self.path_entry.text())
        if not self._files_path_entry.text():
            self._files_path_entry.setPlaceholderText(t("path.placeholder"))
        self._files_path_entry.mousePressEvent = lambda e: self._on_browse_click()
        path_row.addWidget(self._files_path_entry, 1)
        path_box_layout.addLayout(path_row)
        left_layout.addWidget(path_group)

        # ── Operations group ──
        operations_group = QGroupBox(t("files.operations_title"))
        self._files_operations_group = operations_group
        operations_layout = QVBoxLayout(operations_group)
        operations_layout.setContentsMargins(5, 10, 5, 8)
        operations_layout.setSpacing(8)

        # Batch identification button row (wraps when narrow)
        batch_row_widget = QWidget()
        batch_row = _FlowLayout(batch_row_widget, spacing=6)
        batch_row.setContentsMargins(0, 0, 0, 0)
        self._files_batch_btn = QPushButton(t("batch.button"))
        self._files_batch_btn.setCursor(Qt.PointingHandCursor)
        self._files_batch_btn.setIcon(themed_icon("search"))
        self._files_batch_btn.setIconSize(QSize(16, 16))
        self._files_batch_btn.clicked.connect(self._on_batch_identify)
        batch_row.addWidget(self._files_batch_btn)

        self._files_normalize_btn = QPushButton(t("files.normalize_volume"))
        self._files_normalize_btn.setCursor(Qt.PointingHandCursor)
        self._files_normalize_btn.setIcon(themed_icon("normalize"))
        self._files_normalize_btn.setIconSize(QSize(16, 16))
        self._files_normalize_btn.clicked.connect(self._on_normalize_files)
        batch_row.addWidget(self._files_normalize_btn)

        self._files_remove_empty_btn = QPushButton(t("files.remove_empty_folders"))
        self._files_remove_empty_btn.setCursor(Qt.PointingHandCursor)
        self._files_remove_empty_btn.setIcon(themed_icon("delete"))
        self._files_remove_empty_btn.setIconSize(QSize(16, 16))
        self._files_remove_empty_btn.clicked.connect(self._on_remove_empty_folders)
        batch_row.addWidget(self._files_remove_empty_btn)

        self._files_restructure_folder_btn = QPushButton(t("files.restructure_folder"))
        self._files_restructure_folder_btn.setCursor(Qt.PointingHandCursor)
        self._files_restructure_folder_btn.setIcon(themed_icon("rename"))
        self._files_restructure_folder_btn.setIconSize(QSize(16, 16))
        self._files_restructure_folder_btn.clicked.connect(self._on_restructure_folder)
        batch_row.addWidget(self._files_restructure_folder_btn)

        operations_layout.addWidget(batch_row_widget)
        left_layout.addWidget(operations_group)

        files_group = QGroupBox("")
        self._files_group = files_group
        files_layout = QVBoxLayout(files_group)
        files_layout.setContentsMargins(5, 10, 5, 8)

        # Search bar + column selector above the file table (wraps when narrow)
        search_row_widget = QWidget()
        search_row = _ResponsiveRowLayout(search_row_widget, spacing=6)
        search_row.setContentsMargins(0, 0, 0, 0)
        self._files_search = QLineEdit()
        self._files_search.setPlaceholderText(t("files.search_placeholder"))
        self._files_search.setClearButtonEnabled(True)
        self._files_search.textChanged.connect(self._on_files_search_changed)
        search_row.addWidget(self._files_search)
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
        self._files_refresh_btn.setIcon(themed_icon("refresh"))
        self._files_refresh_btn.clicked.connect(self.refresh_files_list)
        search_row.addWidget(self._files_refresh_btn)
        files_layout.addWidget(search_row_widget)

        self._files_table = AppTableWidget(
            0, 10,
            settings_key="files_table_column_widths",
            min_widths={7: 70, 8: 110},
            minimum_width=60,
            stretch_last=True,
        )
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
        self._files_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self._files_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        hdr = self._files_table.horizontalHeader()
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

        self._files_stack = QStackedWidget()
        self._files_loading_label = QLabel(t("files.loading"))
        self._files_loading_label.setAlignment(Qt.AlignCenter)
        self._files_loading_label.setStyleSheet("QLabel { color: palette(dark); }")
        self._files_stack.addWidget(self._files_loading_label)
        self._files_stack.addWidget(self._files_table)
        files_layout.addWidget(self._files_stack, 1)
        left_layout.addWidget(files_group, 1)
        splitter.addWidget(left)

        # ── Right: detail panel ──
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 8, 8, 8)
        right_layout.setSpacing(0)

        detail_group = QGroupBox(t("metadata.group_title"))
        self._detail_group = detail_group
        # Let the long multi-selection title not alter the panel minimum width.
        detail_group.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        detail_group.setMinimumWidth(200)
        detail_layout = QVBoxLayout(detail_group)
        detail_layout.setContentsMargins(0, 5, 0, 0)

        self._files_artwork = _ArtworkEditable()
        self._files_artwork.edit_requested.connect(self._on_edit_artwork_clicked)
        self._current_detail_filepath = None
        self._multi_filepaths = []
        self._multi_detail_cache = {}
        self._multi_scan_token = 0
        self._multi_worker = None

        # Audio/video player
        self._audio_output = QAudioOutput()
        self._media_player = QMediaPlayer()
        _silence_qt_ffmpeg_logs()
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
        self._elapsed_label.setAlignment(Qt.AlignCenter)
        self._elapsed_label.setStyleSheet("QLabel { color: palette(dark); padding: 0; margin: 0; }")
        self._time_label_width = self._elapsed_label.fontMetrics().horizontalAdvance("88:88") + 4
        self._elapsed_label.setFixedWidth(self._time_label_width)
        self._total_label = QLabel("0:00")
        self._total_label.setAlignment(Qt.AlignCenter)
        self._total_label.setStyleSheet("QLabel { color: palette(dark); padding: 0; margin: 0; }")
        self._total_label.setFixedWidth(self._time_label_width)

        self._volume_btn = _VolumeButton()
        self._volume_btn.clicked.connect(self._on_volume_button_clicked)
        self._volume_slider = self._volume_btn.slider
        self._volume_before_mute = 100
        self._volume_slider.setValue(100)
        self._volume_slider.setAccessibleName("Volume")
        self._volume_slider.valueChanged.connect(self._on_volume_changed)
        self._audio_output.setVolume(self._volume_slider.value() / 100.0)
        self._update_volume_icon()

        self._player_bar_widget = QWidget()
        player_policy = self._player_bar_widget.sizePolicy()
        player_policy.setVerticalPolicy(QSizePolicy.Fixed)
        player_policy.setRetainSizeWhenHidden(True)
        self._player_bar_widget.setSizePolicy(player_policy)
        player_bar = QHBoxLayout(self._player_bar_widget)
        player_bar.setContentsMargins(0, 0, 0, 0)
        player_bar.setSpacing(3)
        player_bar.addWidget(self._play_btn)
        player_bar.addWidget(self._elapsed_label)
        player_bar.addWidget(self._seek_slider, 1)
        player_bar.addWidget(self._total_label)
        player_bar.addWidget(self._volume_btn)

        self._edit_btn_bar = QWidget()
        self._edit_btn_bar.hide()
        ebl = _RightGroupRowLayout(self._edit_btn_bar, spacing=6)
        ebl.setContentsMargins(0, 0, 0, 0)
        left_actions = QWidget()
        left_actions_layout = _FlowLayout(left_actions, spacing=6)
        left_actions_layout.setContentsMargins(0, 0, 0, 0)
        self._identify_btn = QPushButton(t("button.identify"))
        self._identify_btn.setCursor(Qt.PointingHandCursor)
        self._identify_btn.setIcon(themed_icon("search"))
        self._identify_btn.setIconSize(QSize(16, 16))
        self._identify_btn.clicked.connect(self._on_identify_metadata)
        left_actions_layout.addWidget(self._identify_btn)
        self._number_tracks_btn = QPushButton(t("files.number_tracks"))
        self._number_tracks_btn.setCursor(Qt.PointingHandCursor)
        self._number_tracks_btn.setIcon(themed_icon("list-ordered"))
        self._number_tracks_btn.setIconSize(QSize(16, 16))
        self._number_tracks_btn.clicked.connect(self._on_number_tracks_clicked)
        self._number_tracks_btn.hide()
        left_actions_layout.addWidget(self._number_tracks_btn)
        ebl.addWidget(left_actions)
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
        artwork_wrapper.hide()
        aw = QVBoxLayout(artwork_wrapper)
        aw.setContentsMargins(5, 5, 5, 8)
        aw.setSpacing(6)
        self._video_stack = QStackedWidget()
        self._video_stack.addWidget(self._files_artwork)
        self._video_stack.addWidget(self._video_widget)
        aw.addWidget(self._video_stack)
        aw.addWidget(self._player_bar_widget)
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
            "QTableWidget { border: none; }"
            "QTableWidget::item { padding: 2px 4px; }"
            "QTableWidget QLineEdit { background: palette(base); color: palette(text); }"
        )
        self._files_meta.viewport().setObjectName("filesMetaViewport")
        self._files_meta.viewport().setStyleSheet(
            "QWidget#filesMetaViewport { background: transparent; }"
        )
        self._edited = False
        mhdr = self._files_meta.horizontalHeader()
        mhdr.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        mhdr.setSectionResizeMode(1, QHeaderView.Stretch)
        self._files_meta.setItemDelegateForColumn(
            0, _MetaLabelDelegate(140, self._files_meta)
        )
        self._files_meta.setTextElideMode(Qt.ElideRight)

        detail_layout.addWidget(artwork_wrapper)

        # Splitter between meta table and lyrics
        self._meta_splitter = QSplitter(Qt.Vertical)
        self._meta_splitter.setChildrenCollapsible(False)
        # The handle itself provides the 12 px gap with the lyrics panel.
        self._meta_splitter.setHandleWidth(12)
        self._meta_splitter_handle_width = self._meta_splitter.handleWidth()
        self._meta_splitter_sizes = None
        self._meta_stack = QStackedWidget()
        self._files_empty_label = QLabel(t("files.no_selection"))
        self._files_empty_label.setAlignment(Qt.AlignCenter)
        self._meta_loading_label = QLabel(t("files.loading"))
        self._meta_loading_label.setAlignment(Qt.AlignCenter)
        self._meta_loading_label.setStyleSheet("QLabel { color: palette(dark); }")
        self._meta_stack.addWidget(self._files_empty_label)
        self._meta_stack.addWidget(self._meta_loading_label)
        self._meta_stack.addWidget(self._files_meta)

        meta_container = QWidget()
        meta_container_layout = QVBoxLayout(meta_container)
        meta_container_layout.setContentsMargins(0, 0, 5, 0)
        meta_container_layout.setSpacing(0)
        meta_container_layout.addWidget(self._meta_stack)
        self._meta_splitter.addWidget(meta_container)

        # Lyrics label + search button + edit
        lyrics_bottom = QWidget()
        lbl = QVBoxLayout(lyrics_bottom)
        lbl.setContentsMargins(5, 0, 5, 0)
        lbl.setSpacing(2)

        lyrics_header = QHBoxLayout()
        self._lyrics_search_btn = QPushButton(t("lyrics.search"))
        self._lyrics_search_btn.setCursor(Qt.PointingHandCursor)
        self._lyrics_search_btn.setIcon(themed_icon("mic-vocal"))
        self._lyrics_search_btn.setIconSize(QSize(16, 16))
        self._lyrics_search_btn.clicked.connect(self._on_search_lyrics)
        self._lyrics_search_btn.hide()
        lyrics_header.addWidget(self._lyrics_search_btn)
        lyrics_header.addStretch()
        lbl.addLayout(lyrics_header)

        self._lyrics_edit = _LyricsEdit()
        self._lyrics_edit.setAcceptRichText(False)
        self._lyrics_edit.setPlaceholderText(t("files.no_lyrics"))
        self._lyrics_edit.textChanged.connect(self._on_lyrics_changed)
        self._lyrics_edit.setStyleSheet("QTextEdit { border: none; }")
        self._lyrics_edit.viewport().setStyleSheet("background: transparent;")
        line_height = (
            self._lyrics_edit.fontMetrics().lineSpacing()
            + int(self._lyrics_edit.document().documentMargin() * 2) + 2
        )
        self._lyrics_edit.setMinimumHeight(line_height)
        self._lyrics_edit.hide()
        lbl.addWidget(self._lyrics_edit)
        self._lyrics_panel = lyrics_bottom
        self._meta_splitter.addWidget(lyrics_bottom)
        self._meta_splitter.setSizes([300, 80])
        # Start with no lyrics panel until a file is selected
        self._lyrics_panel.hide()
        self._meta_splitter.setHandleWidth(0)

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
        self._selected_filepaths_order = []
        self._file_watcher = QFileSystemWatcher(self)
        self._file_watcher.directoryChanged.connect(self._on_watcher_changed)
        self._file_watcher.fileChanged.connect(self._on_watcher_changed)
        self.path_entry.textChanged.connect(self._on_download_path_changed)
        self.path_entry.textChanged.connect(self._sync_files_path_entry)
        self._files_path_entry.textChanged.connect(self._sync_download_path_entry)
        self._update_files_group_title()
        self._show_empty_detail()

    def _sync_files_path_entry(self, text):
        """Keep the library folder selector in sync with the download tab."""
        if self._files_path_entry.text() != text:
            self._files_path_entry.setText(text)

    def _sync_download_path_entry(self, text):
        """Keep the download tab folder selector in sync with the library."""
        if self.path_entry.text() != text:
            self.path_entry.setText(text)

    def _restore_files_splitter_position(self):
        if getattr(self, '_files_splitter_restored', False):
            return
        self._files_splitter_restored = True
        state = getattr(self, '_files_splitter_state', None)
        if state is not None:
            state.restore()

    def _update_search_icons(self):
        """Update action button icons (search, refresh, normalize, delete) for the current theme."""
        for attr, base_name in (
            ('_identify_btn', 'search'),
            ('_lyrics_search_btn', 'mic-vocal'),
            ('_files_batch_btn', 'search'),
            ('_files_refresh_btn', 'refresh'),
            ('_files_normalize_btn', 'normalize'),
            ('_files_remove_empty_btn', 'delete'),
            ('_files_restructure_folder_btn', 'rename'),
            ('_number_tracks_btn', 'list-ordered'),
        ):
            btn = getattr(self, attr, None)
            if btn is not None:
                btn.setIcon(themed_icon(base_name))

    def _restore_column_widths(self):
        """Restore file table column widths from settings."""
        self._files_table.restore_column_widths()

    def _save_sort_column(self, logical_index, order):
        """Persist sort column and order to settings."""
        if (getattr(self, '_restoring_sort_column', False)
                or not self._files_table.columns_ready):
            return
        settings_manager.set_setting("files_table_sort", [logical_index, order.value])

    def _restore_sort_column(self):
        """Restore sort column and order from settings."""
        data = settings_manager.get_setting("files_table_sort")
        if not data or len(data) != 2:
            return
        col, order = data
        if 0 <= col < self._files_table.columnCount():
            self._restoring_sort_column = True
            self._files_table.horizontalHeader().setSortIndicator(col, Qt.SortOrder(order))
            self._restoring_sort_column = False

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
