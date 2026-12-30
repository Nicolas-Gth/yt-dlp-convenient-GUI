from PySide6.QtWidgets import (
    QLabel, QWidget, QPushButton, QSizePolicy,
)
from PySide6.QtGui import (
    QPixmap, QPainter, QPainterPath, QColor, QResizeEvent, QPalette,
)
from PySide6.QtCore import (
    Qt, QSize, Signal, QRect, QRectF, QVariantAnimation, QEasingCurve,
)

from views.common.pixmap_utils import round_pixmap
from utils.i18n_utils import t
from utils.settings_utils import settings_manager
from utils.theme_utils import themed_icon, themed_pixmap, current_theme_name

_PLACEHOLDER = object()


class _ArtworkLabel(QLabel):
    """QLabel that scales its pixmap to fit the label width."""

    _placeholder_cache = {}

    def __init__(self):
        super().__init__()
        self._pix = None
        self._is_placeholder = False
        self._pile = None
        self._pile_anim = None
        self._pile_anim_value = 1.0
        self._pending_single_pix = None
        self._anim_start_covers = None
        self._anim_start_keys = None
        self._pile_keys = None
        self._cover_cache = {}
        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

    @classmethod
    def _get_placeholder(cls, size=None) -> QPixmap:
        if size is None:
            size = 256
        size = max(8, int(size))
        pix = cls._placeholder_cache.get(size)
        if pix is None:
            bg_color = {
                "dark": QColor("#525252"),
                "paper": QColor("#f1e7d0"),
            }.get(current_theme_name(), QColor("#f9f9f9"))
            canvas = QPixmap(size, size)
            canvas.fill(Qt.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.Antialiasing, True)
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, size, size), 4, 4)
            painter.fillPath(path, bg_color)
            icon = themed_pixmap(
                "image-placeholder", size, size,
                role=QPalette.PlaceholderText,
            )
            painter.drawPixmap(0, 0, icon)
            painter.end()
            pix = canvas
            if len(cls._placeholder_cache) >= 32:
                cls._placeholder_cache.clear()
            cls._placeholder_cache[size] = pix
        return pix

    def _get_rounded_cover(self, pix, size):
        """Return a cached rounded copy of *pix* fitting *size* while keeping its aspect ratio."""
        size = max(8, int(size))
        if pix is _PLACEHOLDER:
            return self._get_placeholder(size)
        key = (pix.cacheKey(), size)
        cached = self._cover_cache.get(key)
        if cached is not None:
            return cached
        scaled = pix.scaled(
            size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        rounded = round_pixmap(scaled, radius=4)
        if len(self._cover_cache) > 96:
            self._cover_cache.clear()
        self._cover_cache[key] = rounded
        return rounded

    def _stop_pile_animation(self):
        if self._pile_anim is not None:
            self._pile_anim.stop()
            self._pile_anim.deleteLater()
            self._pile_anim = None
        self._pending_single_pix = None
        self._anim_start_covers = None
        self._anim_start_keys = None
        self._pile_keys = None
        self._pile_anim_value = 1.0

    def _on_pile_anim_value(self, value):
        self._pile_anim_value = float(value)
        self._apply()

    def _on_pile_anim_finished(self):
        self._pile_anim = None
        self._anim_start_covers = None
        self._anim_start_keys = None
        if self._pending_single_pix is not None:
            self._pile = None
            self._pile_keys = None
            self._pix = self._pending_single_pix
            self._is_placeholder = False
            self._pending_single_pix = None
        self._pile_anim_value = 1.0
        self._apply()

    @staticmethod
    def _animations_enabled():
        return not settings_manager.get_setting("disable_animations", False)

    def setArtwork(self, pix):
        if pix is _PLACEHOLDER:
            pix = None
        target = pix if pix is not None and not pix.isNull() else None
        # From a stack back to a single cover: reverse the shrink animation.
        if self._pile and len(self._pile) > 1 and target is not None:
            if not self._animations_enabled():
                self._stop_pile_animation()
                self._cover_cache.clear()
                self._pile = None
                self._pix = target
                self._is_placeholder = False
                self._apply()
                return
            if self._pile_anim is not None and self._pending_single_pix is not None:
                self._pending_single_pix = target
                return
            if self._anim_start_covers is not None and self._pile_anim is not None:
                # A pile-to-pile animation is running: start cleanly from
                # the current pile end state.
                self._pile_anim.stop()
                self._pile_anim.deleteLater()
                self._pile_anim = None
                self._pile_anim_value = 1.0
                self._anim_start_covers = None
            current = self._pile_anim_value
            if self._pile_anim is not None:
                self._pile_anim.stop()
                self._pile_anim.deleteLater()
                self._pile_anim = None
            if current <= 0.01:
                self._stop_pile_animation()
                self._pile = None
                self._pix = target
                self._is_placeholder = False
                self._apply()
                return
            self._pending_single_pix = target
            anim = QVariantAnimation(self)
            anim.setStartValue(float(current))
            anim.setEndValue(0.0)
            anim.setDuration(max(60, int(180 * current)))
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.valueChanged.connect(self._on_pile_anim_value)
            anim.finished.connect(self._on_pile_anim_finished)
            self._pile_anim = anim
            anim.start()
            return
        self._stop_pile_animation()
        self._cover_cache.clear()
        self._pile = None
        if target is not None:
            self._pix = target
            self._is_placeholder = False
        else:
            self._pix = self._get_placeholder()
            self._is_placeholder = True
        self._apply()

    def setArtworkPile(self, pixmaps, keys=None):
        """Show up to 10 covers as a visual stack.

        *keys* optionally identifies each cover (e.g. its file path) so
        covers can be matched when the selection changes.
        """
        pairs = []
        for i, p in enumerate(pixmaps or []):
            if p is _PLACEHOLDER or (p is not None and not p.isNull()):
                key = keys[i] if keys is not None and i < len(keys) else None
                pairs.append((p, key))
            if len(pairs) >= 10:
                break
        covers = [p for p, _key in pairs]
        cover_keys = [k for _p, k in pairs]
        if not covers:
            self.setArtwork(None)
            return
        if len(covers) == 1:
            self.setArtwork(covers[0])
            return
        prev_pile = self._pile if self._pile and len(self._pile) > 1 else None
        prev_keys = list(self._pile_keys) if self._pile_keys is not None else None
        was_single = (
            self._pile is None
            and self._pending_single_pix is None
            and self._pix is not None
            and not self._is_placeholder
        )
        self._stop_pile_animation()
        self._cover_cache.clear()
        self._pile = covers
        self._pile_keys = cover_keys
        self._pix = None
        self._is_placeholder = False
        pile_changed = prev_pile is not None and (
            prev_keys != cover_keys
            if prev_keys is not None and any(k is not None for k in cover_keys)
            else len(prev_pile) != len(covers)
        )
        if pile_changed:
            self._anim_start_covers = list(prev_pile)
            self._anim_start_keys = prev_keys
        if (was_single or pile_changed) and self._animations_enabled():
            anim = QVariantAnimation(self)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.setDuration(180)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.valueChanged.connect(self._on_pile_anim_value)
            anim.finished.connect(self._on_pile_anim_finished)
            self._pile_anim = anim
            self._pile_anim_value = 0.0
            anim.start()
        elif was_single or pile_changed:
            self._anim_start_covers = None
            self._anim_start_keys = None
        self._apply()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        self._apply()

    @staticmethod
    def _pile_layout(side, count):
        """Return (size, pos, darkening) for each cover, front to back."""
        if count <= 0:
            return []
        if count == 1:
            return [(max(8, side), 0.0, 0)]
        # Each cover behind the front one is slightly smaller, and the
        # spacing between covers is proportional to their scale, so each
        # successive gap gets a bit smaller too.
        gap_ratio = 0.07
        depth_scale = 0.95
        scale_sum = (1 - depth_scale ** (count - 1)) / (1 - depth_scale)
        card = max(8, int(round(side / (1 + gap_ratio * scale_sum))))
        sizes = [max(8, int(round(card * (depth_scale ** i)))) for i in range(count)]
        raw_gaps = [gap_ratio * sizes[i] for i in range(count - 1)]
        total_gap = sum(raw_gaps)
        target_front = max(0, side - sizes[0])
        gap_scale = target_front / total_gap if total_gap > 0 else 0
        positions = [0.0] * count
        acc = 0.0
        for i in range(count - 2, -1, -1):
            acc += raw_gaps[i] * gap_scale
            positions[i] = acc
        return [
            (sizes[i], positions[i], 0 if i == 0 else min(90, 22 * i))
            for i in range(count)
        ]

    def _apply(self):
        if self._pile:
            if self.width() <= 4 or self.height() <= 4:
                self.clear()
                return
            side = max(8, min(self.width(), self.height()))
            canvas = QPixmap(side, side)
            canvas.fill(Qt.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            count = len(self._pile)
            layout = self._pile_layout(side, count)
            progress = max(0.0, min(1.0, self._pile_anim_value))

            behind_path = QPainterPath()

            def _draw_cover(pix, target_size, draw_size, pos, alpha, vertical_align=1.0):
                nonlocal behind_path
                rounded = self._get_rounded_cover(pix, target_size)
                draw_size = max(8, int(draw_size))
                slot = draw_size
                src_w, src_h = rounded.width(), rounded.height()
                scale = slot / max(src_w, src_h, 1)
                draw_w = max(1, int(round(src_w * scale)))
                draw_h = max(1, int(round(src_h * scale)))
                draw_x = pos + (slot - draw_w) // 2
                draw_y = pos + int(round((slot - draw_h) * vertical_align))
                radius = max(1.0, 4.0 * scale)
                rect = QRectF(draw_x, draw_y, draw_w, draw_h)

                # Cast a soft drop shadow from this cover onto the covers
                # already drawn behind it.
                if not behind_path.isEmpty():
                    spread = max(2.0, slot * 0.022)
                    painter.save()
                    painter.setClipPath(behind_path)
                    for factor, shadow_alpha in ((1.0, 18), (0.55, 22), (0.25, 28)):
                        pad = spread * factor
                        shadow = QPainterPath()
                        shadow.addRoundedRect(
                            rect.adjusted(-pad, -pad, pad, pad),
                            radius + pad, radius + pad,
                        )
                        painter.fillPath(shadow, QColor(0, 0, 0, shadow_alpha))
                    painter.restore()

                needs_scale = (draw_w != src_w or draw_h != src_h)
                if alpha or needs_scale:
                    painter.save()
                    if alpha:
                        clip = QPainterPath()
                        clip.addRoundedRect(rect, radius, radius)
                        painter.setClipPath(clip)
                    if needs_scale:
                        painter.drawPixmap(
                            QRect(draw_x, draw_y, draw_w, draw_h),
                            rounded, rounded.rect(),
                        )
                    else:
                        painter.drawPixmap(draw_x, draw_y, rounded)
                    if alpha:
                        painter.fillRect(
                            QRect(draw_x, draw_y, draw_w, draw_h),
                            QColor(0, 0, 0, alpha),
                        )
                    painter.restore()
                else:
                    painter.drawPixmap(draw_x, draw_y, rounded)

                cover_path = QPainterPath()
                cover_path.addRoundedRect(rect, radius, radius)
                behind_path = cover_path

            if self._anim_start_covers is not None:
                start_covers = self._anim_start_covers
                old_count = len(start_covers)
                start_layout = self._pile_layout(side, old_count)
                old_keys = self._anim_start_keys or []
                new_keys = self._pile_keys or []
                key_map = {}
                for old_i in range(min(old_count, len(old_keys))):
                    if old_keys[old_i] is not None:
                        key_map[old_keys[old_i]] = old_i
                matched_old = set()
                target_starts = []
                for i in range(count):
                    t_size, t_pos, t_alpha = layout[i]
                    new_key = new_keys[i] if i < len(new_keys) else None
                    old_i = key_map.get(new_key) if new_key is not None else None
                    if old_i is None and new_key is None and i < old_count:
                        old_i = i
                    if old_i is not None:
                        matched_old.add(old_i)
                        s_size, s_pos, s_alpha = start_layout[old_i]
                    elif old_count > 0:
                        src_i = min(i, old_count - 1)
                        s_size, s_pos, _ = start_layout[src_i]
                        s_alpha = t_alpha
                    else:
                        s_size, s_pos, s_alpha = side, 0.0, t_alpha
                    target_starts.append((s_size, s_pos, s_alpha))
                removed = {i for i in range(old_count) if i not in matched_old}
                max_depth = max(count, old_count)
                for depth in range(max_depth - 1, -1, -1):
                    if depth in removed and progress < 0.999:
                        s_size, s_pos, s_alpha = start_layout[depth]
                        painter.setOpacity(1.0 - progress)
                        _draw_cover(
                            start_covers[depth], s_size, max(8, int(round(s_size))),
                            int(round(s_pos)), s_alpha,
                        )
                        painter.setOpacity(1.0)
                    if depth < count:
                        t_size, t_pos, t_alpha = layout[depth]
                        s_size, s_pos, s_alpha = target_starts[depth]
                        size_i = max(8, int(round(s_size + (t_size - s_size) * progress)))
                        pos = int(round(s_pos + (t_pos - s_pos) * progress))
                        alpha = int(round(s_alpha + (t_alpha - s_alpha) * progress))
                        _draw_cover(self._pile[depth], t_size, size_i, pos, alpha)
                painter.end()
                self.setPixmap(canvas)
                return

            # Single <-> pile transition: every cover moves between a
            # full-size overlap and its final shrunk position in the stack.
            align = 0.5 + 0.5 * progress
            for i in range(count - 1, -1, -1):
                f_size, f_pos, f_alpha = layout[i]
                pos = int(round(f_pos * progress))
                size_i = max(8, int(round(side + (f_size - side) * progress)))
                _draw_cover(self._pile[i], f_size, size_i, pos, f_alpha, align)
            painter.end()
            self.setPixmap(canvas)
            return
        if self._pix and not self._pix.isNull() and self.width() > 4 and self.height() > 4:
            side = max(8, min(self.width(), self.height()))
            if self._is_placeholder:
                self.setPixmap(self._get_placeholder(side))
            else:
                scaled = self._pix.scaled(
                    side, side, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                scaled = round_pixmap(scaled, radius=4)
                self.setPixmap(scaled)
        else:
            self.clear()

    def minimumSizeHint(self):
        return QSize(20, 20)

    def sizeHint(self):
        w = max(self.width(), 20)
        if self._pile or (self._pix and not self._pix.isNull()):
            return QSize(w, w)
        return QSize(20, 20)


class _ArtworkEditable(_ArtworkLabel):
    """QLabel that shows artwork with an edit button on hover."""

    edit_requested = Signal()

    def __init__(self):
        super().__init__()
        self._btn = QPushButton(" " + t("artwork.edit"))
        self._btn.setCursor(Qt.PointingHandCursor)
        self._btn.setIcon(themed_icon("image-plus", color="#ffffff"))
        self._btn.setIconSize(QSize(16, 16))
        self._btn.setStyleSheet(
            "QPushButton {"
            "  background-color: rgba(0,0,0,0.6);"
            "  color: white;"
            "  border: none;"
            "  border-radius: 4px;"
            "  padding: 3px 8px;"
            "}"
            "QPushButton:hover { background-color: rgba(0,0,0,0.8); }"
        )
        self._btn.hide()
        self._btn.clicked.connect(self.edit_requested.emit)
        self._btn.setParent(self)
        self._btn.adjustSize()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._btn.move(self.width() - self._btn.width() - 6, 6)

    def enterEvent(self, event):
        super().enterEvent(event)
        self._btn.show()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._btn.hide()

    def retranslate(self):
        self._btn.setText(" " + t("artwork.edit"))
        self._btn.adjustSize()
        self._btn.move(self.width() - self._btn.width() - 6, 6)


class _ArtworkWrapper(QWidget):
    """Wrapper that caps its height based on content type."""

    def __init__(self):
        super().__init__()
        self._is_video = False

    def set_video_mode(self, is_video: bool):
        self._is_video = is_video

    def resizeEvent(self, event):
        super().resizeEvent(event)
        p = self.parentWidget()
        if p:
            ratio = 0.7 if self._is_video else 0.5
            self.setMaximumHeight(max(int(p.height() * ratio), 80))
