"""Parsing, ranking and grouping of Soulseek search results.

Soulseek has no central catalogue: peers answer a live search with raw file
paths.  This module turns those paths into something the rest of the
application can reason about (artist/title/album/track number) and ranks the
results so the best source is offered first.
"""
from __future__ import annotations

import math
import os
import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Tuple

from .models import FolderGroup, SoulseekFile, is_audio, is_lossless

_TRACK_RE = re.compile(
    r"^\s*(?:cd\s*\d+\s*[-_. ]*)?(\d{1,3})\s*(?:[.\-–—_]\s*|\s+)(.+)$",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"(?:\(|\[|\b)(19|20)\d{2}(?:\)|\]|\b)")
_QUALITY_TAG_RE = re.compile(
    r"[\[\(]\s*(?:"
    r"flac|mp3|aac|m4a|opus|wav|320|256|192|128|v0|v2|hq|hd|lossless|web|cdrip"
    r"|(?:19|20)\d{2}"
    r")(?:\s*[^\]\)]*)?[\]\)]",
    re.IGNORECASE,
)

_GENERIC_FOLDERS = {
    "music", "downloads", "download", "shared", "share", "shares",
    "soulseek", "mp3", "flac", "sorted", "unsorted",
    "complete", "incomplete", "torrents", "mixes",
}


