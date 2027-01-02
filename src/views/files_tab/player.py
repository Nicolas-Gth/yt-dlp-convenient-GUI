from PySide6.QtCore import Qt, QUrl, QSize
from PySide6.QtMultimedia import QMediaPlayer

from utils.i18n_utils import t
from utils.theme_utils import themed_icon


class FilesPlayerMixin:
    """Mixin that provides the audio player for the files tab."""

    def _on_play_clicked(self):
        if not self._current_detail_filepath:
            return
        state = self._media_player.playbackState()
        if state == QMediaPlayer.PlayingState:
            self._media_player.pause()
        elif state == QMediaPlayer.PausedState:
            self._media_player.play()
        else:
            current_url = QUrl.fromLocalFile(self._current_detail_filepath)
            if self._media_player.source() != current_url:
                self._media_player.setSource(current_url)
            self._media_player.play()

    def _update_play_icon(self, is_playing: bool):
        """Update play/pause icon based on current state and theme."""
        self._play_btn.setIcon(themed_icon("pause" if is_playing else "play"))
        self._play_btn.setIconSize(QSize(16, 16))

    def _on_playback_state_changed(self, state):
        self._update_play_icon(is_playing=(state == QMediaPlayer.PlayingState))
        if state == QMediaPlayer.PlayingState and getattr(self, '_current_is_video', False):
            self._artwork_wrapper.set_video_mode(True)
            self._video_stack.setCurrentWidget(self._video_widget)
        elif state == QMediaPlayer.StoppedState:
            self._artwork_wrapper.set_video_mode(False)
            self._video_stack.setCurrentWidget(self._files_artwork)

    def _on_position_changed(self, pos_ms):
        if not self._seeking:
            self._seek_slider.setValue(pos_ms)
        pos = pos_ms // 1000
        self._elapsed_label.setText(f"{pos//60}:{pos%60:02d}")

    def _on_duration_changed(self, dur_ms):
        self._seek_slider.setRange(0, dur_ms)
        self._seek_slider.setEnabled(dur_ms > 0)
        dur = dur_ms // 1000
        self._total_label.setText(f"{dur//60}:{dur%60:02d}")

    def _on_slider_pressed(self):
        self._seeking = True

    def _on_slider_released(self):
        self._seeking = False
        self._media_player.setPosition(self._seek_slider.value())

    def _on_volume_changed(self, value: int):
        if value > 0:
            self._volume_before_mute = value
        self._audio_output.setVolume(value / 100.0)
        self._update_volume_icon()

    def _on_volume_button_clicked(self, checked: bool = False):
        value = self._volume_slider.value()
        if value > 0:
            self._volume_before_mute = value
            self._volume_slider.setValue(0)
        else:
            self._volume_slider.setValue(self._volume_before_mute or 100)

    def _update_volume_icon(self):
        if not hasattr(self, '_volume_btn') or self._volume_btn is None:
            return
        value = self._volume_slider.value()
        if value == 0:
            icon_name = "volume-x"
        elif value <= 33:
            icon_name = "volume"
        elif value <= 66:
            icon_name = "volume-1"
        else:
            icon_name = "volume-2"
        self._volume_btn.setIcon(themed_icon(icon_name))
        self._volume_btn.setIconSize(QSize(16, 16))
