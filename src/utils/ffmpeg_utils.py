"""FFmpeg/ffprobe helpers shared by every download source.

The functions here used to live inside ``CustomPostProcessor``; they are now
source-agnostic so that files acquired from Soulseek go through the exact same
conversion, probing and loudness analysis as yt-dlp downloads.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Optional


def no_window_kwargs() -> dict:
    """Return subprocess kwargs that prevent console windows on Windows."""
    if sys.platform != "win32":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {"startupinfo": si, "creationflags": subprocess.CREATE_NO_WINDOW}


def _resolve_binary(name: str, ffmpeg_dir: Optional[str]) -> str:
    """Return the path to an ffmpeg/ffprobe binary."""
    if not ffmpeg_dir:
        try:
            from config import get_ffmpeg_path

            ffmpeg_dir = get_ffmpeg_path()
        except Exception:
            ffmpeg_dir = None

    if ffmpeg_dir:
        for candidate in (name, f"{name}.exe"):
            path = os.path.join(ffmpeg_dir, candidate)
            if os.path.exists(path):
                return path
    return name


def probe_audio_bitrate(file_path: str, ffmpeg_dir: Optional[str] = None) -> Optional[int]:
    """Probe the audio bitrate of *file_path* in kbps, or None."""
    ffprobe = _resolve_binary("ffprobe", ffmpeg_dir)

    try:
        result = subprocess.run(
            [ffprobe, "-v", "quiet", "-select_streams", "a:0",
             "-show_entries", "stream=bit_rate",
             "-of", "default=noprint_wrappers=1:nokey=1", file_path],
            capture_output=True, text=True, timeout=10,
            **no_window_kwargs(),
        )
        if result.returncode == 0 and result.stdout.strip():
            value = result.stdout.strip()
            if value != "N/A":
                return int(value) // 1000
    except Exception:
        pass

    # Fallback: container-level bitrate (works for WebM/Opus)
    try:
        result = subprocess.run(
            [ffprobe, "-v", "quiet",
             "-show_entries", "format=bit_rate",
             "-of", "default=noprint_wrappers=1:nokey=1", file_path],
            capture_output=True, text=True, timeout=10,
            **no_window_kwargs(),
        )
        if result.returncode == 0 and result.stdout.strip():
            value = result.stdout.strip()
            if value != "N/A":
                return int(value) // 1000
    except Exception:
        pass

    return None


def probe_duration(file_path: str, ffmpeg_dir: Optional[str] = None) -> Optional[float]:
    """Return the duration of *file_path* in seconds, or None."""
    ffprobe = _resolve_binary("ffprobe", ffmpeg_dir)
    try:
        result = subprocess.run(
            [ffprobe, "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", file_path],
            capture_output=True, text=True, timeout=10,
            **no_window_kwargs(),
        )
        if result.returncode == 0 and result.stdout.strip():
            value = result.stdout.strip()
            if value != "N/A":
                return float(value)
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    return None


def probe_audio_params(file_path: str, ffmpeg_dir: Optional[str] = None):
    """Return ``(sample_rate, bits_per_sample)`` for the first audio stream."""
    ffprobe = _resolve_binary("ffprobe", ffmpeg_dir)
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=sample_rate,bits_per_raw_sample,bits_per_sample",
             "-of", "default=noprint_wrappers=1", file_path],
            capture_output=True, text=True, timeout=30,
            **no_window_kwargs(),
        )
    except Exception:
        return None, None

    rate = None
    bits = None
    for line in result.stdout.splitlines():
        key, _, value = line.partition("=")
        value = value.strip()
        if not value.isdigit():
            continue
        if key == "sample_rate":
            rate = int(value)
        elif key == "bits_per_raw_sample":
            bits = int(value)
        elif key == "bits_per_sample" and bits is None:
            bits = int(value)
    return rate, bits


def _output_sample_rate(encoder: str, source_rate: Optional[int]) -> Optional[int]:
    """Pick an output sample rate that avoids loudnorm's 192 kHz inflation."""
    if not source_rate:
        return None
    if encoder == "libopus":
        return 48000
    if encoder in ("libmp3lame", "aac"):
        return min(source_rate, 48000)
    return source_rate


