import os
import re
from typing import Optional, List, Tuple

from PySide6.QtGui import QPixmap

from utils.i18n_utils import t
from views.common.pixmap_utils import qpixmap_from_data

from .constants import _TAG_LABELS, _FIELD_KEYS


def _fixed_field_value(meta_dict, field):
    """Return the first non-empty value for a fixed metadata field."""
    for candidate in _FIELD_KEYS.get(field, ()):
        value = meta_dict.get(candidate)
        if value:
            return value
    return ""


def _tag_label(key: str) -> str:
    """Return a translated label for *key*, falling back to the raw key."""
    name = _TAG_LABELS.get(key, key)
    return t(name) if name != key else key


def _load_audio(filepath):
    """Return a mutagen audio object for *filepath*, or None."""
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == '.mp3':
            from mutagen.mp3 import MP3
            return MP3(filepath)
        elif ext in ('.mp4', '.m4a'):
            from mutagen.mp4 import MP4
            return MP4(filepath)
        elif ext == '.opus':
            from mutagen.oggopus import OggOpus
            return OggOpus(filepath)
        elif ext == '.flac':
            from mutagen.flac import FLAC
            return FLAC(filepath)
    except Exception:
        pass
    return None


def _is_vorbis_comments(audio):
    """Return True if *audio* uses Vorbis-style comment tags (Opus, FLAC)."""
    try:
        from mutagen.oggopus import OggOpus
        from mutagen.flac import FLAC
        return isinstance(audio, (OggOpus, FLAC))
    except Exception:
        return False


def _extract_title_artist(filepath):
    """Extract (title, artist) from an audio/video file using mutagen."""
    from mutagen.mp4 import MP4
    audio = _load_audio(filepath)
    if audio is None or audio.tags is None:
        return "", ""
    artist = ""
    title = ""
    tags = audio.tags
    try:
        if _is_vorbis_comments(audio):
            artist = "; ".join(tags.get('artist', []) or [])
            title = "; ".join(tags.get('title', []) or [])
        elif isinstance(audio, MP4):
            artist = tags.get('\xa9ART', [None])[0] or ""
            title = tags.get('\xa9nam', [None])[0] or ""
        else:  # MP3
            artist = "; ".join(tags.get('TPE1') or [])
            title = "; ".join(tags.get('TIT2') or [])
    except Exception:
        pass
    return artist.strip(), title.strip()


def _extract_template_info(filepath):
    """Extract metadata needed for folder-structure templates.

    Returns a dict with keys: artist, title, album, tracknumber, genre, year.
    Missing values fallback to sensible defaults (same as download tab).
    """
    from mutagen.mp4 import MP4
    info = {
        "artist": "", "title": "", "album": "", "tracknumber": "",
        "tracknumber_02": "", "genre": "", "year": "",
    }
    audio = _load_audio(filepath)
    if audio is None or audio.tags is None:
        pass
    else:
        tags = audio.tags
        try:
            if _is_vorbis_comments(audio):
                info["artist"] = "; ".join(tags.get('artist', []) or []).strip()
                info["title"] = "; ".join(tags.get('title', []) or []).strip()
                info["album"] = "; ".join(tags.get('album', []) or []).strip()
                info["tracknumber"] = "; ".join(tags.get('tracknumber', []) or []).strip()
                info["genre"] = "; ".join(tags.get('genre', []) or []).strip()
                info["year"] = "; ".join(
                    (tags.get('date') or tags.get('year') or [])
                ).strip()
            elif isinstance(audio, MP4):
                info["artist"] = (tags.get('\xa9ART', [None])[0] or "").strip()
                info["title"] = (tags.get('\xa9nam', [None])[0] or "").strip()
                info["album"] = (tags.get('\xa9alb', [None])[0] or "").strip()
                info["genre"] = (tags.get('\xa9gen', [None])[0] or "").strip()
                info["year"] = (tags.get('\xa9day', [None])[0] or "").strip()
                trkn = tags.get('trkn')
                if trkn and trkn[0]:
                    info["tracknumber"] = str(trkn[0][0])
            else:  # MP3
                info["artist"] = "; ".join(tags.get('TPE1') or []).strip()
                info["title"] = "; ".join(tags.get('TIT2') or []).strip()
                info["album"] = "; ".join(tags.get('TALB') or []).strip()
                genre_frame = tags.get('TCON')
                if genre_frame:
                    info["genre"] = (
                        "; ".join(str(v) for v in genre_frame.text)
                        if hasattr(genre_frame, 'text') else str(genre_frame)
                    ).strip()
                year_frame = tags.get('TDRC') or tags.get('TYER')
                if year_frame:
                    info["year"] = (
                        "; ".join(str(v) for v in year_frame.text)
                        if hasattr(year_frame, 'text') else str(year_frame)
                    ).strip()
                trck = tags.get('TRCK')
                if trck:
                    info["tracknumber"] = str(trck).split('/')[0].strip()
        except Exception:
            pass
    year_match = re.search(r'\d{4}', info["year"])
    if year_match:
        info["year"] = year_match.group(0)
    # Fallbacks matching the download tab logic
    if not info["artist"]:
        info["artist"] = "Unknown Artist"
    if not info["album"]:
        info["album"] = "Unknown Album"
    if not info["title"]:
        info["title"] = os.path.splitext(os.path.basename(filepath))[0]
    if not info["tracknumber"]:
        info["tracknumber"] = "0"
    from utils.track_number_utils import format_track_number
    info["tracknumber_02"] = format_track_number(info["tracknumber"], 2)
    return info


