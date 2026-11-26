"""Early cover-art lookup for Soulseek downloads.

Soulseek search results carry no images, so the GUI looks up a cover in the
background while the transfer is running.  This is intentionally lightweight:
only artwork is fetched (no lyrics, genre, etc.) and the result is cached by
the controller per album.
"""
from __future__ import annotations

from typing import Optional

from utils.metadata_enricher_utils import (
    _pick_best_release,
    fetch_cover_art,
    fetch_cover_art_itunes,
    search_cover_art_itunes,
    search_musicbrainz,
)


def _clean(value) -> str:
    return str(value or "").strip()


def find_cover(artist: str, album: str, title: str) -> Optional[bytes]:
    """Return cover-art bytes for a track, or None."""
    artist = _clean(artist)
    album = _clean(album)
    title = _clean(title)
    if not (artist or album or title):
        return None

    label = f"{artist} - {title or album}".strip(" -")
    print(f"[soulseek] Looking up cover for: {label}")

    try:
        cover = fetch_cover_art_itunes(artist, album, title)
        if cover:
            print("[soulseek] Cover found on iTunes")
            return cover
    except Exception as exc:
        print(f"[soulseek] iTunes cover lookup failed: {exc}")

    # Loose iTunes fallback when the strict artist/album match failed.
    try:
        for candidate in search_cover_art_itunes(
            artist=artist, album=album, title=title, limit=3
        ):
            data = candidate.get("artwork_data")
            if data:
                print("[soulseek] Cover found on iTunes (search fallback)")
                return data
    except Exception as exc:
        print(f"[soulseek] iTunes cover search failed: {exc}")

    if album and (artist or title):
        try:
            recording = search_musicbrainz(artist, title, album)
            if recording:
                release = _pick_best_release(recording, album)
                if release:
                    release_group = release.get("release-group", {}) or {}
                    cover = fetch_cover_art(
                        release.get("id", ""),
                        release_group_id=release_group.get("id", ""),
                    )
                    if cover:
                        print("[soulseek] Cover found on Cover Art Archive")
                        return cover
        except Exception as exc:
            print(f"[soulseek] Cover Art Archive lookup failed: {exc}")

    print("[soulseek] No cover found")
    return None
