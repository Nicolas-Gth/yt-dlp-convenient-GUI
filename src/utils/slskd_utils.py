"""Download, verify and locate the slskd sidecar binary.

This module only uses the Python standard library so it can be imported by the
startup splash screen before Pillow/mutagen/yt-dlp are installed.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, List, Optional

from utils.config_paths import ensure_dir, get_data_dir

PINNED_VERSION = "0.26.2"
_RELEASES_URL = "https://api.github.com/repos/slskd/slskd/releases/tags/{version}"
_PINNED_URL = "https://github.com/slskd/slskd/releases/download/{version}/{asset}"


class SlskdBinaryError(RuntimeError):
    """slskd could not be downloaded or extracted."""


def platform_fragment() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()

    if machine in ("x86_64", "amd64", "x64"):
        arch = "x64"
    elif machine in ("aarch64", "arm64"):
        arch = "arm64"
    elif machine.startswith("arm"):
        arch = "arm"
    else:
        raise SlskdBinaryError(f"Unsupported CPU architecture: {machine}")

    if system == "windows":
        return f"win-{arch}"
    if system == "darwin":
        return f"osx-{arch}"
    musl = os.path.exists("/etc/alpine-release")
    prefix = "linux-musl" if musl else "linux"
    return f"{prefix}-{arch}"


def _http_json(url: str, timeout: float = 15.0) -> dict:
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "yt-dlp-convenient-GUI",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _find_binary(root: Path) -> Optional[Path]:
    name = "slskd.exe" if sys.platform == "win32" else "slskd"
    for candidate in root.rglob(name):
        if candidate.is_file():
            return candidate
    return None


def binary_path(version: str = PINNED_VERSION,
                data_dir: Optional[Path] = None) -> Path:
    root = Path(data_dir) if data_dir is not None else get_data_dir()
    name = "slskd.exe" if sys.platform == "win32" else "slskd"
    return root / "bin" / f"slskd-{version}" / name


def is_installed(version: str = PINNED_VERSION,
                 data_dir: Optional[Path] = None) -> bool:
    return binary_path(version, data_dir).is_file()


def installed_version(data_dir: Optional[Path] = None) -> Optional[str]:
    """Return the installed slskd version, preferring the pinned one."""
    if is_installed(PINNED_VERSION, data_dir):
        return PINNED_VERSION
    root = Path(data_dir) if data_dir is not None else get_data_dir()
    bin_root = root / "bin"
    if not bin_root.is_dir():
        return None
    versions: List[str] = []
    for child in bin_root.glob("slskd-*"):
        if child.is_dir() and _find_binary(child) is not None:
            versions.append(child.name.removeprefix("slskd-"))
    if not versions:
        return None
    versions.sort(key=lambda value: tuple(int(part) if part.isdigit() else 0
                                          for part in value.split(".")))
    return versions[-1]


def _cleanup_old_versions(version: str, data_dir: Optional[Path] = None) -> None:
    root = Path(data_dir) if data_dir is not None else get_data_dir()
    bin_root = root / "bin"
    if not bin_root.is_dir():
        return
    keep = f"slskd-{version}"
    for child in bin_root.glob("slskd-*"):
        if child.name != keep and child.is_dir():
            shutil.rmtree(child, ignore_errors=True)


def download_release(
    progress_cb: Optional[Callable[[int, int], None]] = None,
    data_dir: Optional[Path] = None,
    on_status: Optional[Callable[[str], None]] = None,
) -> Path:
    """Download and extract the pinned slskd release, returning its path."""
    try:
        fragment = platform_fragment()
    except SlskdBinaryError:
        raise

    root = Path(data_dir) if data_dir is not None else get_data_dir()
    target = binary_path(PINNED_VERSION, data_dir=root)
    if target.is_file():
        return target

    version = PINNED_VERSION
    asset = None
    digest = ""
    try:
        release = _http_json(_RELEASES_URL.format(version=version))
        for candidate in release.get("assets") or []:
            name = candidate.get("name", "")
            if name.endswith(".zip") and fragment in name:
                asset = candidate
                digest = candidate.get("digest") or ""
                break
    except Exception as exc:
        print(f"[slskd] Could not query GitHub releases: {exc}")

    if asset is None:
        asset_name = f"slskd-{version}-{fragment}.zip"
        url = _PINNED_URL.format(version=version, asset=asset_name)
        expected_digest = ""
    else:
        asset_name = asset["name"]
        url = asset["browser_download_url"]
        expected_digest = digest.replace("sha256:", "").lower()

    bin_dir = ensure_dir(root / "bin" / f"slskd-{version}")
    print(f"[slskd] Downloading {asset_name}…")
    fd, tmp_path = tempfile.mkstemp(prefix="slskd-", suffix=".zip", dir=str(bin_dir))
    os.close(fd)
    received = 0
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "yt-dlp-convenient-GUI"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response, open(tmp_path, "wb") as handle:
                total = int(response.headers.get("Content-Length") or 0)
                hasher = hashlib.sha256()
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    handle.write(chunk)
                    hasher.update(chunk)
                    received += len(chunk)
                    if progress_cb:
                        progress_cb(received, total)
        except Exception as exc:
            raise SlskdBinaryError(f"slskd download failed: {exc}") from exc

        if expected_digest and hasher.hexdigest() != expected_digest:
            raise SlskdBinaryError("slskd download failed checksum verification")

        if on_status:
            on_status("extracting")
        try:
            with zipfile.ZipFile(tmp_path) as archive:
                archive.extractall(bin_dir)
        except (zipfile.BadZipFile, OSError) as exc:
            raise SlskdBinaryError(f"slskd archive extraction failed: {exc}") from exc

        found = _find_binary(bin_dir)
        if found is None:
            raise SlskdBinaryError("slskd executable not found in the downloaded archive")
        if found != target:
            shutil.move(str(found), str(target))
        if os.name == "posix":
            os.chmod(target, 0o755)
        _cleanup_old_versions(version, data_dir=root)
        return target
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def install_or_update_slskd(
    progress_cb: Optional[Callable[[int, int], None]] = None,
    data_dir: Optional[Path] = None,
    on_status: Optional[Callable[[str], None]] = None,
) -> bool:
    """Ensure the pinned slskd binary is installed. Returns True on success."""
    try:
        path = download_release(
            progress_cb=progress_cb, data_dir=data_dir, on_status=on_status
        )
        return path.is_file()
    except Exception as exc:
        print(f"[slskd] Installation failed: {exc}")
        return False
