"""Source-agnostic post-processing pipeline.

Every download source (yt-dlp, Soulseek, …) hands a local file plus a
normalised ``info`` dict to :func:`finalize_media`, which then performs the
same work regardless of where the bytes came from:

* optional conversion/remux (MP3, Opus) or preservation of the source format
* tag writing (ID3, Vorbis comments, MP4 atoms)
* HD cover art + lyrics enrichment
* normalization (loudnorm)
* template-based renaming
* per-track summary for the progress tables

``info`` uses the same keys as yt-dlp's ``info_dict`` so existing code paths
keep working: ``title``, ``track``, ``artists``/``artist``/``uploader``,
``album``, ``release_year``, ``upload_date``, ``thumbnail``, ``duration``,
``genre``, ``playlist_index`` and ``filepath``.
"""
from __future__ import annotations

import os
import re
import shutil
import unicodedata
from typing import Any, Dict, Optional

from mutagen.id3 import ID3, APIC, TCON, TDRC, TIT2, TPE1, TALB

from models import DownloadConfig
from utils import crop_album_cover, enrich_metadata, apply_enriched_metadata_mp3, apply_enriched_metadata_opus
from utils import track_number_utils
from utils.ffmpeg_utils import (
    analyze_loudness,
    convert_to_mp3,
    normalize_audio,
    probe_audio_bitrate,
    probe_audio_codec,
    probe_duration,
    remux_to_opus,
)


_TITLE_NOISE_RE = re.compile(
    r'\s*[\(\[]'
    r'(official\s*(music\s*)?video|official\s*audio|official\s*lyric\s*video'
    r'|lyrics?|lyric\s*video|audio|visualizer|hd|hq|4k'
    r'|clip\s*officiel|video\s*oficial|videoclip'
    r'|mv|m/v|music\s*video|live)'
    r'[\)\]]',
    re.IGNORECASE,
)

# Generic YouTube categories that are not real music genres.
_GENERIC_CATEGORIES = {
    "music", "entertainment", "people & blogs", "education", "gaming",
    "comedy", "film & animation", "science & technology", "news & politics",
    "sports", "howto & style", "travel & events", "autos & vehicles",
    "pets & animals", "nonprofits & activism",
}

_TEMPLATE_VAR_RE = re.compile(r'\{(\w+)\}')
_DATE_TOKENS = ('Y', 'y', 'm', 'd', 'H', 'M', 'S', 'B', 'b')
_FILENAME_ILLEGAL_RE = re.compile(r'[!?:#%&{}<>|*$@~/\\]')


def clean_title(title: str) -> str:
    """Strip noise like ``(Official Video)``, ``[Lyrics]`` from a title."""
    cleaned = _TITLE_NOISE_RE.sub('', title or '').strip()
    cleaned = re.sub(r'[\s\-]+$', '', cleaned)
    return cleaned if cleaned else (title or '')


def _get_artist(info: Dict) -> str:
    artists = info.get('artists')
    if artists:
        try:
            return str(artists[0])
        except (KeyError, IndexError, TypeError):
            pass
    artist = info.get('artist') or info.get('uploader') or ''
    return artist.replace(' - Topic', '')


def _get_title(info: Dict) -> str:
    track = info.get('track')
    if track:
        return str(track)
    title = clean_title(info.get('title', ''))
    artist = _get_artist(info)
    if artist and title:
        for separator in (" - ", " – ", " — "):
            prefix = artist + separator
            if title.lower().startswith(prefix.lower()):
                return title[len(prefix):].strip() or title
    return title


# ----------------------------------------------------------------------
# Source tag reading
# ----------------------------------------------------------------------