def probe_audio_codec(file_path: str, ffmpeg_dir: Optional[str] = None) -> Optional[str]:
    """Return the first audio stream codec name (e.g. ``flac``, ``opus``)."""
    ffprobe = _resolve_binary("ffprobe", ffmpeg_dir)
    try:
        result = subprocess.run(
            [ffprobe, "-v", "quiet", "-select_streams", "a:0",
             "-show_entries", "stream=codec_name",
             "-of", "default=noprint_wrappers=1:nokey=1", file_path],
            capture_output=True, text=True, timeout=10,
            **no_window_kwargs(),
        )
        if result.returncode == 0 and result.stdout.strip():
            value = result.stdout.strip().lower()
            if value != "n/a":
                return value
    except Exception:
        pass
    return None


def analyze_loudness(file_path: str, target: float,
                     ffmpeg_dir: Optional[str] = None) -> Optional[dict]:
    """Measure integrated loudness with ffmpeg's loudnorm filter."""
    ffmpeg = _resolve_binary("ffmpeg", ffmpeg_dir)
    try:
        result = subprocess.run(
            [ffmpeg, "-i", file_path, "-af", "loudnorm=print_format=json",
             "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
            **no_window_kwargs(),
        )
        stderr = result.stderr
        json_start = stderr.rfind("{")
        json_end = stderr.rfind("}") + 1
        if json_start != -1 and json_end > json_start:
            data = json.loads(stderr[json_start:json_end])
            measured = float(data.get("input_i", 0))
            print(f"[normalize] Measured at {measured:.1f} LUFS (target: {target:.1f} LUFS)")
            return {"measured": measured, "target": target}
    except Exception as exc:
        print(f"Warning: Could not analyze loudness: {exc}")
    return None


def _run_ffmpeg(cmd: list) -> bool:
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=600,
            **no_window_kwargs(),
        )
        if result.returncode != 0:
            print(f"Warning: ffmpeg failed: {result.stderr.strip()}")
            return False
        return True
    except Exception as exc:
        print(f"Warning: ffmpeg failed: {exc}")
        return False


_CODEC_ARGS = {
    '.mp3': ['-c:a', 'libmp3lame', '-q:a', '0'],
    '.flac': ['-c:a', 'flac'],
    '.opus': ['-c:a', 'libopus'],
    '.ogg': ['-c:a', 'libopus'],
    '.m4a': ['-c:a', 'aac', '-b:a', '192k'],
    '.wav': ['-c:a', 'pcm_s16le'],
    '.aiff': ['-c:a', 'pcm_s16be'],
    '.aif': ['-c:a', 'pcm_s16be'],
}


def normalize_audio(file_path: str, out_path: str, target: float,
                    ffmpeg_dir: Optional[str] = None,
                    bitrate_kbps: Optional[int] = None) -> bool:
    """Re-encode *file_path* into *out_path* while applying loudnorm."""
    ext = os.path.splitext(out_path)[1].lower()
    codec_args = _CODEC_ARGS.get(ext)
    if codec_args is None:
        print(f"Warning: normalization unsupported for {ext} files")
        return False

    encoder = {
        '.mp3': 'libmp3lame',
        '.flac': 'flac',
        '.opus': 'libopus',
        '.ogg': 'libopus',
        '.m4a': 'aac',
        '.wav': 'pcm_s16le',
        '.aiff': 'pcm_s16be',
        '.aif': 'pcm_s16be',
    }.get(ext, '')

    if bitrate_kbps and ext in ('.mp3', '.opus', '.ogg', '.m4a'):
        codec = {
            '.mp3': 'libmp3lame',
            '.opus': 'libopus',
            '.ogg': 'libopus',
            '.m4a': 'aac',
        }[ext]
        codec_args = ['-c:a', codec, '-b:a', f'{bitrate_kbps}k']

    source_rate, source_bits = probe_audio_params(file_path, ffmpeg_dir)

    ffmpeg = _resolve_binary("ffmpeg", ffmpeg_dir)
    cmd = [ffmpeg, "-y", "-i", file_path] + codec_args
    cmd += ["-af", f"loudnorm=I={target}:TP=-1.5:LRA=11"]

    output_rate = _output_sample_rate(encoder, source_rate)
    if output_rate:
        cmd += ["-ar", str(output_rate)]

    if ext == ".flac" and source_bits:
        cmd += ["-sample_fmt", "s16" if source_bits <= 16 else "s32"]

    if ext in (".opus", ".ogg"):
        cmd += ["-f", "ogg"]
    cmd += [out_path]
    return _run_ffmpeg(cmd)


