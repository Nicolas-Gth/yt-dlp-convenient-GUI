"""Platform-specific locations for user configuration and application data.

Historically the application stored ``yt-dlp-gui-config.json`` at the project
root, which is fine for a portable app but a poor place for secrets (and it
pollutes the git working tree).  Settings now live in the standard per-user
directory, with an automatic one-time migration of the legacy file.

Layout (``APP_DIR_NAME`` = ``yt-dlp-convenient-gui``):

* Linux   : ``$XDG_CONFIG_HOME/...`` (default ``~/.config``)
            ``$XDG_DATA_HOME/...``   (default ``~/.local/share``)
* macOS   : ``~/Library/Application Support/...``
* Windows : ``%APPDATA%\\...`` for config, ``%LOCALAPPDATA%\\...`` for data

Files containing secrets are created with ``0600`` permissions and their
directories with ``0700`` on POSIX systems.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_DIR_NAME = "yt-dlp-convenient-gui"


def _home() -> Path:
    return Path.home()


def get_config_dir() -> Path:
    """Return the per-user configuration directory for the application."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(_home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = str(_home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(_home() / ".config")
    return Path(base) / APP_DIR_NAME


def get_data_dir() -> Path:
    """Return the per-user data directory (slskd runtime, caches, …)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(_home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(_home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(_home() / ".local" / "share")
    return Path(base) / APP_DIR_NAME


def get_cache_dir() -> Path:
    """Return the per-user cache directory."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(_home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(_home() / "Library" / "Caches")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or str(_home() / ".cache")
    return Path(base) / APP_DIR_NAME


def ensure_dir(path: Path, private: bool = True) -> Path:
    """Create *path* (and parents) and restrict permissions on POSIX."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if private and os.name == "posix":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
    return path


def harden_file(path: Path) -> None:
    """Restrict a file to the current user (best effort, POSIX only)."""
    if os.name != "posix":
        return
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def migrate_legacy_file(legacy: Path, target: Path) -> bool:
    """Copy *legacy* to *target* once, without deleting the original.

    Returns True when a migration took place.
    """
    legacy = Path(legacy)
    target = Path(target)
    if target.exists() or not legacy.is_file():
        return False
    try:
        ensure_dir(target.parent)
        shutil.copy2(legacy, target)
        harden_file(target)
        print(f"[config] Migrated legacy configuration {legacy} -> {target}")
        return True
    except OSError as exc:
        print(f"[config] Could not migrate legacy configuration: {exc}")
        return False