def _load_audio(path: str):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == '.mp3':
            from mutagen.mp3 import MP3 as _MP3
            return _MP3(path)
        if ext in ('.m4a', '.mp4'):
            from mutagen.mp4 import MP4
            return MP4(path)
        if ext == '.opus':
            from mutagen.oggopus import OggOpus
            return OggOpus(path)
        if ext == '.ogg':
            from mutagen.oggvorbis import OggVorbis
            return OggVorbis(path)
        if ext == '.flac':
            from mutagen.flac import FLAC
            return FLAC(path)
    except Exception as exc:
        print(f"Warning: could not read tags from {path}: {exc}")
    return None


def _first(value: Any) -> str:
    # ID3 frames expose their values through ``.text``.
    value = getattr(value, 'text', value)
    if isinstance(value, (list, tuple)):
        return str(value[0]) if value else ''
    return str(value) if value is not None else ''


def read_embedded_cover(path: str):
    """Return ``(data, mime)`` for the first embedded cover, or None."""
    audio = _load_audio(path)
    if audio is None:
        return None
    try:
        from mutagen.mp4 import MP4
        from mutagen.flac import FLAC

        if isinstance(audio, FLAC) and audio.pictures:
            picture = audio.pictures[0]
            return picture.data, picture.mime or 'image/jpeg'
        tags = getattr(audio, 'tags', None) or {}
        if isinstance(audio, MP4):
            covers = tags.get('covr')
            if covers:
                return bytes(covers[0]), 'image/jpeg'
        apic = tags.get('APIC:')
        if apic is None:
            apics = tags.getall('APIC') if hasattr(tags, 'getall') else []
            apic = apics[0] if apics else None
        if apic is not None:
            return apic.data, apic.mime or 'image/jpeg'
        # Opus/Vorbis: METADATA_BLOCK_PICTURE
        from mutagen.flac import Picture
        import base64
        blocks = tags.get('metadata_block_picture')
        if blocks:
            picture = Picture(base64.b64decode(blocks[0]))
            return picture.data, picture.mime or 'image/jpeg'
    except Exception:
        pass
    return None


def read_source_tags(path: str) -> Dict[str, Any]:
    """Return a normalised snapshot of the tags already present in a file."""
    tags: Dict[str, Any] = {
        'artist': '', 'title': '', 'album': '', 'album_artist': '',
        'date': '', 'genre': '', 'track_number': None, 'total_tracks': None,
        'has_cover': False, 'has_lyrics': False,
    }
    audio = _load_audio(path)
    if audio is None:
        return tags

    number, total = track_number_utils.read_track_number(audio)
    tags['track_number'] = number
    tags['total_tracks'] = total

    try:
        from mutagen.mp4 import MP4
        from mutagen.flac import FLAC
        from mutagen.oggopus import OggOpus
        from mutagen.oggvorbis import OggVorbis

        raw = getattr(audio, 'tags', None)
        if isinstance(audio, (FLAC, OggOpus, OggVorbis)):
            tags['artist'] = _first((raw or {}).get('artist'))
            tags['title'] = _first((raw or {}).get('title'))
            tags['album'] = _first((raw or {}).get('album'))
            tags['album_artist'] = _first((raw or {}).get('albumartist'))
            tags['date'] = _first((raw or {}).get('date'))
            tags['genre'] = _first((raw or {}).get('genre'))
            tags['has_cover'] = bool((raw or {}).get('metadata_block_picture')) or bool(getattr(audio, 'pictures', None))
            tags['has_lyrics'] = bool((raw or {}).get('lyrics') or (raw or {}).get('unsyncedlyrics'))
        elif isinstance(audio, MP4):
            tags['artist'] = _first((raw or {}).get('\xa9ART'))
            tags['title'] = _first((raw or {}).get('\xa9nam'))
            tags['album'] = _first((raw or {}).get('\xa9alb'))
            tags['album_artist'] = _first((raw or {}).get('aART'))
            tags['date'] = _first((raw or {}).get('\xa9day'))
            tags['genre'] = _first((raw or {}).get('\xa9gen'))
            tags['has_cover'] = bool((raw or {}).get('covr'))
            tags['has_lyrics'] = bool((raw or {}).get('\xa9lyr'))
        else:  # ID3
            tag_map = raw or {}
            tags['artist'] = _first(tag_map.get('TPE1'))
            tags['title'] = _first(tag_map.get('TIT2'))
            tags['album'] = _first(tag_map.get('TALB'))
            tags['album_artist'] = _first(tag_map.get('TPE2'))
            tags['date'] = _first(tag_map.get('TDRC')) or _first(tag_map.get('TDRL'))
            tags['genre'] = _first(tag_map.get('TCON'))
            try:
                apics = tag_map.getall('APIC')
            except Exception:
                apics = []
            try:
                lyrics_frames = tag_map.getall('USLT')
            except Exception:
                lyrics_frames = []
            tags['has_cover'] = bool(apics)
            tags['has_lyrics'] = bool(lyrics_frames or tag_map.get('SYLT'))
    except Exception as exc:
        print(f"Warning: could not parse tags from {path}: {exc}")

    return tags