def _check_lyrics(filepath):
    """Check for lyrics: sidecar .lrc/.txt files or embedded metadata.
    Returns (display_text, type_key) where type_key is 'lrc'|'txt'|''.
    """
    base = os.path.splitext(filepath)[0]
    if os.path.exists(base + '.lrc'):
        return 'LRC', 'lrc'
    if os.path.exists(base + '.txt'):
        return 'Txt', 'txt'

    audio = _load_audio(filepath)
    if audio is None or audio.tags is None:
        return t("table.none"), ''
    try:
        from mutagen.mp4 import MP4
        text = None
        if _is_vorbis_comments(audio):
            val = audio.tags.get('lyrics')
            text = val[0] if val else None
        elif isinstance(audio, MP4):
            val = audio.tags.get('\xa9lyr')
            text = val[0] if val else None
        else:
            for tag in audio.tags.values():
                if tag.FrameID == 'USLT':
                    text = str(tag)
                    break
        if text:
            if re.search(r'^\[\d{2}:\d{2}[.:]\d{2}\]', text, re.MULTILINE):
                return 'LRC', 'lrc'
            return 'Txt', 'txt'
    except Exception:
        pass
    return t("table.none"), ''


def _extract_scan_metadata(filepath):
    """Extract all metadata needed by the file scanner in a single file open.
    Returns (artist, title, album, genre, year, tracknumber, lyrics, lyr_type).
    """
    from mutagen.mp4 import MP4

    artist = ""
    title = ""
    album = ""
    genre = ""
    year = ""
    tracknumber = ""
    lyrics = t("table.none")
    lyr_type = ""

    # --- sidecar lyrics (no mutagen needed) ---
    base = os.path.splitext(filepath)[0]
    if os.path.exists(base + '.lrc'):
        lyrics, lyr_type = 'LRC', 'lrc'
    elif os.path.exists(base + '.txt'):
        lyrics, lyr_type = 'Txt', 'txt'

    audio = _load_audio(filepath)
    if audio is not None and audio.tags is not None:
        tags = audio.tags
        try:
            if _is_vorbis_comments(audio):
                artist = "; ".join(tags.get('artist', []) or []).strip()
                title = "; ".join(tags.get('title', []) or []).strip()
                album = "; ".join(tags.get('album', []) or []).strip()
                genre = "; ".join(tags.get('genre', []) or []).strip()
                raw_year = "; ".join(tags.get('date', []) or []).strip()
                year = raw_year[:4] if raw_year and raw_year[:4].isdigit() else raw_year
                tracknumber = "; ".join(tags.get('tracknumber', []) or []).strip()
                # embedded lyrics
                if not lyr_type:
                    val = tags.get('lyrics')
                    text = val[0] if val else None
                    if text:
                        lyrics, lyr_type = ('LRC', 'lrc') if re.search(r'^\[\d{2}:\d{2}[.:]\d{2}\]', text, re.MULTILINE) else ('Txt', 'txt')
            elif isinstance(audio, MP4):
                artist = (tags.get('\xa9ART', [None])[0] or "").strip()
                title = (tags.get('\xa9nam', [None])[0] or "").strip()
                album = (tags.get('\xa9alb', [None])[0] or "").strip()
                genre = (tags.get('\xa9gen', [None])[0] or "").strip()
                raw_year = (tags.get('\xa9day', [None])[0] or "").strip()
                year = raw_year[:4] if raw_year and raw_year[:4].isdigit() else raw_year
                trkn = tags.get('trkn')
                if trkn and trkn[0]:
                    tracknumber = str(trkn[0][0])
                # embedded lyrics
                if not lyr_type:
                    val = tags.get('\xa9lyr')
                    text = val[0] if val else None
                    if text:
                        lyrics, lyr_type = ('LRC', 'lrc') if re.search(r'^\[\d{2}:\d{2}[.:]\d{2}\]', text, re.MULTILINE) else ('Txt', 'txt')
            else:  # MP3
                def _text(frame):
                    return "; ".join(str(v) for v in frame.text) if hasattr(frame, 'text') else str(frame)

                artist_frame = tags.get('TPE1')
                artist = _text(artist_frame).strip() if artist_frame else ""
                title_frame = tags.get('TIT2')
                title = _text(title_frame).strip() if title_frame else ""
                album_frame = tags.get('TALB')
                album = _text(album_frame).strip() if album_frame else ""
                genre_frame = tags.get('TCON')
                genre = _text(genre_frame).strip() if genre_frame else ""
                year_frame = tags.get('TDRC') or tags.get('TYER')
                if year_frame:
                    raw = _text(year_frame).strip()
                    year = raw[:4] if raw and raw[:4].isdigit() else raw
                trck_frame = tags.get('TRCK')
                tracknumber = _text(trck_frame).strip() if trck_frame else ""
                # embedded lyrics
                if not lyr_type:
                    for tag in tags.values():
                        if tag.FrameID == 'USLT':
                            text = str(tag)
                            lyrics, lyr_type = ('LRC', 'lrc') if re.search(r'^\[\d{2}:\d{2}[.:]\d{2}\]', text, re.MULTILINE) else ('Txt', 'txt')
                            break
        except Exception:
            pass

    return artist, title, album, genre, year, tracknumber, lyrics, lyr_type
    try:
        from mutagen.mp4 import MP4
        from mutagen.oggopus import OggOpus
        text = None
        if isinstance(audio, OggOpus):
            val = audio.tags.get('lyrics')
            text = val[0] if val else None
        elif isinstance(audio, MP4):
            val = audio.tags.get('\xa9lyr')
            text = val[0] if val else None
        else:
            for tag in audio.tags.values():
                if tag.FrameID == 'USLT':
                    text = str(tag)
                    break
        if text:
            # Detect LRC: lines starting with [mm:ss.xx]
            if re.search(r'^\[\d{2}:\d{2}[.:]\d{2}\]', text, re.MULTILINE):
                return 'LRC', 'lrc'
            return 'Txt', 'txt'
    except Exception:
        pass
    return t("table.none"), ''


