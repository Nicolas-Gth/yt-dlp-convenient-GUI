"""Crash and runtime logging for Libretto.

Installs early in the process (before Qt is imported) so that:
- Python errors and unhandled exceptions are written to a persistent file;
- stdout/stderr (including existing ``print`` calls) are captured with
  timestamps;
- ``faulthandler`` writes a Python traceback of every thread on a fatal
  signal (SIGSEGV, SIGABRT, ...);
- Qt warnings/critical messages are captured through a Qt message handler.
"""
from __future__ import annotations

import faulthandler
import os
import platform
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

_MAX_LOG_BYTES = 2 * 1024 * 1024
_HEADER_RULE = "=" * 72

_LOCK = threading.RLock()
_log_file = None
_log_path: Path | None = None
_original_stdout = None
_original_stderr = None
_installed = False
_qt_message_handler = None


def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _write_unlocked(text: str) -> None:
    if not text or _log_file is None:
        return
    try:
        _log_file.write(text)
        _log_file.flush()
    except Exception:
        pass


def _flush_unlocked() -> None:
    if _log_file is not None:
        try:
            _log_file.flush()
        except Exception:
            pass


def log_message(level: str, message: str) -> None:
    """Append a timestamped, prefixed message to the crash log."""
    lines = str(message).splitlines() or [""]
    stamp = _timestamp()
    payload = "".join(f"{stamp} [{level}] {line}\n" for line in lines)
    with _LOCK:
        _write_unlocked(payload)


class _TeeStream:
    """Write to the original console stream and to the log file."""

    def __init__(self, original, log_file, label: str):
        self._original = original
        self._log_file = log_file
        self._label = label
        self._pending = ""
        self.encoding = getattr(original, "encoding", None) or "utf-8"
        self.errors = getattr(original, "errors", None) or "replace"

    def write(self, data):
        if not isinstance(data, str):
            data = str(data)
        if not data:
            return 0
        with _LOCK:
            if self._original is not None:
                try:
                    self._original.write(data)
                    if data.endswith("\n"):
                        self._original.flush()
                except Exception:
                    pass
            self._pending += data
            if "\n" in self._pending:
                lines = self._pending.split("\n")
                self._pending = lines.pop()
                stamp = _timestamp()
                payload = "".join(
                    f"{stamp} [{self._label}] {line}\n" for line in lines
                )
                _write_unlocked(payload)
        return len(data)

    def flush(self):
        with _LOCK:
            if self._pending:
                _write_unlocked(
                    f"{_timestamp()} [{self._label}] {self._pending}\n"
                )
                self._pending = ""
            if self._original is not None:
                try:
                    self._original.flush()
                except Exception:
                    pass
            _flush_unlocked()

    def isatty(self):
        try:
            return bool(self._original and self._original.isatty())
        except Exception:
            return False

    def writable(self):
        return True

    def readable(self):
        return False

    def fileno(self):
        if self._original is not None:
            try:
                return self._original.fileno()
            except Exception:
                pass
        return self._log_file.fileno()

    @property
    def closed(self):
        return False


def _write_original_stderr(text: str) -> None:
    if _original_stderr is None:
        return
    try:
        _original_stderr.write(text)
        _original_stderr.flush()
    except Exception:
        pass


def _excepthook(exc_type, exc_value, exc_tb):
    detail = "".join(
        traceback.format_exception(exc_type, exc_value, exc_tb)
    ).rstrip()
    log_message("ERROR", "Unhandled exception:\n" + detail)
    _write_original_stderr(detail + "\n")


def _threading_excepthook(args):
    thread_name = getattr(args.thread, "name", "unknown")
    detail = "".join(
        traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)
    ).rstrip()
    log_message(
        "ERROR",
        f"Unhandled exception in thread {thread_name}:\n{detail}",
    )
    _write_original_stderr(detail + "\n")