def _apply_source_tags_to_info(info: Dict, source_tags: Dict[str, Any],
                               prefer_source_tags: bool = False) -> Dict:
    """Fill gaps in *info* using the tags already embedded in the file.

    With ``prefer_source_tags`` the embedded values override the metadata
    guessed from the filename / search result, which is what Soulseek wants
    when preserving the original file tags across a conversion.
    """
    info = dict(info)
    if source_tags.get('artist') and (prefer_source_tags or not _get_artist(info)):
        info['artist'] = source_tags['artist']
        info['artists'] = [source_tags['artist']]
    if source_tags.get('title') and (prefer_source_tags or not info.get('track')):
        info['track'] = source_tags['title']
    if source_tags.get('album') and (prefer_source_tags or not info.get('album')):
        info['album'] = source_tags['album']
    date = str(source_tags.get('date') or '')
    if (len(date) >= 4 and date[:4].isdigit()
            and (prefer_source_tags or not info.get('release_year'))):
        info['release_year'] = date[:4]
    if source_tags.get('genre') and (prefer_source_tags or not info.get('genre')):
        info['genre'] = source_tags['genre']
    if source_tags.get('track_number') and (
        prefer_source_tags or not info.get('tracknumber')
    ):
        info['tracknumber'] = source_tags['track_number']
    if source_tags.get('total_tracks') and (
        prefer_source_tags or not info.get('track_total')
    ):
        info['track_total'] = source_tags['total_tracks']
    return info


# ----------------------------------------------------------------------
# Tag writing
# ----------------------------------------------------------------------

def _track_values(info: Dict, source_tags: Dict[str, Any], preserve: bool):
    """Choose track number/total, preferring embedded tags when preserving."""
    if preserve and source_tags.get('track_number'):
        number = source_tags.get('track_number')
        total = source_tags.get('total_tracks') or info.get('track_total')
    else:
        number = info.get('tracknumber') or source_tags.get('track_number')
        total = info.get('track_total') or source_tags.get('total_tracks')
    return number, total


def _write_vorbis_tags(audio, info: Dict, artist: str, source_tags: Dict[str, Any],
                       preserve: bool) -> None:
    def set_tag(key: str, value: Optional[str], existing: str = ''):
        if not value:
            return
        if preserve and existing:
            return
        audio[key] = [str(value)]

    set_tag('artist', artist, source_tags.get('artist', ''))
    set_tag('title', _get_title(info), source_tags.get('title', ''))
    set_tag('album', info.get('album'), source_tags.get('album', ''))

    release_year = info.get('release_year')
    upload_date = info.get('upload_date')
    date_value = str(release_year) if release_year else (
        str(upload_date)[:4] if upload_date else ''
    )
    set_tag('date', date_value, source_tags.get('date', ''))

    genre = info.get('genre')
    if genre and str(genre).lower() not in _GENERIC_CATEGORIES:
        set_tag('genre', genre, source_tags.get('genre', ''))

    number, total = _track_values(info, source_tags, preserve)
    if number:
        track_number_utils.set_track_number(audio, number, total)


