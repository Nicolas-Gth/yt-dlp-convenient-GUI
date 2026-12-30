"""Soulseek integration (slskd sidecar + REST client)."""
from .client import SlskdAuthError, SlskdClient, SlskdError
from .daemon import (
    SlskdDaemon,
    SlskdUnavailable,
    SoulseekCredentialsMissing,
)
from .models import FolderGroup, SoulseekFile
from .search import build_album_info, build_selection_info, group_by_folder, parse_filename, rank_files

__all__ = [
    "SlskdAuthError",
    "SlskdClient",
    "SlskdDaemon",
    "SlskdError",
    "SlskdUnavailable",
    "SoulseekCredentialsMissing",
    "SoulseekFile",
    "FolderGroup",
    "build_album_info",
    "build_selection_info",
    "group_by_folder",
    "parse_filename",
    "rank_files",
]
