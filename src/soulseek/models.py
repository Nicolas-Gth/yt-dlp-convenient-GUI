"""Data structures shared by the Soulseek backend."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional

AUDIO_EXTENSIONS = {
    ".mp3", ".flac", ".opus", ".ogg", ".m4a", ".aac", ".wav", ".aiff",
    ".aif", ".ape", ".wv", ".alac", ".wma", ".dsf", ".dff",
}
LOSSLESS_EXTENSIONS = {".flac", ".wav", ".aiff", ".aif", ".ape", ".wv", ".alac", ".dsf", ".dff"}


def extension_of(filename: str) -> str:
    """Return the lower-case extension of a Soulseek path."""
    base = os.path.basename(filename.replace("\\", "/"))
    return os.path.splitext(base)[1].lower()


def is_audio(filename: str) -> bool:
    return extension_of(filename) in AUDIO_EXTENSIONS


def is_lossless(filename: str) -> bool:
    return extension_of(filename) in LOSSLESS_EXTENSIONS


@dataclass
class SoulseekFile:
    """A single file offered by a peer in a search response."""
    username: str = ""
    filename: str = ""
    size: int = 0
    bitrate: int = 0
    bit_depth: int = 0
    sample_rate: int = 0
    length: int = 0
    has_free_slot: bool = False
    queue_length: int = 0
    upload_speed: int = 0
    locked: bool = False
    score: float = 0.0

    # Parsed metadata (see soulseek.search.parse_filename)
    artist: str = ""
    title: str = ""
    album: str = ""
    track_number: Optional[int] = None
    year: str = ""

    @property
    def basename(self) -> str:
        return os.path.basename(self.filename.replace("\\", "/"))

    @property
    def remote_dir(self) -> str:
        path = self.filename.replace("\\", "/")
        return os.path.dirname(path)

    @property
    def extension(self) -> str:
        return extension_of(self.filename).lstrip(".")

    @property
    def lossless(self) -> bool:
        return is_lossless(self.filename)

    @property
    def effective_bitrate(self) -> int:
        """Bitrate for display/sorting; lossless is treated as the best tier."""
        if self.lossless:
            return 10000
        return int(self.bitrate or 0)

    @property
    def display_name(self) -> str:
        if self.artist and self.title:
            return f"{self.artist} - {self.title}"
        return self.title or self.basename

    def as_selection(self) -> dict:
        """Serialise the file for the UI table / DownloadConfig."""
        return {
            "username": self.username,
            "filename": self.filename,
            "size": int(self.size or 0),
            "bitrate": int(self.bitrate or 0),
            "length": int(self.length or 0),
            "extension": self.extension,
            "artist": self.artist,
            "title": self.title,
            "album": self.album,
            "track_number": self.track_number,
            "year": self.year,
            "lossless": self.lossless,
        }

    @classmethod
    def from_api(cls, username: str, file_data: dict, response: dict) -> "SoulseekFile":
        return cls(
            username=username,
            filename=file_data.get("filename", "") or "",
            size=int(file_data.get("size", 0) or 0),
            bitrate=int(file_data.get("bitRate", 0) or 0),
            bit_depth=int(file_data.get("bitDepth", 0) or 0),
            sample_rate=int(file_data.get("sampleRate", 0) or 0),
            length=int(file_data.get("length", 0) or 0),
            has_free_slot=bool(response.get("hasFreeUploadSlot", False)),
            queue_length=int(response.get("queueLength", 0) or 0),
            upload_speed=int(response.get("uploadSpeed", 0) or 0),
            locked=bool(file_data.get("isLocked", False) or file_data.get("locked", False)),
        )


@dataclass
class FolderGroup:
    """Files from one peer that live in the same remote directory."""
    username: str
    directory: str
    files: List[SoulseekFile] = field(default_factory=list)

    @property
    def album(self) -> str:
        for file in self.files:
            if file.album:
                return file.album
        return os.path.basename(self.directory.replace("\\", "/")) or "Unknown Album"

    @property
    def artist(self) -> str:
        for file in self.files:
            if file.artist:
                return file.artist
        return ""

    @property
    def total_size(self) -> int:
        return sum(file.size for file in self.files)

    @property
    def is_album_like(self) -> bool:
        return len(self.files) >= 2

    def sorted_files(self) -> List[SoulseekFile]:
        def key(file: SoulseekFile):
            if file.track_number is not None:
                return (0, file.track_number, file.basename.lower())
            return (1, 0, file.basename.lower())
        return sorted(self.files, key=key)