def _write_mp3_tags(audio: ID3, info: Dict, artist: str,
                    source_tags: Dict[str, Any], preserve: bool) -> None:
    def set_frame(frame_id: str, frame, existing: str = ''):
        if preserve and existing:
            return
        audio.delall(frame_id)
        audio[frame_id] = frame

    set_frame('TPE1', TPE1(encoding=3, text=[artist]), source_tags.get('artist', ''))
    set_frame('TIT2', TIT2(encoding=3, text=[_get_title(info)]), source_tags.get('title', ''))
    if info.get('album'):
        set_frame('TALB', TALB(encoding=3, text=[info['album']]), source_tags.get('album', ''))

    year = info.get('release_year') or (str(info.get('upload_date', ''))[:4] or '')
    if year:
        set_frame('TDRC', TDRC(encoding=3, text=[str(year)]), source_tags.get('date', ''))
    else:
        # Keep an existing year, but trim a full upload date to YYYY.
        existing = audio.get('TDRC')
        if existing and not preserve:
            text = str(existing)
            if len(text) > 4 and text[:4].isdigit():
                audio.delall('TDRC')
                audio['TDRC'] = TDRC(encoding=3, text=[text[:4]])

    genre = info.get('genre')
    if genre and str(genre).lower() not in _GENERIC_CATEGORIES:
        set_frame('TCON', TCON(encoding=3, text=[genre]), source_tags.get('genre', ''))
    elif not preserve:
        existing = audio.get('TCON')
        if existing is not None and _first(existing).strip().lower() in _GENERIC_CATEGORIES:
            audio.delall('TCON')

    number, total = _track_values(info, source_tags, preserve)
    if number:
        track_number_utils.set_track_number(audio, number, total)


def _write_mp4_tags(audio, info: Dict, artist: str,
                    source_tags: Dict[str, Any], preserve: bool) -> None:
    def set_tag(key: str, value, existing: str = ''):
        if not value:
            return
        if preserve and existing:
            return
        audio.tags[key] = [value]

    set_tag('\xa9ART', artist, source_tags.get('artist', ''))
    set_tag('\xa9nam', _get_title(info), source_tags.get('title', ''))
    set_tag('\xa9alb', info.get('album'), source_tags.get('album', ''))

    year = info.get('release_year') or (str(info.get('upload_date', ''))[:4] or '')
    if year:
        set_tag('\xa9day', str(year), source_tags.get('date', ''))
    genre = info.get('genre')
    if genre and str(genre).lower() not in _GENERIC_CATEGORIES:
        set_tag('\xa9gen', genre, source_tags.get('genre', ''))

    number, total = _track_values(info, source_tags, preserve)
    if number and str(number).isdigit():
        track_number_utils.set_track_number(audio, number, total)


def write_tags(file_path: str, info: Dict, artist: str,
               source_tags: Dict[str, Any], preserve: bool) -> None:
    """Write the basic (non-enriched) tags for any supported container."""
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == '.mp3':
            try:
                audio = ID3(file_path)
            except Exception:
                audio = ID3()
                audio.save(file_path)
            _write_mp3_tags(audio, info, artist, source_tags, preserve)
            audio.save(file_path)
            return

        audio = _load_audio(file_path)
        if audio is None:
            return

        from mutagen.mp4 import MP4
        if isinstance(audio, MP4):
            if audio.tags is None:
                audio.add_tags()
            _write_mp4_tags(audio, info, artist, source_tags, preserve)
        else:
            _write_vorbis_tags(audio, info, artist, source_tags, preserve)
        audio.save()
    except Exception as exc:
        print(f"Warning: could not write tags to {file_path}: {exc}")


# ----------------------------------------------------------------------
# Conversion
# ----------------------------------------------------------------------

