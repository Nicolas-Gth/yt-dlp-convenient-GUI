"""Persistence helper for two-pane QSplitter positions."""
from __future__ import annotations

from PySide6.QtCore import QTimer

from utils.settings_utils import settings_manager


class PersistedSplitter:
    """Save and restore the sizes of a two-widget splitter."""

    def __init__(self, splitter, settings_key: str, owner=None, debounce_ms: int = 200):
        self.splitter = splitter
        self.settings_key = settings_key
        self._debounce_ms = debounce_ms
        self._restoring = False
        self._timer = QTimer(owner)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.save)
        self.splitter.splitterMoved.connect(self._on_moved)

    def _on_moved(self, *_args):
        if not self._restoring:
            self._timer.start(self._debounce_ms)

    def saved_sizes(self):
        saved = settings_manager.get_setting(self.settings_key)
        if not isinstance(saved, (list, tuple)) or len(saved) != 2:
            return None
        try:
            first, second = int(saved[0]), int(saved[1])
        except (TypeError, ValueError):
            return None
        if first <= 0 or second <= 0:
            return None
        return [first, second]

    def set_sizes(self, sizes) -> None:
        self._restoring = True
        try:
            self.splitter.setSizes([int(size) for size in sizes])
        finally:
            self._restoring = False

    def restore(self) -> bool:
        sizes = self.saved_sizes()
        if not sizes:
            return False
        self.set_sizes(sizes)
        return True

    def save(self) -> None:
        sizes = self.splitter.sizes()
        if len(sizes) == 2 and sizes[0] > 0 and sizes[1] > 0:
            settings_manager.set_setting(
                self.settings_key, [int(sizes[0]), int(sizes[1])]
            )

    def flush(self) -> None:
        if self._timer.isActive():
            self._timer.stop()
            self.save()