def _unraisablehook(unraisable):
    detail = "".join(
        traceback.format_exception(
            unraisable.exc_type,
            unraisable.exc_value,
            unraisable.exc_traceback,
        )
    ).rstrip()
    reason = unraisable.err_msg or "Unraisable exception"
    obj = getattr(unraisable, "object", None)
    if obj is not None:
        try:
            reason += f" ({repr(obj)[:200]})"
        except Exception:
            pass
    log_message("ERROR", f"{reason}:\n{detail}")


def install_qt_message_handler() -> None:
    """Route Qt log messages into the crash log."""
    global _qt_message_handler
    if _qt_message_handler is not None:
        return
    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler
    except Exception:
        return

    level_names = {}
    for attr, name in (
        ("QtDebugMsg", "DEBUG"),
        ("QtInfoMsg", "INFO"),
        ("QtWarningMsg", "WARNING"),
        ("QtCriticalMsg", "CRITICAL"),
        ("QtFatalMsg", "FATAL"),
    ):
        value = getattr(QtMsgType, attr, None)
        if value is not None:
            level_names[value] = name

    def handler(mode, context, message):
        level = level_names.get(mode, str(mode))
        prefix = f"Qt:{level}"
        if context is not None:
            filename = getattr(context, "file", "") or ""
            line = getattr(context, "line", 0)
            if filename:
                prefix += f" {filename}:{line}"
        log_message(prefix, message)

    _qt_message_handler = handler
    qInstallMessageHandler(handler)


def _rotate_log(path: Path) -> None:
    try:
        if path.stat().st_size < _MAX_LOG_BYTES:
            return
    except OSError:
        return
    backup = path.with_name(path.name + ".1")
    older = path.with_name(path.name + ".2")
    try:
        if older.exists():
            older.unlink()
        if backup.exists():
            backup.replace(older)
        path.replace(backup)
    except OSError:
        pass


def _log_path_for(log_dir=None) -> Path:
    if log_dir is not None:
        from utils.config_paths import ensure_dir
        return ensure_dir(Path(log_dir)) / "libretto.log"
    from utils.config_paths import ensure_dir, get_data_dir
    return ensure_dir(get_data_dir() / "logs") / "libretto.log"


def setup_crash_logging(log_dir=None):
    """Enable persistent crash logging. Returns the log file path (or None)."""
    global _log_file, _log_path, _installed
    global _original_stdout, _original_stderr

    with _LOCK:
        if _installed:
            return _log_path
        try:
            path = _log_path_for(log_dir)
            _rotate_log(path)
            log_file = open(path, "a", encoding="utf-8", errors="replace", buffering=1)
            from utils.config_paths import harden_file
            harden_file(path)
        except Exception:
            return None

        _log_file = log_file
        _log_path = path

        try:
            faulthandler.enable(file=log_file, all_threads=True)
        except Exception:
            pass

        try:
            from version import get_version
            app_version = get_version()
        except Exception:
            app_version = "unknown"

        pyside_version = "not imported"
        try:
            from importlib.metadata import version as package_version
            pyside_version = package_version("PySide6")
        except Exception:
            pass

        log_message("INFO", _HEADER_RULE)
        log_message("INFO", f"Libretto {app_version} starting (PID {os.getpid()})")
        log_message(
            "INFO",
            f"Python {platform.python_version()} | PySide6 {pyside_version} | "
            f"{platform.platform()}",
        )
        log_message("INFO", f"Executable: {sys.executable}")
        log_message("INFO", f"Command: {' '.join(sys.argv)}")
        log_message("INFO", _HEADER_RULE)

        _original_stdout = sys.stdout
        _original_stderr = sys.stderr
        sys.stdout = _TeeStream(_original_stdout, log_file, "stdout")
        sys.stderr = _TeeStream(_original_stderr, log_file, "stderr")
        sys.excepthook = _excepthook
        threading.excepthook = _threading_excepthook
        sys.unraisablehook = _unraisablehook

        _installed = True
        return path