def _normalize_in_place(file_path: str, config: DownloadConfig,
                        bitrate_kbps: Optional[int] = None) -> bool:
    """Apply loudnorm to an already-correctly-formatted file."""
    if not config.normalize_volume:
        return True
    base, ext = os.path.splitext(file_path)
    tmp_path = f"{base}.norm{ext}"
    ok = normalize_audio(file_path, tmp_path, config.normalize_target,
                         bitrate_kbps=bitrate_kbps)
    if ok:
        os.replace(tmp_path, file_path)
    else:
        _remove(tmp_path)
    return ok


def _convert_if_needed(file_path: str, config: DownloadConfig) -> Optional[str]:
    """Convert/remux to the target format, or keep the source untouched."""
    target = (config.file_format or '').lower()
    ext = os.path.splitext(file_path)[1].lower()

    if target in ('', 'original', 'flac', 'm4a', 'best'):
        if config.normalize_volume and not _normalize_in_place(file_path, config):
            print(f"Warning: normalization failed for {file_path}; keeping original audio")
        return file_path

    source_bitrate = probe_audio_bitrate(file_path)

    if target == 'opus':
        source_codec = probe_audio_codec(file_path)
        if ext == '.opus' and source_codec in (None, 'opus'):
            target_bitrate = None
            if config.bitrate and str(config.bitrate).lower() != 'best':
                target_bitrate = int(config.bitrate)

            if config.normalize_volume:
                normalize_bitrate = target_bitrate
                if target_bitrate and source_bitrate:
                    normalize_bitrate = min(source_bitrate, target_bitrate)
                _normalize_in_place(file_path, config, normalize_bitrate)
                return file_path

            if target_bitrate and source_bitrate and source_bitrate > target_bitrate:
                tmp_path = os.path.splitext(file_path)[0] + '.cap.opus'
                if remux_to_opus(file_path, tmp_path,
                                 bitrate_kbps=target_bitrate,
                                 source_bitrate=source_bitrate,
                                 force_encode=True):
                    os.replace(tmp_path, file_path)
                else:
                    _remove(tmp_path)
            return file_path
        out_path = os.path.splitext(file_path)[0] + '.opus'

        force_encode = source_codec not in (None, 'opus')
        if source_codec is None and ext != '.webm':
            # Unknown codec and not the usual WebM/Opus container: re-encode.
            force_encode = True
        bitrate_kbps = None
        if config.bitrate and str(config.bitrate).lower() != 'best':
            target_bitrate = int(config.bitrate)
            if force_encode or (source_bitrate and source_bitrate > target_bitrate):
                bitrate_kbps = target_bitrate
        elif force_encode:
            # Lossless/MP3 sources cannot be copied into an Ogg Opus stream.
            bitrate_kbps = min(source_bitrate or 192, 256)
        elif config.normalize_volume and source_bitrate:
            bitrate_kbps = source_bitrate

        ok = remux_to_opus(
            file_path, out_path,
            bitrate_kbps=bitrate_kbps,
            normalize_target=config.normalize_target if config.normalize_volume else None,
            source_bitrate=source_bitrate,
            force_encode=force_encode,
        )
        if not ok:
            return None
        _remove(file_path)
        return out_path

    if target == 'mp3':
        if ext == '.mp3':
            target_bitrate = None
            if config.bitrate and str(config.bitrate).lower() != 'best':
                target_bitrate = int(config.bitrate)

            if config.normalize_volume:
                normalize_bitrate = target_bitrate
                if target_bitrate and source_bitrate:
                    normalize_bitrate = min(source_bitrate, target_bitrate)
                _normalize_in_place(file_path, config, normalize_bitrate)
                return file_path

            if target_bitrate and source_bitrate and source_bitrate > target_bitrate:
                tmp_path = os.path.splitext(file_path)[0] + '.cap.mp3'
                if convert_to_mp3(file_path, tmp_path,
                                  bitrate_kbps=target_bitrate,
                                  source_bitrate=source_bitrate):
                    os.replace(tmp_path, file_path)
                else:
                    _remove(tmp_path)
            return file_path
        out_path = os.path.splitext(file_path)[0] + '.mp3'
        effective_bitrate = None
        if config.bitrate and str(config.bitrate).lower() != 'best':
            target_bitrate = int(config.bitrate)
            if source_bitrate and source_bitrate < target_bitrate:
                effective_bitrate = source_bitrate
            else:
                effective_bitrate = target_bitrate

        ok = convert_to_mp3(
            file_path, out_path,
            bitrate_kbps=effective_bitrate,
            normalize_target=config.normalize_target if config.normalize_volume else None,
            source_bitrate=source_bitrate,
        )
        if not ok:
            return None
        _remove(file_path)
        return out_path

    return file_path


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