def _extract_artwork_data(audio) -> Optional[bytes]:
    """Extract raw embedded cover art bytes from a mutagen audio object."""
    try:
        from mutagen.mp4 import MP4
        from mutagen.oggopus import OggOpus
        from mutagen.flac import FLAC

        if isinstance(audio, OggOpus):
            pics = audio.tags.get('metadata_block_picture', []) if audio.tags else []
            if pics:
                import base64
                from mutagen.flac import Picture
                try:
                    pic = Picture(base64.b64decode(pics[0]))
                    return bytes(pic.data)
                except Exception:
                    pass
            return None

        elif isinstance(audio, FLAC):
            pics = getattr(audio, 'pictures', []) or []
            if pics:
                return bytes(pics[0].data)
            return None

        elif isinstance(audio, MP4):
            covr = audio.tags.get('covr', []) if audio.tags else []
            if covr:
                return bytes(covr[0])
            return None

        else:
            if audio.tags is None:
                return None
            for tag in audio.tags.values():
                if tag.FrameID == 'APIC':
                    return bytes(tag.data)
    except Exception:
        pass
    return None


def _extract_artwork(audio) -> Optional[QPixmap]:
    """Extract embedded cover art from a mutagen audio object."""
    data = _extract_artwork_data(audio)
    if not data:
        return None
    return qpixmap_from_data(data)


def _extract_track_total(audio) -> str:
    """Return the total number of album tracks, when available."""
    if audio is None or audio.tags is None:
        return ""
    try:
        from utils.track_number_utils import read_track_number
        _number, total = read_track_number(audio)
        return total or ""
    except Exception:
        return ""


def _extract_all_metadata(audio) -> List[Tuple[str, str]]:
    """Return a list of (key, value) pairs for all tags in *audio*."""
    rows = []
    if audio is None or audio.tags is None:
        return rows
    try:
        from mutagen.mp4 import MP4

        if _is_vorbis_comments(audio):
            for key, values in (audio.tags or {}).items():
                if key.startswith('metadata_block_picture') or key in ('cover', 'lyrics'):
                    continue
                rows.append((key, "; ".join(values)))
            rows.sort(key=lambda r: r[0])
        elif isinstance(audio, MP4):
            for key in sorted(audio.tags.keys()):
                if key in ('covr', '\xa9lyr'):
                    continue
                values = audio.tags.get(key) or []
                if key == 'trkn' and values and values[0]:
                    pair = values[0]
                    if len(pair) > 1 and pair[1]:
                        rows.append((key, f"{pair[0]}/{pair[1]}"))
                    else:
                        rows.append((key, str(pair[0])))
                else:
                    rows.append((key, "; ".join(str(v) for v in values)))
        else:  # MP3 ID3
            for tag in sorted(audio.tags.values(), key=lambda t: t.FrameID):
                if tag.FrameID in ('APIC', 'USLT'):
                    continue
                rows.append((tag.FrameID, "; ".join(str(v) for v in tag.text) if hasattr(tag, 'text') else str(tag)))
    except Exception:
        pass
    track_total = _extract_track_total(audio)
    if track_total:
        rows.append(('_tracktotal', track_total))
    return rows


