import os

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QScrollArea,
    QWidget, QComboBox, QLineEdit, QStackedWidget, QMessageBox, QApplication,
)
from PySide6.QtCore import Qt, QThread, Signal

from utils.i18n_utils import t
from views.common.pixmap_utils import qpixmap_from_data

from .layouts import _FlowLayout
from .metadata import _load_audio, _is_vorbis_comments


class FilesCoverSelectorMixin:
    """Mixin that provides the online cover art search dialog."""

    def _show_cover_selector(self, filepath: str, filepaths=None):
        """Show a dialog with cover art candidates. Dialog appears immediately with a spinner."""
        from utils.metadata_enricher_utils import search_cover_art_itunes, search_cover_art_musicbrainz, _request
        from PySide6.QtWidgets import QApplication, QComboBox

        class SearchWorker(QThread):
            results_ready = Signal(list, int, bool)  # (new_results, limit_used, has_more)
            error = Signal()

            def __init__(self, api_name, query, artist, album, title, limit, seen):
                super().__init__()
                self.api_name = api_name
                self.query = query
                self.artist = artist
                self.album = album
                self.title = title
                self.limit = limit
                self.seen = seen

            def run(self):
                try:
                    if self.api_name == "MusicBrainz":
                        raw = search_cover_art_musicbrainz(
                            self.query, artist=self.artist, album=self.album,
                            title=self.title, limit=self.limit
                        )
                    else:
                        raw = search_cover_art_itunes(
                            self.query, artist=self.artist, album=self.album,
                            title=self.title, limit=self.limit
                        )
                except Exception:
                    raw = []
                if self.isInterruptionRequested():
                    return
                new_items = []
                for item in raw:
                    url = item.get("artwork_url", "")
                    if url and url not in self.seen:
                        self.seen.add(url)
                        new_items.append(item)
                # If API returned fewer results than requested, there are no more pages
                has_more = len(raw) >= self.limit
                self.results_ready.emit(new_items, self.limit, has_more)

        dlg = QDialog(self)
        dlg.setWindowTitle(t("artwork.select_title"))
        dlg.setMinimumWidth(500)
        dlg.setMinimumHeight(400)
        dlg.resize(750, 550)
        layout = QVBoxLayout(dlg)
        layout.setSpacing(8)

        # API selector + Artist + Type + Term + Search button
        search_row = QHBoxLayout()
        api_combo = QComboBox()
        api_combo.addItem("iTunes")
        api_combo.addItem("MusicBrainz")
        api_combo.setCursor(Qt.PointingHandCursor)
        search_row.addWidget(api_combo)

        artist_edit = QLineEdit()
        artist_edit.setPlaceholderText(t("files.artist"))
        artist_edit.setClearButtonEnabled(True)
        search_row.addWidget(artist_edit, 1)

        type_combo = QComboBox()
        type_combo.addItem(t("tag.album"))
        type_combo.addItem(t("files.title"))
        type_combo.setCursor(Qt.PointingHandCursor)
        search_row.addWidget(type_combo)

        search_term_edit = QLineEdit()
        search_term_edit.setPlaceholderText(t("tag.album"))
        search_term_edit.setClearButtonEnabled(True)
        search_row.addWidget(search_term_edit, 1)

        search_btn = QPushButton(t("artwork.search_btn"))
        search_btn.setCursor(Qt.PointingHandCursor)
        search_btn.setDefault(True)
        search_row.addWidget(search_btn)
        layout.addLayout(search_row)

        # Spinner (centered in its own page)
        spinner_lbl = QLabel(t("artwork.loading"))
        spinner_lbl.setAlignment(Qt.AlignCenter)
        spinner_lbl.setStyleSheet("QLabel { font-size: 14px; color: palette(text); padding: 40px; }")
        spinner_container = QWidget()
        spinner_layout = QVBoxLayout(spinner_container)
        spinner_layout.addStretch()
        spinner_layout.addWidget(spinner_lbl, alignment=Qt.AlignCenter)
        spinner_layout.addStretch()

        # Results scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        container = QWidget()
        flow_container = QWidget()
        flow = _FlowLayout(flow_container, spacing=16)
        flow.setContentsMargins(8, 8, 8, 8)

        selected_url = [None]
        selected_card_border = [None]
        no_results_lbl = QLabel(t("artwork.no_results"))
        no_results_lbl.setAlignment(Qt.AlignCenter)
        no_results_lbl.hide()

        all_results = []
        seen_urls = set()
        current_limit = [10]
        current_query = [""]
        current_artist = [""]
        current_album = [""]
        current_title = [""]
        current_search_type = [0]  # 0 = album, 1 = title
        current_worker = [None]

        def _on_pick(url: str, card: QWidget):
            selected_url[0] = url
            apply_btn.setEnabled(True)
            if selected_card_border[0] is not None:
                prev = selected_card_border[0]
                prev.setStyleSheet(f"#{prev.objectName()}:hover {{ background-color: palette(midlight); border-radius: 4px; }}")
            card.setStyleSheet(
                f"#{card.objectName()} {{ border: 2px solid palette(highlight); border-radius: 4px; }}"
                f" #{card.objectName()}:hover {{ background-color: palette(midlight); border-radius: 4px; }}"
            )
            selected_card_border[0] = card

        def _clear_flow():
            while flow.count():
                item = flow.takeAt(0)
                w = item.widget()
                if w:
                    w.deleteLater()
            selected_card_border[0] = None

        def _build_cards():
            _clear_flow()
            no_results_lbl.setVisible(not all_results)
            for i, item in enumerate(all_results):
                card = QWidget()
                card.setObjectName(f"cover_card_{i}")
                card.setCursor(Qt.PointingHandCursor)
                card.setFixedSize(170, 240)
                card.setStyleSheet(f"#{card.objectName()}:hover {{ background-color: palette(midlight); border-radius: 4px; }}")
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(6, 6, 6, 6)
                card_layout.setSpacing(6)

                thumb_lbl = QLabel()
                thumb_lbl.setAlignment(Qt.AlignCenter)
                thumb_lbl.setFixedSize(150, 150)
                thumb_lbl.setStyleSheet("QLabel { background: transparent; }")
                data = item.get("artwork_data")
                if data:
                    pix = qpixmap_from_data(data)
                    if not pix.isNull():
                        thumb_lbl.setPixmap(pix.scaled(150, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                card_layout.addWidget(thumb_lbl, alignment=Qt.AlignCenter)

                album_lbl = QLabel(item.get("album", "") or item.get("track", ""))
                album_lbl.setWordWrap(True)
                album_lbl.setAlignment(Qt.AlignCenter)
                album_lbl.setFixedSize(150, 40)
                card_layout.addWidget(album_lbl)

                artist_lbl = QLabel(item.get("artist", ""))
                artist_lbl.setWordWrap(True)
                artist_lbl.setAlignment(Qt.AlignCenter)
                artist_lbl.setFixedSize(150, 22)
                card_layout.addWidget(artist_lbl)

                url = item.get("artwork_url", "")
                card.mousePressEvent = lambda _e, u=url, c=card: _on_pick(u, c)
                thumb_lbl.mousePressEvent = lambda _e, u=url, c=card: _on_pick(u, c)
                album_lbl.mousePressEvent = lambda _e, u=url, c=card: _on_pick(u, c)
                artist_lbl.mousePressEvent = lambda _e, u=url, c=card: _on_pick(u, c)

                flow.addWidget(card)

        def _set_loading(loading: bool):
            stack.setCurrentIndex(0 if loading else 1)
            search_btn.setEnabled(not loading)
            artist_edit.setEnabled(not loading)
            type_combo.setEnabled(not loading)
            search_term_edit.setEnabled(not loading)
            load_more_btn.setEnabled(not loading)
            api_combo.setEnabled(not loading)

        def _start_worker(query: str, artist: str, album: str, title: str, limit: int):
            old = current_worker[0]
            if old is not None:
                try:
                    old.results_ready.disconnect()
                except Exception:
                    pass
                try:
                    old.error.disconnect()
                except Exception:
                    pass
                try:
                    old.finished.disconnect()
                except Exception:
                    pass
                old.requestInterruption()
                old.wait(2000)
            api_name = api_combo.currentText()
            worker = SearchWorker(api_name, query, artist, album, title, limit, seen_urls)
            current_worker[0] = worker

            def _on_results(new_items, limit_used, has_more):
                if current_worker[0] != worker:
                    return
                current_worker[0] = None
                _set_loading(False)
                all_results.extend(new_items)
                _build_cards()
                load_more_btn.setVisible(has_more and limit_used < 50)

            worker.results_ready.connect(_on_results)
            worker.error.connect(lambda: (_set_loading(False), load_more_btn.setVisible(False)))
            worker.finished.connect(worker.deleteLater)
            _set_loading(True)
            worker.start()

        def _do_search():
            artist = artist_edit.text().strip()
            term = search_term_edit.text().strip()
            if not artist and not term:
                return
            current_query[0] = ""
            current_artist[0] = artist
            current_search_type[0] = type_combo.currentIndex()
            is_title = type_combo.currentIndex() == 1
            current_album[0] = "" if is_title else term
            current_title[0] = term if is_title else ""
            current_limit[0] = 10
            all_results.clear()
            seen_urls.clear()
            selected_url[0] = None
            apply_btn.setEnabled(False)
            load_more_btn.setVisible(False)
            _start_worker("", artist, current_album[0], current_title[0], 10)

        def _on_load_more():
            current_limit[0] += 10
            load_more_btn.setVisible(False)
            _start_worker(
                "", current_artist[0], current_album[0],
                current_title[0], current_limit[0]
            )

        vbox = QVBoxLayout(container)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)
        vbox.addWidget(flow_container)
        vbox.addWidget(no_results_lbl, alignment=Qt.AlignCenter)

        load_more_widget = QWidget()
        load_more_layout = QHBoxLayout(load_more_widget)
        load_more_layout.setContentsMargins(0, 8, 0, 8)
        load_more_layout.addStretch()
        load_more_btn = QPushButton(t("artwork.load_more"))
        load_more_btn.setCursor(Qt.PointingHandCursor)
        load_more_btn.clicked.connect(_on_load_more)
        load_more_layout.addWidget(load_more_btn)
        load_more_layout.addStretch()
        vbox.addWidget(load_more_widget)
        vbox.addStretch()

        scroll.setWidget(container)

        stack = QStackedWidget()
        stack.addWidget(spinner_container)
        stack.addWidget(scroll)
        layout.addWidget(stack, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton(t("button.cancel"))
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.clicked.connect(dlg.reject)
        btn_row.addWidget(cancel_btn)

        apply_btn = QPushButton(t("artwork.apply"))
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.setEnabled(False)
        apply_btn.clicked.connect(dlg.accept)
        btn_row.addWidget(apply_btn)
        layout.addLayout(btn_row)

        def _on_type_changed(index):
            search_term_edit.setPlaceholderText(t("files.title") if index == 1 else t("tag.album"))

        type_combo.currentIndexChanged.connect(_on_type_changed)

        search_btn.clicked.connect(_do_search)
        artist_edit.returnPressed.connect(_do_search)
        search_term_edit.returnPressed.connect(_do_search)

        # Prevent Enter/Return from closing the dialog
        original_key_press = dlg.keyPressEvent
        def _dlg_key_press(event):
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                focused = dlg.focusWidget()
                if focused in (artist_edit, search_term_edit):
                    _do_search()
                    return
                event.ignore()
                return
            original_key_press(event)
        dlg.keyPressEvent = _dlg_key_press

        def _cleanup():
            old = current_worker[0]
            if old is not None:
                try:
                    old.results_ready.disconnect()
                except Exception:
                    pass
                try:
                    old.error.disconnect()
                except Exception:
                    pass
                try:
                    old.finished.disconnect()
                except Exception:
                    pass
                old.requestInterruption()
                old.wait(5000)
        dlg.finished.connect(_cleanup)

        # ── Show dialog immediately, then load data ──
        dlg.show()
        dlg.raise_()
        QApplication.processEvents()

        # Read file metadata (fast, local)
        audio = _load_audio(filepath)
        artist, title, album = "", "", ""
        if audio is not None and audio.tags is not None:
            from mutagen.mp4 import MP4
            try:
                if _is_vorbis_comments(audio):
                    artist = "; ".join(audio.tags.get('artist', []) or []).strip()
                    title = "; ".join(audio.tags.get('title', []) or []).strip()
                    album = "; ".join(audio.tags.get('album', []) or []).strip()
                elif isinstance(audio, MP4):
                    artist = (audio.tags.get('\xa9ART', [None])[0] or "").strip()
                    title = (audio.tags.get('\xa9nam', [None])[0] or "").strip()
                    album = (audio.tags.get('\xa9alb', [None])[0] or "").strip()
                else:  # MP3
                    artist = "; ".join(audio.tags.get('TPE1') or []).strip()
                    title = "; ".join(audio.tags.get('TIT2') or []).strip()
                    album = "; ".join(audio.tags.get('TALB') or []).strip()
            except Exception:
                pass

        # Fallback to filename if no tags
        filename = os.path.splitext(os.path.basename(filepath))[0]
        clean_album = album if album and album.lower() not in ("unknown album", "") else ""
        artist_edit.setText(artist)

        if clean_album:
            type_combo.setCurrentIndex(0)
            search_term_edit.setText(clean_album)
            search_term_edit.setPlaceholderText(t("tag.album"))
            current_album[0] = clean_album
            current_title[0] = ""
        elif title:
            type_combo.setCurrentIndex(1)
            search_term_edit.setText(title)
            search_term_edit.setPlaceholderText(t("files.title"))
            current_album[0] = ""
            current_title[0] = title
        else:
            # No tags: use filename as title search term
            type_combo.setCurrentIndex(1)
            search_term_edit.setText(filename)
            search_term_edit.setPlaceholderText(t("files.title"))
            current_album[0] = ""
            current_title[0] = filename

        current_query[0] = ""
        current_artist[0] = artist
        current_search_type[0] = type_combo.currentIndex()
        current_limit[0] = 10
        _start_worker("", artist, current_album[0], current_title[0], 10)

        if dlg.exec() != QDialog.Accepted or not selected_url[0]:
            return
        targets = list(filepaths) if filepaths else [filepath]
        if not self._confirm_apply_artwork_to_selection(targets):
            return

        cover_data = _request(selected_url[0], timeout=15)
        if cover_data and len(cover_data) > 1000:
            mime = "image/png" if cover_data[:4] == b'\x89PNG' else "image/jpeg"
            self._apply_artwork_to_targets(cover_data, mime, targets, filepath)
        else:
            QMessageBox.warning(self, t("artwork.error_title"), t("artwork.error_msg"))