# ----------------------------------------------------------------------
# Template / renaming
# ----------------------------------------------------------------------

def resolve_template(template: str, info: dict) -> str:
    """Resolve a filename template using track metadata."""
    import datetime

    epoch = info.get('epoch')
    dt = None
    if epoch:
        try:
            dt = datetime.datetime.fromtimestamp(epoch)
        except (OSError, ValueError, TypeError):
            dt = None

    tokens = {token: '' for token in _DATE_TOKENS}
    if dt:
        for token in _DATE_TOKENS:
            try:
                tokens[token] = dt.strftime(f'%{token}')
            except (ValueError, OSError):
                tokens[token] = ''
    else:
        upload_date = str(info.get('upload_date', ''))
        if len(upload_date) == 8:
            tokens['Y'] = upload_date[:4]
            tokens['y'] = upload_date[2:4]
            tokens['m'] = upload_date[4:6]
            tokens['d'] = upload_date[6:8]

    artist = _get_artist(info)
    album = info.get('album') or 'Unknown Album'
    tracknumber = str(info.get('tracknumber') or info.get('playlist_index') or '1')

    def replace_var(match):
        name = match.group(1)
        if name in tokens:
            value = tokens[name]
        elif name == 'title':
            value = _get_title(info)
        elif name == 'artist':
            value = artist
        elif name == 'album':
            value = album
        elif name == 'tracknumber':
            value = tracknumber
        elif name == 'tracknumber_02':
            value = track_number_utils.format_track_number(tracknumber, 2)
        else:
            return match.group(0)
        return value.replace('/', '_').replace('\\', '_')

    return _TEMPLATE_VAR_RE.sub(replace_var, template)


def sanitize_path_component(component: str) -> str:
    """Strip characters that are illegal in file/directory names."""
    sanitized = _FILENAME_ILLEGAL_RE.sub('', component)
    value = sanitized.strip()
    if not value or value in ('.', '..'):
        return '_'
    while len(value.encode('utf-8')) > 200:
        value = value[:-1]
    return value


