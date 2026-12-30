"""Canonical track-number handling across audio containers.

The application stores the track number and the total number of tracks in
separate tags.  This avoids the inconsistent ``N`` / ``N/TOTAL`` values that
used to be written depending on the file format or the code path:

* Vorbis comments (FLAC, Ogg Opus, Ogg Vorbis): ``TRACKNUMBER`` + ``TRACKTOTAL``
* MP4/M4A: ``trkn`` pair ``(number, total)`` (the container stores both)
* ID3 (MP3): ``TRCK`` = number only, ``TXXX:TRACKTOTAL`` = total
  (ID3 has no native separate total frame)

Reading is tolerant: values such as ``"03"`` or ``"3/12"`` are accepted and
normalized, so old files are displayed correctly without being rewritten.
"""
from __future__ import annotations

import re
from typing import Any, Optional, Tuple

_TRACK_RE = re.compile(r"^\s*(\d+)\s*(?:/\s*(\d+))?\s*$")
_WORD_TRACK_RE = re.compile(r"^\s*(\d+)\s+(?:of|sur)\s+(\d+)\s*$", re.IGNORECASE)


def _first(value: Any) -> Any:
    """Return the first element of a tag value, if it is a sequence."""
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value


def _canonical(value: Any) -> Optional[str]:
    """Return a clean numeric string (no leading zeros) or a trimmed string."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        return str(int(text))
    return text


def parse_track_value(value: Any) -> Tuple[Optional[str], Optional[str]]:
    """Parse ``N``, ``NN``, ``N/TOTAL`` or ``N of TOTAL``.

    Returns ``(number, total)``.  Either part can be ``None``.  Non-numeric
    values (for example vinyl side numbers like ``A1``) are preserved as the
    track number, with no total.
    """
    if value is None:
        return None, None

    # ID3 frames expose their values through ``.text``.
    value = getattr(value, "text", value)

    # Vorbis tags are lists; MP4 ``trkn`` is a list containing one pair.
    while isinstance(value, (list, tuple)) and len(value) == 1:
        value = value[0]
    if isinstance(value, (list, tuple)):
        number = _canonical(value[0]) if len(value) > 0 else None
        total = _canonical(value[1]) if len(value) > 1 else None
        return number, total

    text = str(value).strip()
    if not text:
        return None, None

    match = _TRACK_RE.match(text)
    if match:
        return _canonical(match.group(1)), _canonical(match.group(2))

    match = _WORD_TRACK_RE.match(text)
    if match:
        return _canonical(match.group(1)), _canonical(match.group(2))

    return _canonical(text), None



def format_track_number(value: Any, width: int = 2) -> str:
    """Format a track number with leading zeros to *width* digits."""
    number, _ = parse_track_value(value)
    if number and number.isdigit():
        return number.zfill(width)
    return str(value or '')

def _is_vorbis(audio: Any) -> bool:
    try:
        from mutagen.flac import FLAC
        from mutagen.oggopus import OggOpus
        from mutagen.oggvorbis import OggVorbis

        return isinstance(audio, (FLAC, OggOpus, OggVorbis))
    except Exception:
        return False


def _is_mp4(audio: Any) -> bool:
    try:
        from mutagen.mp4 import MP4

        return isinstance(audio, MP4)
    except Exception:
        return False


def _id3_tags(audio: Any):
    """Return the ID3 tag mapping for an MP3/ID3 object."""
    from mutagen.id3 import ID3

    if isinstance(audio, ID3):
        return audio
    return getattr(audio, "tags", None)


def _delete_vorbis_keys(tags: Any, *keys: str) -> None:
    if tags is None:
        return
    wanted = {key.lower() for key in keys}
    for key in list(tags.keys()):
        if key.lower() in wanted:
            del tags[key]


def _get_txxx(tags: Any, desc: str) -> Optional[str]:
    if tags is None:
        return None
    try:
        frame = tags.get(f"TXXX:{desc}")
        if frame is not None:
            return _first(getattr(frame, "text", frame))
        for candidate in tags.getall("TXXX"):
            if str(getattr(candidate, "desc", "")).upper() == desc.upper():
                return _first(getattr(candidate, "text", None))
    except Exception:
        pass
    return None


def _delete_txxx(tags: Any, *descs: str) -> None:
    """Delete TXXX frames by description, case-insensitively."""
    if tags is None:
        return
    wanted = {desc.upper() for desc in descs}
    try:
        for frame in list(tags.getall("TXXX")):
            if str(getattr(frame, "desc", "")).upper() in wanted:
                try:
                    tags.delall(frame.HashKey)
                except Exception:
                    pass
    except Exception:
        pass


def read_track_number(audio: Any) -> Tuple[Optional[str], Optional[str]]:
    """Read the track number and total from *audio* in any supported format."""
    if audio is None:
        return None, None

    if _is_mp4(audio):
        tags = getattr(audio, "tags", None)
        if tags is None:
            return None, None
        trkn = tags.get("trkn")
        if trkn:
            return parse_track_value(trkn)
        return None, None

    if _is_vorbis(audio):
        tags = getattr(audio, "tags", None) or {}
        number, total = parse_track_value(tags.get("tracknumber"))
        if not total:
            for key in ("tracktotal", "totaltracks", "total_tracks"):
                total, _ = parse_track_value(tags.get(key))
                if total:
                    break
        return number, total

    tags = _id3_tags(audio)
    number, total = parse_track_value(tags.get("TRCK") if tags is not None else None)
    if not total:
        total = _get_txxx(tags, "TRACKTOTAL") or _get_txxx(tags, "TOTALTRACKS")
    return number, total


def clear_track_number(audio: Any) -> None:
    """Remove track number and total tags without touching any other tag."""
    if audio is None:
        return

    if _is_mp4(audio):
        tags = getattr(audio, "tags", None)
        if tags is not None and "trkn" in tags:
            del tags["trkn"]
        return

    if _is_vorbis(audio):
        _delete_vorbis_keys(
            getattr(audio, "tags", None),
            "tracknumber", "tracktotal", "totaltracks", "total_tracks",
        )
        return

    tags = _id3_tags(audio)
    if tags is None:
        return
    try:
        tags.delall("TRCK")
        _delete_txxx(tags, "TRACKTOTAL", "TOTALTRACKS")
    except Exception:
        pass


def set_track_number(audio: Any, number: Any, total: Any = None) -> None:
    """Write a canonical track number and, when provided, a separate total.

    The number is stored alone (never ``N/TOTAL``).  Passing ``None`` as the
    number clears both values; callers that want to preserve an existing
    number should simply not call this function.
    """
    number = _canonical(number)
    total = _canonical(total)
    if not number:
        clear_track_number(audio)
        return
    if total and not total.isdigit():
        total = None

    if _is_mp4(audio):
        tags = getattr(audio, "tags", None)
        if tags is None:
            return
        if not number.isdigit():
            return
        total_int = int(total) if total else 0
        tags["trkn"] = [(int(number), total_int)]
        return

    if _is_vorbis(audio):
        tags = getattr(audio, "tags", None)
        if tags is None:
            return
        tags["tracknumber"] = [number]
        _delete_vorbis_keys(tags, "totaltracks", "total_tracks")
        if total:
            tags["tracktotal"] = [total]
        else:
            _delete_vorbis_keys(tags, "tracktotal")
        return

    tags = _id3_tags(audio)
    if tags is None:
        return
    from mutagen.id3 import TRCK, TXXX

    tags.delall("TRCK")
    tags.add(TRCK(encoding=3, text=[number]))
    _delete_txxx(tags, "TRACKTOTAL", "TOTALTRACKS")
    if total:
        tags.add(TXXX(encoding=3, desc="TRACKTOTAL", text=[total]))
