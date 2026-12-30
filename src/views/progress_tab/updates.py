from io import BytesIO

from PySide6.QtWidgets import QLabel
from PySide6.QtGui import QImage, QPainter, QPalette, QPixmap
from PySide6.QtCore import QSize, Qt

from utils import load_thumbnail
from utils.image_utils import load_thumbnail_data
from utils.i18n_utils import t
from utils.theme_utils import themed_pixmap
from models import VideoInfo


class ProgressUpdatesMixin:
    """Mixin that updates progress information display."""

    def update_progress_info(self, video_info: VideoInfo, song_name: str, is_playlist: bool = False, playlist_title: str = ""):
        """Update progress display with video information."""
        if not hasattr(self, 'progress_frame') or self.progress_frame is None:
            return

        if is_playlist and hasattr(self, '_info_row_playlist') and self._info_row_playlist >= 0:
            self.info_table.item(self._info_row_playlist, 1).setText(playlist_title)
        self.info_table.item(self._info_row_title, 1).setText(video_info.title)
        self.info_table.item(self._info_row_author, 1).setText(video_info.uploader)
        self.info_table.item(self._info_row_duration, 1).setText(video_info.duration_formatted)

        # Update thumbnail: early Soulseek cover, yt-dlp thumbnail, or placeholder.
        if video_info.cover_data:
            thumbnail = load_thumbnail_data(video_info.cover_data, (100, 100), True)
            if thumbnail:
                self._apply_progress_thumbnail(thumbnail)
        elif video_info.thumbnail:
            thumbnail = load_thumbnail(
                video_info.thumbnail, (100, 100), video_info.is_music
            )
            if thumbnail:
                self._apply_progress_thumbnail(thumbnail)
        else:
            self._apply_placeholder_thumbnail()

    def _placeholder_icon_pixmap(self, target: int = 100) -> QPixmap:
        """Render the SVG placeholder without its transparent padding."""
        cached = getattr(self, "_placeholder_icon_cache", None)
        if cached is not None:
            return cached

        source = themed_pixmap("image-placeholder", 128, 128, role=QPalette.PlaceholderText)
        if source.isNull():
            return source
        image = source.toImage()
        left, top = image.width(), image.height()
        right = bottom = -1
        for y in range(image.height()):
            for x in range(image.width()):
                if image.pixelColor(x, y).alpha() > 0:
                    left = min(left, x)
                    right = max(right, x)
                    top = min(top, y)
                    bottom = max(bottom, y)
        if right < left or bottom < top:
            return source
        cropped = image.copy(left, top, right - left + 1, bottom - top + 1)
        cropped = cropped.scaled(
            target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        # QIcon may return a HiDPI pixmap (devicePixelRatio 2+).  Normalise it
        # so the icon is drawn at its real logical size inside the 100×100 tile.
        cropped.setDevicePixelRatio(1.0)
        result = QPixmap.fromImage(cropped)
        result.setDevicePixelRatio(1.0)
        self._placeholder_icon_cache = result
        return result

    def _apply_placeholder_thumbnail(self):
        """Show the image placeholder at the same size as a real cover."""
        if not hasattr(self, 'thumbnail_label') or self.thumbnail_label is None:
            return

        icon_pixmap = self._placeholder_icon_pixmap()
        if icon_pixmap.isNull():
            fallback = load_thumbnail("", (100, 100), True)
            if fallback:
                self._apply_progress_thumbnail(fallback)
            return

        size = 100
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        x = (size - icon_pixmap.width()) // 2
        y = (size - icon_pixmap.height()) // 2
        painter.drawPixmap(x, y, icon_pixmap)
        painter.end()
        self.thumbnail_label.setOriginalPixmap(pixmap)

    def _apply_progress_thumbnail(self, thumbnail):
        if not hasattr(self, 'thumbnail_label') or self.thumbnail_label is None:
            return
        buf = BytesIO()
        thumbnail.save(buf, format="PNG")
        buf.seek(0)
        qimg = QImage()
        qimg.loadFromData(buf.getvalue())
        pixmap = QPixmap.fromImage(qimg)
        self.thumbnail_label.setOriginalPixmap(pixmap)

    def update_progress_cover(self, cover_data: bytes):
        """Replace the progress thumbnail with a freshly found cover."""
        if not cover_data:
            return
        thumbnail = load_thumbnail_data(cover_data, (100, 100), True)
        if thumbnail:
            self._apply_progress_thumbnail(thumbnail)

    def update_video_progress(self, percentage: float, status: str = ""):
        """Update video download progress."""
        if not hasattr(self, 'video_progress') or self.video_progress is None:
            return
        if status == "processing":
            self.video_progress.setRange(0, 0)  # indeterminate animation
            self.video_progress.setFormat(t("progress.processing"))
        else:
            if self.video_progress.maximum() == 0:
                self.video_progress.setRange(0, 1000)
            self.video_progress.setValue(int(percentage * 10))
            self.video_progress.setFormat(f"{percentage:.1f}%")

    def update_total_progress(self, percentage: float, current: int = 0, total: int = 0):
        """Update total progress for playlists."""
        if not hasattr(self, 'total_progress') or self.total_progress is None:
            return
        self.total_progress.setValue(int(percentage * 10))
        if percentage >= 100:
            self.total_progress.setFormat(t("progress.done"))
        elif total > 0:
            self.total_progress.setFormat(t("progress.element_of", current=current, total=total))
        else:
            self.total_progress.setFormat(f"{percentage:.1f}%")
