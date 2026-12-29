"""Lifecycle management for the slskd sidecar daemon.

The GUI ships without the slskd binary: it is downloaded on first use from the
official GitHub releases (verified with the SHA-256 digest exposed by the
GitHub API), extracted into the per-user data directory, and started on a
random local port with an API key.

The Soulseek username/password are passed through environment variables so
they are never written to ``slskd.yml``.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Dict, Optional

from utils.config_paths import ensure_dir, get_data_dir, harden_file
from utils.i18n_utils import t

from .client import SlskdClient, SlskdError

_PINNED_VERSION = "0.26.2"
_RELEASES_URL = "https://api.github.com/repos/slskd/slskd/releases/tags/{version}"
_PINNED_URL = "https://github.com/slskd/slskd/releases/download/{version}/{asset}"


class SoulseekCredentialsMissing(RuntimeError):
    """The Soulseek username/password have not been configured yet."""


class SlskdUnavailable(RuntimeError):
    """slskd could not be downloaded or started."""


def _platform_fragment() -> str:
    system = platform.system().lower()
    machine = platform.machine().lower()

    if machine in ("x86_64", "amd64", "x64"):
        arch = "x64"
    elif machine in ("aarch64", "arm64"):
        arch = "arm64"
    elif machine.startswith("arm"):
        arch = "arm"
    else:
        raise SlskdUnavailable(f"Unsupported CPU architecture: {machine}")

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


def _download_release(progress_cb: Optional[Callable[[int, int], None]] = None) -> Path:
    """Download and extract slskd, returning the executable path."""
    fragment = _platform_fragment()
    version = _PINNED_VERSION
    asset = None
    digest = ""

    try:
        release = _http_json(_RELEASES_URL.format(version=version))
        version = (release.get("tag_name") or version).lstrip("v")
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

    bin_dir = ensure_dir(get_data_dir() / "bin" / f"slskd-{version}")
    target_name = "slskd.exe" if sys.platform == "win32" else "slskd"
    target = bin_dir / target_name
    if target.is_file():
        return target

    print(f"[slskd] Downloading {asset_name}…")
    fd, tmp_path = tempfile.mkstemp(prefix="slskd-", suffix=".zip", dir=str(bin_dir))
    os.close(fd)
    total = 0
    received = 0
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "yt-dlp-convenient-GUI"})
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

        if expected_digest and hasher.hexdigest() != expected_digest:
            raise SlskdUnavailable("slskd download failed checksum verification")

        with zipfile.ZipFile(tmp_path) as archive:
            archive.extractall(bin_dir)

        found = _find_binary(bin_dir)
        if found is None:
            raise SlskdUnavailable("slskd executable not found in the downloaded archive")
        if found != target:
            shutil.move(str(found), str(target))
        if os.name == "posix":
            os.chmod(target, 0o755)
        return target
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _is_slskd_process(pid) -> bool:
    """Best-effort check that *pid* belongs to slskd (avoid killing strangers)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        if os.name == "posix":
            result = subprocess.run(
                ["ps", "-p", str(pid), "-o", "comm="],
                capture_output=True, text=True, timeout=5,
            )
            return "slskd" in (result.stdout or "").lower()
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "slskd" in (result.stdout or "").lower()
    except Exception:
        return False


def _yaml_string(value: str) -> str:
    """Quote a string for YAML (JSON strings are valid YAML)."""
    return json.dumps(str(value), ensure_ascii=False)