def remux_to_opus(file_path: str, out_path: str, *, bitrate_kbps: Optional[int] = None,
                  normalize_target: Optional[float] = None,
                  source_bitrate: Optional[int] = None,
                  force_encode: bool = False,
                  ffmpeg_dir: Optional[str] = None) -> bool:
    """Remux or re-encode *file_path* into a proper Ogg Opus file."""
    ffmpeg = _resolve_binary("ffmpeg", ffmpeg_dir)
    cmd = [ffmpeg, "-y", "-i", file_path]

    if normalize_target is not None:
        target_bps = bitrate_kbps or source_bitrate
        bitrate_args = ["-b:a", f"{target_bps}k"] if target_bps else []
        cmd += ["-c:a", "libopus"] + bitrate_args + [
            "-ar", "48000",
            "-af", f"loudnorm=I={normalize_target}:TP=-1.5:LRA=11"
        ]
    elif bitrate_kbps:
        cmd += ["-c:a", "libopus", "-b:a", f"{bitrate_kbps}k"]
    elif force_encode:
        target_bps = source_bitrate or 192
        cmd += ["-c:a", "libopus", "-b:a", f"{target_bps}k"]
    else:
        cmd += ["-c:a", "copy"]

    cmd += ["-f", "ogg", out_path]

    print(f"[opus remux] source={source_bitrate}kbps, target={bitrate_kbps or 'best'}, "
          f"reencode={bool(bitrate_kbps or normalize_target or force_encode)}, "
          f"cmd: {' '.join(cmd)}")
    return _run_ffmpeg(cmd)


def convert_to_mp3(file_path: str, out_path: str, *, bitrate_kbps: Optional[int] = None,
                   vbr_quality: Optional[int] = None,
                   normalize_target: Optional[float] = None,
                   source_bitrate: Optional[int] = None,
                   ffmpeg_dir: Optional[str] = None) -> bool:
    """Convert *file_path* to MP3, capping the bitrate at the source."""
    ffmpeg = _resolve_binary("ffmpeg", ffmpeg_dir)
    cmd = [ffmpeg, "-y", "-i", file_path]

    if normalize_target is not None:
        if bitrate_kbps:
            bitrate_args = ["-b:a", f"{bitrate_kbps}k"]
        elif source_bitrate:
            bitrate_args = ["-b:a", f"{source_bitrate}k"]
        else:
            bitrate_args = ["-q:a", "0"]
        source_rate, _ = probe_audio_params(file_path, ffmpeg_dir)
        if source_rate:
            bitrate_args += ["-ar", str(min(source_rate, 48000))]
        cmd += ["-c:a", "libmp3lame"] + bitrate_args + [
            "-af", f"loudnorm=I={normalize_target}:TP=-1.5:LRA=11"
        ]
    elif bitrate_kbps:
        cmd += ["-c:a", "libmp3lame", "-b:a", f"{bitrate_kbps}k"]
    else:
        quality = 0 if vbr_quality is None else vbr_quality
        cmd += ["-c:a", "libmp3lame", "-q:a", str(quality)]

    cmd += [out_path]

    print(f"[mp3 convert] source={source_bitrate}kbps, target={bitrate_kbps or 'vbr'}, "
          f"cmd: {' '.join(cmd)}")
    return _run_ffmpeg(cmd)