def _extract_lyrics_text(audio) -> Optional[str]:
    """Return the full embedded lyrics text, or None."""
    if audio is None or audio.tags is None:
        return None
    try:
        from mutagen.mp4 import MP4
        if _is_vorbis_comments(audio):
            val = audio.tags.get('lyrics')
            return val[0] if val else None
        elif isinstance(audio, MP4):
            val = audio.tags.get('\xa9lyr')
            return val[0] if val else None
        else:
            for tag in audio.tags.values():
                if tag.FrameID == 'USLT':
                    return str(tag)
    except Exception:
        pass
    return None


def _remove_artwork(filepath: str) -> bool:
    """Remove embedded cover art from *filepath*."""
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == '.mp3':
            from mutagen.id3 import ID3
            try:
                audio = ID3(filepath)
            except Exception:
                audio = ID3()
            audio.delall("APIC")
            audio.save(filepath)
            return True
        elif ext in ('.mp4', '.m4a'):
            from mutagen.mp4 import MP4
            audio = MP4(filepath)
            if audio.tags is not None and 'covr' in audio.tags:
                del audio.tags['covr']
            audio.save()
            return True
        elif ext == '.opus':
            from mutagen.oggopus import OggOpus
            audio = OggOpus(filepath)
            if 'metadata_block_picture' in audio:
                del audio['metadata_block_picture']
            audio.save()
            return True
        elif ext == '.flac':
            from mutagen.flac import FLAC
            audio = FLAC(filepath)
            audio.clear_pictures()
            audio.save()
            return True
    except Exception as e:
        print(f"[remove_artwork] Failed to remove cover: {e}")
    return False


def _embed_artwork(filepath: str, image_data: bytes, mime: str = "image/jpeg", audio_obj=None) -> bool:
    """Embed *image_data* as front cover into *filepath*.

    If *audio_obj* is provided it will be mutated in-place instead of reloading
    the file from disk (prevents overwriting text tags that were just edited).

    Returns True on success, False on failure.
    """
    ext = os.path.splitext(filepath)[1].lower()
    try:
        if ext == '.mp3':
            from mutagen.id3 import APIC
            if audio_obj is not None and audio_obj.tags is not None:
                audio_obj.tags.delall("APIC")
                audio_obj.tags["APIC"] = APIC(
                    encoding=0, mime=mime, type=3, desc="Cover", data=image_data
                )
                return True
            from mutagen.id3 import ID3
            try:
                audio = ID3(filepath)
            except Exception:
                audio = ID3()
            audio.delall("APIC")
            audio["APIC"] = APIC(
                encoding=0, mime=mime, type=3, desc="Cover", data=image_data
            )
            audio.save(filepath)
            return True

        elif ext in ('.mp4', '.m4a'):
            if audio_obj is not None and audio_obj.tags is not None:
                audio_obj.tags['covr'] = [image_data]
                return True
            from mutagen.mp4 import MP4
            audio = MP4(filepath)
            audio.tags['covr'] = [image_data]
            audio.save()
            return True

        elif ext == '.opus':
            import base64
            from mutagen.flac import Picture
            if audio_obj is not None:
                pic = Picture()
                pic.type = 3
                pic.mime = mime
                pic.desc = "Cover"
                pic.data = image_data
                audio_obj['metadata_block_picture'] = [
                    base64.b64encode(pic.write()).decode('ascii')
                ]
                return True
            from mutagen import File as MutagenFile
            audio = MutagenFile(filepath)
            if audio is None:
                return False
            pic = Picture()
            pic.type = 3
            pic.mime = mime
            pic.desc = "Cover"
            pic.data = image_data
            audio['metadata_block_picture'] = [
                base64.b64encode(pic.write()).decode('ascii')
            ]
            audio.save()
            return True

        elif ext == '.flac':
            from mutagen.flac import Picture
            if audio_obj is not None:
                audio_obj.clear_pictures()
                pic = Picture()
                pic.type = 3
                pic.mime = mime
                pic.desc = "Cover"
                pic.data = image_data
                audio_obj.add_picture(pic)
                return True
            from mutagen.flac import FLAC
            audio = FLAC(filepath)
            audio.clear_pictures()
            pic = Picture()
            pic.type = 3
            pic.mime = mime
            pic.desc = "Cover"
            pic.data = image_data
            audio.add_picture(pic)
            audio.save()
            return True
    except Exception as e:
        print(f"[embed_artwork] Failed to embed cover: {e}")
    return False