def normalize_text(text: str) -> str:
    """Lower-case, accent-folded text used for comparisons."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_folder_name(name: str) -> str:
    cleaned = _QUALITY_TAG_RE.sub("", name or "")
    cleaned = cleaned.replace("_", " ").strip(" .-_")
    return re.sub(r"\s+", " ", cleaned).strip()


def _split_artist_title(text: str) -> Tuple[str, str]:
    match = re.match(r"^\s*(.+?)\s+[-–—]\s+(.+?)\s*$", text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", text.strip()


def parse_filename(filename: str) -> Dict[str, object]:
    """Extract artist/title/album/track number from a remote file path."""
    path = (filename or "").replace("\\", "/")
    parts = [part for part in path.split("/") if part]
    if not parts:
        return {}

    base = os.path.splitext(parts[-1])[0].replace("_", " ").strip()
    folders = parts[:-1]
    album_folder = folders[-1] if folders else ""
    artist_folder = folders[-2] if len(folders) >= 2 else ""

    track_number: Optional[int] = None
    match = _TRACK_RE.match(base)
    if match:
        candidate = int(match.group(1))
        if 0 < candidate <= 999:
            track_number = candidate
            base = match.group(2).strip()

    artist, title = _split_artist_title(base)

    album = _clean_folder_name(album_folder)
    if album.lower() in _GENERIC_FOLDERS:
        album = ""

    if not artist and artist_folder:
        folder = _clean_folder_name(artist_folder)
        if folder and folder.lower() not in _GENERIC_FOLDERS:
            artist = folder

    year = ""
    year_match = _YEAR_RE.search(album_folder or "") or _YEAR_RE.search(base)
    if year_match:
        year = year_match.group(0).strip("()[] ")

    if not title:
        title = base

    return {
        "artist": artist,
        "title": title,
        "album": album,
        "track_number": track_number,
        "year": year,
    }


def _query_tokens(query: str) -> set:
    return {token for token in normalize_text(query).split() if len(token) > 1}


def score_file(file: SoulseekFile, query_tokens: set, *,
               prefer_lossless: bool = True, min_bitrate: int = 0) -> float:
    """Score a search result; ``-inf`` means it must be discarded."""
    if file.locked or not is_audio(file.filename):
        return float("-inf")

    score = 0.0
    if is_lossless(file.filename):
        score += 1200.0 if prefer_lossless else 600.0
    else:
        bitrate = file.bitrate or 0
        if min_bitrate and bitrate and bitrate < min_bitrate:
            return float("-inf")
        score += float(bitrate or 192)

    if file.has_free_slot:
        score += 250.0
    score -= min(file.queue_length, 200) * 3.0
    if file.upload_speed > 0:
        score += min(math.log10(file.upload_speed + 1), 7.0) * 10.0

    if query_tokens:
        haystack = normalize_text(f"{file.artist} {file.title} {file.album} {file.basename}")
        hits = sum(1 for token in query_tokens if token in haystack)
        score += hits * 40.0

        if file.artist and file.title:
            both = f"{normalize_text(file.artist)} {normalize_text(file.title)}"
            if all(token in both for token in query_tokens):
                score += 120.0

    return score


def rank_files(files: Iterable[SoulseekFile], query: str = "", *,
               prefer_lossless: bool = True, min_bitrate: int = 0) -> List[SoulseekFile]:
    """Return the best audio files first, de-duplicated."""
    tokens = _query_tokens(query)
    seen = set()
    ranked: List[SoulseekFile] = []
    for file in files:
        key = (file.username, file.filename.lower())
        if key in seen:
            continue
        seen.add(key)
        parsed = parse_filename(file.filename)
        if not file.artist:
            file.artist = str(parsed.get("artist") or "")
        if not file.title:
            file.title = str(parsed.get("title") or "")
        if not file.album:
            file.album = str(parsed.get("album") or "")
        if file.track_number is None:
            file.track_number = parsed.get("track_number")
        if not file.year:
            file.year = str(parsed.get("year") or "")
        file.score = score_file(
            file, tokens, prefer_lossless=prefer_lossless, min_bitrate=min_bitrate
        )
        if file.score == float("-inf"):
            continue
        ranked.append(file)

    ranked.sort(key=lambda f: (f.score, f.size), reverse=True)
    return ranked


def group_by_folder(files: Iterable[SoulseekFile]) -> List[FolderGroup]:
    """Group files by peer + remote directory, best groups first."""
    groups: Dict[Tuple[str, str], FolderGroup] = {}
    for file in files:
        if not file.artist or not file.title or file.track_number is None:
            parsed = parse_filename(file.filename)
            file.artist = file.artist or str(parsed.get("artist") or "")
            file.title = file.title or str(parsed.get("title") or "")
            file.album = file.album or str(parsed.get("album") or "")
            if file.track_number is None:
                file.track_number = parsed.get("track_number")
            file.year = file.year or str(parsed.get("year") or "")
        key = (file.username, file.remote_dir.lower())
        group = groups.get(key)
        if group is None:
            group = FolderGroup(username=file.username, directory=file.remote_dir)
            groups[key] = group
        group.files.append(file)

    def group_score(group: FolderGroup) -> float:
        best = max((f.score for f in group.files), default=0.0)
        album_bonus = 150.0 if group.is_album_like else 0.0
        return best + album_bonus

    return sorted(groups.values(), key=group_score, reverse=True)


def build_album_info(group: FolderGroup) -> dict:
    """Build the yt-dlp-shaped ``video_infos`` dict for a folder selection."""
    files = group.sorted_files()
    album = group.album
    artist = group.artist
    entries = []
    for index, file in enumerate(files, start=1):
        entries.append(file_to_entry(file, index, len(files), album, artist))
    return {
        "id": f"soulseek:{group.username}:{group.directory}",
        "title": album or (group.directory or "Soulseek"),
        "playlist_title": album or (group.directory or "Soulseek"),
        "playlist_count": len(entries),
        "entries": entries,
    }


def build_selection_info(selection: List[dict], title: str = "") -> dict:
    """Build a yt-dlp-shaped ``video_infos`` dict from UI selections."""
    entries = []
    total = len(selection)
    for index, item in enumerate(selection, start=1):
        entries.append(selection_to_entry(item, index, total))
    album = title or (entries[0]["album"] if entries else "")
    return {
        "id": "soulseek:selection",
        "title": album or "Soulseek",
        "playlist_title": album or "Soulseek",
        "playlist_count": total,
        "entries": entries,
    }


def file_to_entry(file: SoulseekFile, index: int, total: int,
                  album: str = "", artist: str = "") -> dict:
    title = file.title or os.path.splitext(file.basename)[0]
    artist = artist or file.artist
    album = album or file.album
    return {
        "id": f"soulseek:{file.username}:{file.filename}",
        "title": f"{artist} - {title}" if artist and title else title,
        "track": title,
        "artist": artist,
        "artists": [artist] if artist else [],
        "uploader": artist,
        "channel": artist,
        "album": album,
        "release_year": file.year,
        "duration": file.length,
        "thumbnail": "",
        "playlist_index": index,
        "n_entries": total,
        "playlist_title": album,
        "tracknumber": file.track_number,
        "track_total": total,
        "ext": file.extension,
        "soulseek": {
            "username": file.username,
            "filename": file.filename,
            "size": file.size,
        },
    }


def selection_to_entry(item: dict, index: int, total: int) -> dict:
    filename = item.get("filename", "") or ""
    parsed = parse_filename(filename)
    title = item.get("title") or parsed.get("title") or os.path.basename(filename)
    artist = item.get("artist") or parsed.get("artist") or ""
    album = item.get("album") or parsed.get("album") or ""
    year = item.get("year") or parsed.get("year") or ""
    track_number = item.get("track_number")
    if track_number is None:
        track_number = parsed.get("track_number")
    return {
        "id": f"soulseek:{item.get('username', '')}:{filename}",
        "title": f"{artist} - {title}" if artist and title else title,
        "track": title,
        "artist": artist,
        "artists": [artist] if artist else [],
        "uploader": artist,
        "channel": artist,
        "album": album,
        "release_year": year,
        "duration": int(item.get("length", 0) or 0),
        "thumbnail": "",
        "playlist_index": index,
        "n_entries": total,
        "playlist_title": album,
        "tracknumber": track_number,
        "track_total": total,
        "ext": str(item.get("extension", "") or os.path.splitext(filename)[1].lstrip(".")),
        "soulseek": {
            "username": item.get("username", ""),
            "filename": filename,
            "size": int(item.get("size", 0) or 0),
        },
    }