class SlskdDaemon:
    """Starts, monitors and stops a local slskd instance."""

    def __init__(self, settings: Dict, app_dir: Optional[Path] = None):
        self.settings = dict(settings or {})
        self.app_dir = ensure_dir(Path(app_dir) if app_dir else get_data_dir() / "slskd")
        self.downloads_dir = ensure_dir(self.app_dir / "downloads")
        self.incomplete_dir = ensure_dir(self.app_dir / "incomplete")
        self.config_file = self.app_dir / "slskd.yml"
        self.state_file = self.app_dir / "daemon.json"
        self.log_file = self.app_dir / "slskd.log"

        self.port: Optional[int] = None
        self.listen_port: Optional[int] = None
        self.api_key: str = ""
        self._process: Optional[subprocess.Popen] = None
        self._reused = False
        self._reused_local = False
        self._pid: Optional[int] = None
        self.client: Optional[SlskdClient] = None

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------

    def _load_state(self) -> Optional[dict]:
        try:
            if self.state_file.is_file():
                return json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            pass
        return None

    def _find_local_binary(self) -> Optional[Path]:
        """Look for a bundled/dev slskd binary before downloading one."""
        project = Path(__file__).resolve().parents[2]
        candidates = [
            project / "external" / "slskd" / "slskd",
            project / "external" / "slskd" / "slskd.exe",
            project / "slskd" / "slskd",
            project / "slskd" / "slskd.exe",
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        which = shutil.which("slskd")
        return Path(which) if which else None

    def _share_signature(self) -> str:
        enabled = bool(self.settings.get("soulseek_share_enabled"))
        directory = (self.settings.get("soulseek_share_dir") or "").strip() if enabled else ""
        return f"{int(enabled)}:{directory}"

    def _save_state(self) -> None:
        try:
            self.state_file.write_text(
                json.dumps({
                    "port": self.port,
                    "api_key": self.api_key,
                    "username": self.settings.get("soulseek_username", ""),
                    "share": self._share_signature(),
                    "pid": self._process.pid if self._process is not None else None,
                }),
                encoding="utf-8",
            )
            harden_file(self.state_file)
        except OSError:
            pass

    def _clear_state(self) -> None:
        try:
            self.state_file.unlink()
        except OSError:
            pass

    def _terminate_pid(self, pid) -> None:
        """Terminate a stale sidecar from a previous run, if it is slskd."""
        if not _is_slskd_process(pid):
            return
        try:
            if os.name == "posix":
                os.kill(int(pid), signal.SIGTERM)
            else:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/F"],
                    capture_output=True, timeout=8,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            print(f"[slskd] Terminated stale sidecar (pid {pid})")
        except Exception as exc:
            print(f"[slskd] Could not terminate stale sidecar: {exc}")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def credentials(self):
        username = (self.settings.get("soulseek_username") or "").strip()
        password = self.settings.get("soulseek_password") or ""
        if not username or not password:
            raise SoulseekCredentialsMissing(
                t("soulseek.settings.credentials_required")
            )
        return username, password

    def ensure_running(self, progress_cb: Optional[Callable[[str], None]] = None
                       ) -> SlskdClient:
        """Return a ready client, starting the sidecar if necessary."""
        external_url = (self.settings.get("soulseek_external_url") or "").strip()
        if external_url:
            external_key = self.settings.get("soulseek_external_api_key") or ""
            self.client = SlskdClient(external_url, external_key)
            self._reused = True
            if not self.client.is_ready():
                raise SlskdUnavailable(f"Could not reach slskd at {external_url}")
            return self.client

        username, password = self.credentials()

        # Reuse a daemon started by a previous run if it is still healthy
        # and belongs to the same Soulseek account.
        state = self._load_state()
        if state:
            same_user = (state.get("username") or "") == username
            same_share = (state.get("share") or "") == self._share_signature()
            client = SlskdClient(f"http://127.0.0.1:{state.get('port')}",
                                 state.get("api_key", ""))
            if same_user and same_share and client.is_ready():
                self.port = int(state.get("port"))
                self.api_key = state.get("api_key", "")
                self.client = client
                self._reused = True
                self._reused_local = True
                self._pid = state.get("pid")
                print("[slskd] Reusing a running sidecar instance")
                return client
            # Do not leave an old/unresponsive slskd running behind us, even
            # when it was started for the same account.
            self._terminate_pid(state.get("pid"))
            self._clear_state()

        binary = (self.settings.get("soulseek_slskd_path") or "").strip()
        binary_path = Path(binary) if binary else None
        if binary_path is None or not binary_path.is_file():
            binary_path = self._find_local_binary()
        if binary_path is None or not binary_path.is_file():
            if progress_cb:
                progress_cb("download")
            download_cb = None
            if progress_cb:
                download_cb = lambda done, total: progress_cb(f"download:{done}:{total}")
            binary_path = _download_release(progress_cb=download_cb)

        if progress_cb:
            progress_cb("start")
        self.port = _free_port()
        self.listen_port = _free_port()
        self.api_key = secrets.token_urlsafe(24)
        self._write_config()
        try:
            self._spawn(binary_path, username, password)
            self._wait_ready()
        except Exception:
            self.stop()
            raise

        self.client = SlskdClient(f"http://127.0.0.1:{self.port}", self.api_key)
        self._save_state()
        return self.client

    def stop(self) -> None:
        """Stop the sidecar if this application owns it."""
        if (self.settings.get("soulseek_external_url") or "").strip():
            return
        if self._process is None and self._reused_local and self._pid:
            self._terminate_pid(self._pid)
            self._clear_state()
            self._reused_local = False
            self._pid = None
            return
        if self._process is None:
            return
        try:
            self._process.terminate()
            try:
                self._process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=5)
        except Exception as exc:
            print(f"[slskd] Could not stop daemon: {exc}")
        finally:
            self._process = None
            self._pid = None
            self._reused_local = False
            self._clear_state()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _write_config(self) -> None:
        share_dir = ""
        if self.settings.get("soulseek_share_enabled"):
            candidate = (self.settings.get("soulseek_share_dir") or "").strip()
            if candidate:
                path = Path(candidate).expanduser()
                if path.is_dir():
                    share_dir = str(path.resolve())
                else:
                    print(f"[slskd] Share directory does not exist, ignoring: {candidate}")

        shares = f"  directories:\n    - {_yaml_string(share_dir)}\n" if share_dir else "  directories: []\n"
        web_password = secrets.token_urlsafe(18)

        content = (
            "web:\n"
            "  ip_address: 127.0.0.1\n"
            f"  port: {self.port}\n"
            "  https:\n"
            "    disabled: true\n"
            "  authentication:\n"
            "    disabled: false\n"
            "    username: gui\n"
            f"    password: {_yaml_string(web_password)}\n"
            "    api_keys:\n"
            "      gui:\n"
            f"        key: {_yaml_string(self.api_key)}\n"
            "        role: administrator\n"
            '        cidr: "127.0.0.1/32"\n'
            "directories:\n"
            f"  downloads: {_yaml_string(str(self.downloads_dir))}\n"
            f"  incomplete: {_yaml_string(str(self.incomplete_dir))}\n"
            "soulseek:\n"
            f"  listen_port: {self.listen_port or 50300}\n"
            "shares:\n"
            f"{shares}"
        )
        self.config_file.write_text(content, encoding="utf-8")
        harden_file(self.config_file)

    def _spawn(self, binary: Path, username: str, password: str) -> None:
        env = dict(os.environ)
        env.update({
            "SLSKD_SLSK_USERNAME": username,
            "SLSKD_SLSK_PASSWORD": password,
            "SLSKD_HTTP_PORT": str(self.port),
            "SLSKD_HTTP_IP_ADDRESS": "127.0.0.1",
            "SLSKD_NO_LOGO": "true",
            "SLSKD_NO_VERSION_CHECK": "true",
        })

        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        log = open(self.log_file, "ab", buffering=0)
        command = [
            str(binary),
            "--app-dir", str(self.app_dir),
            "--config", str(self.config_file),
            "--no-config-watch",
            "--no-logo",
        ]
        try:
            self._process = subprocess.Popen(
                command,
                cwd=str(binary.parent),
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
        finally:
            log.close()

    def _wait_ready(self, timeout: float = 45.0) -> None:
        client = SlskdClient(f"http://127.0.0.1:{self.port}", self.api_key)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._process is not None and self._process.poll() is not None:
                raise SlskdUnavailable(
                    "slskd exited during startup.\n\n" + self.log_tail()
                )
            if client.is_ready(timeout=1.5):
                return
            time.sleep(0.4)
        raise SlskdUnavailable("slskd did not become ready in time.\n\n" + self.log_tail())

    def log_tail(self, lines: int = 25) -> str:
        """Return the last lines of the slskd log (for error dialogs)."""
        try:
            content = self.log_file.read_text(encoding="utf-8", errors="replace")
            return "\n".join(content.splitlines()[-lines:])
        except OSError:
            return ""