def rename_file(file_path: str, info: Dict, config: DownloadConfig) -> str:
    """Rename/move *file_path* according to the configured template."""
    artist = _get_artist(info)
    extension = os.path.splitext(file_path)[1].lstrip('.').lower()

    if config.output_template:
        raw_name = resolve_template(config.output_template, info)
    else:
        raw_name = f"{artist} - {_get_title(info)}"

    parts = [sanitize_path_component(part) for part in raw_name.split('/')]
    parts = [part for part in parts if part]
    if not parts:
        parts = [sanitize_path_component(f"{artist} - {_get_title(info)}")]

    relative_path = '/'.join(parts)
    new_path = os.path.join(config.output_directory, f"{relative_path}.{extension}")
    new_path = unicodedata.normalize('NFC', new_path)

    new_dir = os.path.dirname(new_path)
    if new_dir:
        try:
            os.makedirs(new_dir, exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {new_dir}: {exc}")

    if os.path.abspath(new_path) == os.path.abspath(file_path):
        return file_path

    try:
        # shutil.move handles cross-device moves (Soulseek staging → output).
        shutil.move(file_path, new_path)
        return new_path
    except Exception as exc:
        print(f"Warning: could not move file to {new_path}: {exc}")
        return file_path


# ----------------------------------------------------------------------
# Cover art
# ----------------------------------------------------------------------

def _crop_thumbnail(info: Dict, square: bool = True) -> Optional[bytes]:
    url = info.get('thumbnail') or ''
    if not url:
        return None
    try:
        return crop_album_cover(url, force_square=square)
    except Exception as exc:
        print(f"Warning: could not crop thumbnail: {exc}")
        return None


def _embed_mp3_cover(file_path: str, data: bytes, mime: str = 'image/jpeg') -> None:
    try:
        audio = ID3(file_path)
    except Exception:
        audio = ID3()
    audio.delall('APIC')
    audio['APIC'] = APIC(encoding=0, mime=mime, type=3, desc='Cover', data=data)
    audio.save(file_path)


def _embed_vorbis_cover(file_path: str, data: bytes, mime: str = 'image/jpeg') -> None:
    import base64
    from mutagen.flac import Picture

    audio = _load_audio(file_path)
    if audio is None:
        return
    picture = Picture()
    picture.type = 3
    picture.mime = mime
    picture.desc = 'Cover'
    picture.data = data
    audio['metadata_block_picture'] = [base64.b64encode(picture.write()).decode('ascii')]
    audio.save()


def _embed_mp4_cover(file_path: str, data: bytes) -> None:
    from mutagen.mp4 import MP4

    audio = MP4(file_path)
    if audio.tags is None:
        audio.add_tags()
    audio.tags['covr'] = [data]
    audio.save()


def embed_cover(file_path: str, data: bytes, mime: str = 'image/jpeg') -> None:
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == '.mp3':
            _embed_mp3_cover(file_path, data, mime)
        elif ext in ('.mp4', '.m4a'):
            _embed_mp4_cover(file_path, data)
        else:
            _embed_vorbis_cover(file_path, data, mime)
    except Exception as exc:
        print(f"Warning: could not embed cover in {file_path}: {exc}")


def _filter_existing_enrichment(enriched, source_tags: Dict[str, Any]) -> None:
    """Do not overwrite tags the source file already provides."""
    if source_tags.get('album'):
        enriched.album = None
    if source_tags.get('album_artist'):
        enriched.album_artist = None
    if source_tags.get('track_number'):
        enriched.track_number = None
        enriched.total_tracks = None
    if source_tags.get('date'):
        enriched.date = None
        enriched.full_date = None
    if source_tags.get('genre'):
        enriched.genre = None


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------

def finalize_media(file_path: str, info: Dict, config: DownloadConfig, *,
                   on_track_summary=None, preserve_source_tags: bool = False) -> Optional[str]:
    """Post-process a downloaded file. Returns the final path (or None)."""
    if not file_path or not os.path.exists(file_path):
        print(f"Warning: file not found for finalization: {file_path}")
        return None

    info = dict(info or {})
    info['filepath'] = file_path

    source_tags = read_source_tags(file_path)
    original_tags = dict(source_tags)
    original_cover = read_embedded_cover(file_path) if original_tags.get('has_cover') else None
    info = _apply_source_tags_to_info(
        info, source_tags, prefer_source_tags=preserve_source_tags
    )

    converted = _convert_if_needed(file_path, config)
    if converted is None:
        return None
    file_path = converted
    info['filepath'] = file_path

    # Conversion drops embedded tags/artwork with most encoders; refresh the
    # snapshot but keep the original one for "preserve" decisions.
    source_tags = read_source_tags(file_path)

    duration = info.get('duration') or probe_duration(file_path) or 0
    artist = _get_artist(info)

    track_info = {
        'type': 'track_summary',
        'id': info.get('id'),
        'volume': None,
        'metadata_found': bool(original_tags.get('artist') and original_tags.get('album')),
        'lyrics_found': bool(original_tags.get('has_lyrics')),
        'lyrics_type': 'Txt' if original_tags.get('has_lyrics') else 'No',
        'cover_found': bool(original_cover),
        'duration': duration,
        'artist': artist,
        'title': _get_title(info),
    }
    if artist and info.get('track'):
        track_info['display_name'] = f"{artist} - {info['track']}"
    else:
        track_info['display_name'] = info.get('title', 'Unknown')

    if config.normalize_volume:
        track_info['volume'] = analyze_loudness(file_path, config.normalize_target)

    # Basic tags first (only missing ones when the source is already tagged).
    write_tags(file_path, info, artist, source_tags, preserve=preserve_source_tags)

    # Enrichment: cover, lyrics, album/date/genre where missing.
    enriched = None
    prefetched_cover = info.get('cover_data')
    if not isinstance(prefetched_cover, (bytes, bytearray)):
        prefetched_cover = None
    fallback_cover = _crop_thumbnail(info, square=(config.file_format != 'mp4'))
    fallback_cover = fallback_cover or prefetched_cover
    fallback_mime = (
        'image/png'
        if fallback_cover and bytes(fallback_cover[:4]) == b'\x89PNG'
        else 'image/jpeg'
    )
    if config.enrich_metadata:
        enriched = enrich_metadata(info)
        if enriched:
            if preserve_source_tags:
                _filter_existing_enrichment(enriched, original_tags)
            track_info['cover_found'] = track_info['cover_found'] or bool(enriched.cover_data)
            track_info['lyrics_found'] = bool(enriched.synced_lyrics or enriched.lyrics) or track_info['lyrics_found']
            if enriched.synced_lyrics:
                track_info['lyrics_type'] = 'LRC'
            elif enriched.lyrics and track_info['lyrics_type'] == 'No':
                track_info['lyrics_type'] = 'Txt'
            track_info['metadata_found'] = bool(
                track_info['metadata_found'] or enriched.cover_data or enriched.lyrics
                or enriched.synced_lyrics or enriched.album
            )

            ext = os.path.splitext(file_path)[1].lower()
            if ext == '.mp3':
                apply_enriched_metadata_mp3(file_path, enriched, fallback_cover)
            elif ext == '.opus':
                apply_enriched_metadata_opus(file_path, enriched, fallback_cover)
            elif ext == '.ogg':
                apply_enriched_metadata_opus(file_path, enriched, fallback_cover)
            elif ext == '.flac':
                from utils import apply_enriched_metadata_flac
                apply_enriched_metadata_flac(file_path, enriched, fallback_cover)
            elif ext in ('.mp4', '.m4a'):
                cover_to_use = enriched.cover_data or fallback_cover
                if cover_to_use:
                    try:
                        from mutagen.mp4 import MP4
                        audio = MP4(file_path)
                        audio.tags['covr'] = [cover_to_use]
                        audio.save()
                    except Exception as exc:
                        print(f"Warning: could not add cover to MP4: {exc}")

    # Cover fallback: re-embed the source artwork (lost during conversion) or
    # use the YouTube thumbnail when the file has no cover at all.
    if read_embedded_cover(file_path) is None:
        if original_cover:
            embed_cover(file_path, original_cover[0], original_cover[1])
        elif fallback_cover:
            embed_cover(file_path, fallback_cover, fallback_mime)

    # Track number for the template: source tag first, then info.
    if not info.get('tracknumber') and source_tags.get('track_number'):
        info['tracknumber'] = source_tags['track_number']
    if not info.get('track_total') and source_tags.get('total_tracks'):
        info['track_total'] = source_tags['total_tracks']

    file_path = rename_file(file_path, info, config)
    info['filepath'] = file_path

    print(f"[finalize] {track_info.get('display_name', 'Unknown')} -> {file_path}")
    if on_track_summary:
        on_track_summary(track_info)

    return file_path
