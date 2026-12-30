"""
Settings manager for persistent application configuration.
"""
import json
import os
import tempfile
from pathlib import Path
from typing import Dict, Any, Optional

from .config_paths import (
    CONFIG_FILE_NAME,
    LEGACY_CONFIG_FILE_NAME,
    ensure_dir,
    get_config_dir,
    harden_file,
    migrate_legacy_file,
)


class SettingsManager:
    """Manages persistent application settings."""
    
    def __init__(self):
        """Initialize settings manager with the per-user config directory."""
        self.config_dir = self._get_config_directory()
        self.config_file = self.config_dir / CONFIG_FILE_NAME
        self._ensure_config_directory()
        self._migrate_legacy_config()
        self._default_settings = {
            "last_download_directory": "",
            "window_geometry": "",
            "last_format": "mp3",  # "mp3" or "mp4"
            "last_bitrate": "Best",
            "last_opus_bitrate": "Best",
            "last_quality": "Best",
            "last_playlist_mode": False,  # True for playlist, False for single video
            "last_format_var": 1,  # 1 for MP3, 2 for MP4
            "last_soulseek_format_var": 4,  # 4 = keep the original format
            "last_playlist_start": 1,
            "last_playlist_end": 999,
            "last_normalize_volume": False,
            "last_normalize_target": -14.0,
            "last_enrich_metadata": False,
            "last_prevent_sleep": False,
            "prevent_sleep": False,
            "disable_animations": False,
            "track_numbering_start": 1,
            "track_numbering_step": 1,
            "track_numbering_order": "selection",
            "use_experimental_branch": False,
            "last_output_template": "",
            "last_source": "youtube",
            "last_tab": "library",
            # Soulseek (slskd sidecar)
            "soulseek_username": "",
            "soulseek_password": "",
            "soulseek_share_dir": "",
            "soulseek_share_enabled": False,
            "soulseek_share_use_download_dir": True,
            "soulseek_slskd_path": "",      # empty = auto-download / bundled
            "soulseek_external_url": "",    # non-empty = use an existing slskd
            "soulseek_external_api_key": "",
            "soulseek_table_column_widths": [],
            "downloaded_table_column_widths": [],
            "skipped_table_column_widths": [],
            "download_splitter_sizes": [],
            "files_splitter_sizes": [],
            "files_visible_columns": ["filename", "title", "artist", "lyrics", "size", "modified"]
        }
        
    def _get_config_directory(self) -> Path:
        """Return the per-user configuration directory."""
        return get_config_dir()
    
    def _ensure_config_directory(self):
        """Create the configuration directory if needed."""
        try:
            ensure_dir(self.config_dir)
        except Exception as e:
            print(f"Warning: Could not create config directory {self.config_dir}: {e}")

    def _migrate_legacy_config(self):
        """Rename the legacy per-user config, then import the project-root one."""
        legacy_user = self.config_dir / LEGACY_CONFIG_FILE_NAME
        if legacy_user.is_file() and not self.config_file.exists():
            try:
                os.replace(legacy_user, self.config_file)
                harden_file(self.config_file)
                print(f"[config] Renamed legacy configuration {legacy_user} -> {self.config_file}")
            except OSError as exc:
                print(f"[config] Could not rename legacy configuration: {exc}")
        project_root = Path(__file__).resolve().parent.parent.parent
        legacy = project_root / LEGACY_CONFIG_FILE_NAME
        migrate_legacy_file(legacy, self.config_file)
    
    def load_settings(self) -> Dict[str, Any]:
        """Load settings from config file."""
        try:
            if self.config_file.exists():
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                # Merge with defaults to ensure all keys exist
                merged_settings = self._default_settings.copy()
                merged_settings.update(settings)
                return merged_settings
            else:
                return self._default_settings.copy()
        except Exception as e:
            print(f"Warning: Could not load settings from {self.config_file}: {e}")
            return self._default_settings.copy()
    
    def save_settings(self, settings: Dict[str, Any]):
        """Save settings atomically and restrict file permissions."""
        try:
            ensure_dir(self.config_dir)
            fd, tmp_path = tempfile.mkstemp(
                prefix=".settings-", suffix=".json", dir=str(self.config_dir)
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(settings, f, indent=2, ensure_ascii=False)
                os.replace(tmp_path, self.config_file)
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
            harden_file(self.config_file)
        except Exception as e:
            print(f"Warning: Could not save settings to {self.config_file}: {e}")
    
    def get_last_download_directory(self) -> str:
        """Get the last used download directory."""
        settings = self.load_settings()
        last_dir = settings.get("last_download_directory", "")
        
        # Verify the directory still exists if it was previously set
        if last_dir and os.path.exists(last_dir) and os.path.isdir(last_dir):
            return last_dir
        
        # Return empty string if no valid directory was previously saved
        return ""
    
    def set_last_download_directory(self, directory: str):
        """Save the last used download directory."""
        if not directory or not os.path.exists(directory):
            return
        
        settings = self.load_settings()
        settings["last_download_directory"] = directory
        self.save_settings(settings)
    
    def get_setting(self, key: str, default: Any = None) -> Any:
        """Get a specific setting value."""
        settings = self.load_settings()
        return settings.get(key, default)
    
    def set_setting(self, key: str, value: Any):
        """Set a specific setting value."""
        settings = self.load_settings()
        settings[key] = value
        self.save_settings(settings)
    
    def get_last_format_preferences(self) -> Dict[str, Any]:
        """Get the last used format preferences."""
        settings = self.load_settings()
        return {
            "format_var": settings.get("last_format_var", 1),
            "soulseek_format_var": settings.get("last_soulseek_format_var", 4),
            "bitrate": settings.get("last_bitrate", "Best"),
            "opus_bitrate": settings.get("last_opus_bitrate", "Best"),
            "quality": settings.get("last_quality", "Best"),
            "playlist_mode": settings.get("last_playlist_mode", False),
            "playlist_start": settings.get("last_playlist_start", 1),
            "playlist_end": settings.get("last_playlist_end", 999),
            "normalize_volume": settings.get("last_normalize_volume", False),
            "normalize_target": settings.get("last_normalize_target", -14.0),
            "enrich_metadata": settings.get("last_enrich_metadata", False),
            "output_template": settings.get("last_output_template", "")
        }
    
    def save_format_preferences(self, format_var: int, bitrate: str, quality: str, playlist_mode: bool,
                                opus_bitrate: str = "Best",
                                playlist_start: int = 1, playlist_end: int = 999,
                                normalize_volume: bool = False, normalize_target: float = -14.0,
                                enrich_metadata: bool = False,
                                output_template: str = "",
                                source: str = "youtube"):
        """Save format preferences (per download source)."""
        settings = self.load_settings()
        if source == "soulseek":
            settings["last_soulseek_format_var"] = 4 if format_var == 2 else format_var
        else:
            settings["last_format_var"] = 1 if format_var == 4 else format_var
        settings["last_bitrate"] = bitrate
        settings["last_opus_bitrate"] = opus_bitrate
        settings["last_quality"] = quality
        settings["last_playlist_mode"] = playlist_mode
        settings["last_playlist_start"] = playlist_start
        settings["last_playlist_end"] = playlist_end
        settings["last_normalize_volume"] = normalize_volume
        settings["last_normalize_target"] = normalize_target
        settings["last_enrich_metadata"] = enrich_metadata
        settings["last_output_template"] = output_template
        self.save_settings(settings)


    def get_last_source(self) -> str:
        """Return the last used download source ('youtube' or 'soulseek')."""
        return self.load_settings().get("last_source", "youtube")

    def set_last_source(self, source: str):
        """Remember the last used download source."""
        settings = self.load_settings()
        settings["last_source"] = source
        self.save_settings(settings)

    # ------------------------------------------------------------------
    # Soulseek
    # ------------------------------------------------------------------

    _SOULSEEK_KEYS = (
        "soulseek_username",
        "soulseek_password",
        "soulseek_share_dir",
        "soulseek_share_enabled",
        "soulseek_share_use_download_dir",
        "soulseek_slskd_path",
        "soulseek_external_url",
        "soulseek_external_api_key",
    )

    def get_soulseek_config(self) -> Dict[str, Any]:
        """Return every Soulseek-related setting with defaults applied."""
        settings = self.load_settings()
        config = {
            key: settings.get(key, self._default_settings.get(key))
            for key in self._SOULSEEK_KEYS
        }
        if config.get("soulseek_share_use_download_dir", True):
            config["soulseek_share_dir"] = self.get_last_download_directory() or ""
        return config

    def save_soulseek_config(self, **changes) -> None:
        """Persist a subset of the Soulseek settings."""
        unknown = set(changes) - set(self._SOULSEEK_KEYS)
        if unknown:
            raise ValueError(f"Unknown Soulseek setting(s): {', '.join(sorted(unknown))}")
        settings = self.load_settings()
        settings.update(changes)
        self.save_settings(settings)


# Global settings manager instance
settings_manager = SettingsManager()
