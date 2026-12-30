"""Download controller for the Soulseek source.

It exposes the same callback interface as :class:`controllers.DownloadController`
so the existing progress UI, skipped-entry table and completion handling can be
reused without duplication.
"""
from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from models import DownloadConfig, DownloadProgress
from utils.i18n_utils import t
from utils.media_finalizer import finalize_media
from utils.notification_utils import send_completion_notification

from soulseek.client import SlskdClient, SlskdError
from soulseek.covers import find_cover
from soulseek.daemon import (
    SlskdDaemon,
    SlskdUnavailable,
    SoulseekCredentialsMissing,
)
from soulseek.search import selection_to_entry


class SoulseekController:
    """Search and download orchestration for Soulseek via slskd."""

    def __init__(self, settings_provider: Callable[[], dict]):
        self._get_settings = settings_provider
        self.progress = DownloadProgress()

        self.progress_callback: Optional[Callable] = None
        self.completion_callback: Optional[Callable] = None
        self.normalize_callback: Optional[Callable] = None
        self.cancel_callback: Optional[Callable] = None
        self.error_callback: Optional[Callable] = None
        self.skipped_callback: Optional[Callable] = None
        self.search_status_callback: Optional[Callable] = None
        self.search_results_callback: Optional[Callable] = None
        self.search_error_callback: Optional[Callable] = None
        self.cover_callback: Optional[Callable] = None

        self.video_infos: Optional[Dict] = None
        self._cover_cache: Dict[Tuple[str, str], Optional[bytes]] = {}
        self._cover_pending: set = set()
        self._cover_lock = threading.Lock()
        self._cover_semaphore = threading.Semaphore(2)
        self._cancelled = False
        self._daemon: Optional[SlskdDaemon] = None
        self._client: Optional[SlskdClient] = None
        self._current_config: Optional[DownloadConfig] = None
        self._transfer_ids: Dict[Tuple[str, str], Tuple[str, str]] = {}
        self._enqueued_users: set = set()
        self._search_sequence = 0
        self._client_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Callback wiring
    # ------------------------------------------------------------------

    def set_progress_callback(self, callback: Callable):
        self.progress_callback = callback

    def set_completion_callback(self, callback: Callable):
        self.completion_callback = callback

    def set_normalize_callback(self, callback: Callable):
        self.normalize_callback = callback

    def set_cancel_callback(self, callback: Callable):
        self.cancel_callback = callback

    def set_error_callback(self, callback: Callable):
        self.error_callback = callback

    def set_skipped_callback(self, callback: Callable):
        self.skipped_callback = callback

    def set_search_status_callback(self, callback: Callable):
        self.search_status_callback = callback

    def set_search_results_callback(self, callback: Callable):
        self.search_results_callback = callback

    def set_search_error_callback(self, callback: Callable):
        self.search_error_callback = callback

    def set_cover_callback(self, callback: Callable):
        self.cover_callback = callback

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search_async(self, query: str) -> None:
        self._search_sequence += 1
        token = self._search_sequence
        thread = threading.Thread(target=self._search_process, args=(query, token), daemon=True)
        thread.start()

    def _search_process(self, query: str, token: int) -> None:
        try:
            client = self._ensure_client(self._emit_status)
            if token != self._search_sequence:
                return
            self._emit_status("search")

            def on_update(state: dict):
                if token != self._search_sequence:
                    return
                count = state.get("fileCount") or 0
                self._emit_status(f"search_progress:{count}")

            files = client.search_files(
                query,
                max_wait=120.0,
                on_update=on_update,
            )
            if token != self._search_sequence:
                return
            self._emit_status(f"results:{len(files)}")
            if self.search_results_callback:
                self.search_results_callback(files)
        except SoulseekCredentialsMissing as exc:
            if token == self._search_sequence:
                self._emit_search_error(str(exc))
        except (SlskdUnavailable, SlskdError) as exc:
            if token == self._search_sequence:
                self._emit_search_error(str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            if token == self._search_sequence:
                self._emit_search_error(f"Soulseek search failed: {exc}")

    def _ensure_client(self, status_cb=None) -> SlskdClient:
        with self._client_lock:
            return self._ensure_client_locked(status_cb)

    def _ensure_client_locked(self, status_cb=None) -> SlskdClient:
        settings = self._get_settings()
        signature = (
            settings.get("soulseek_username"),
            settings.get("soulseek_password"),
            settings.get("soulseek_external_url"),
            settings.get("soulseek_external_api_key"),
            settings.get("soulseek_slskd_path"),
            settings.get("soulseek_share_dir"),
            bool(settings.get("soulseek_share_enabled")),
        )
        if self._daemon is None or getattr(self, "_daemon_signature", None) != signature:
            if self._daemon is not None:
                self._daemon.stop()
            self._daemon = SlskdDaemon(settings)
            self._daemon_signature = signature
            self._client = None

        if self._client is None:
            self._client = self._daemon.ensure_running(progress_cb=status_cb)
        elif not self._client.is_ready():
            print("[soulseek] slskd became unreachable, restarting it")
            self._daemon.stop()
            self._daemon = SlskdDaemon(settings)
            self._daemon_signature = signature
            self._client = self._daemon.ensure_running(progress_cb=status_cb)

        self._wait_for_login(self._client, status_cb)
        return self._client

    def _wait_for_login(self, client: SlskdClient, status_cb=None, timeout: float = 30.0) -> None:
        """Wait until slskd is logged in to the Soulseek network."""
        if status_cb:
            status_cb("login")
        if client.wait_for_login(timeout=timeout):
            return
        tail = self._daemon.log_tail() if self._daemon else ""
        message = t("soulseek.settings.login_failed")
        if tail:
            message += "\n\n" + tail
        raise SlskdUnavailable(message)

    def _emit_status(self, status: str) -> None:
        if self.search_status_callback:
            self.search_status_callback(status)

    def _emit_error(self, message: str) -> None:
        if self.error_callback:
            self.error_callback(message)

    def _emit_search_error(self, message: str) -> None:
        if self.search_error_callback:
            self.search_error_callback(message)
        elif self.error_callback:
            self.error_callback(message)

    # ------------------------------------------------------------------
    # Preparation
    # ------------------------------------------------------------------

    def prepare(self, config: DownloadConfig) -> Dict:
        """Build the yt-dlp-shaped ``video_infos`` for the selection."""
        selection = config.soulseek_selection or []
        if not selection:
            return {"title": "Soulseek", "playlist_count": 0, "entries": []}
        if len(selection) == 1:
            info = selection_to_entry(selection[0], 1, 1)
        else:
            info = {
                "id": "soulseek:selection",
                "title": self._selection_title(selection),
                "playlist_title": self._selection_title(selection),
                "playlist_count": len(selection),
                "entries": [
                    selection_to_entry(item, index, len(selection))
                    for index, item in enumerate(selection, start=1)
                ],
            }
        self.video_infos = info
        self._start_cover_lookups(info)
        return info

    # ------------------------------------------------------------------
    # Early cover art
    # ------------------------------------------------------------------

    @staticmethod
    def _cover_key(artist: str, album: str, title: str) -> Tuple[str, str]:
        artist = (artist or "").strip().lower()
        album = (album or "").strip().lower()
        title = (title or "").strip().lower()
        return (artist, album) if album else (artist, title)

    def _start_cover_lookups(self, info: Dict):
        entries = info.get("entries")
        if not isinstance(entries, list):
            entries = [info]

        groups: Dict[Tuple[str, str], Dict] = {}
        for entry in entries:
            key = self._cover_key(
                entry.get("artist", ""),
                entry.get("album", ""),
                entry.get("track") or entry.get("title", ""),
            )
            entry["cover_key"] = key
            group = groups.setdefault(key, {
                "artist": entry.get("artist", ""),
                "album": entry.get("album", ""),
                "title": entry.get("track") or entry.get("title", ""),
                "entries": [],
            })
            group["entries"].append(entry)

        for key, group in groups.items():
            with self._cover_lock:
                if key in self._cover_cache:
                    cached = self._cover_cache[key]
                    pending = False
                elif key in self._cover_pending:
                    continue
                else:
                    self._cover_pending.add(key)
                    cached = None
                    pending = True

            if not pending:
                if cached:
                    for entry in group["entries"]:
                        entry["cover_data"] = cached
                continue

            threading.Thread(
                target=self._lookup_cover,
                args=(key, group["artist"], group["album"], group["title"],
                      group["entries"]),
                daemon=True,
            ).start()

    def _lookup_cover(self, key, artist, album, title, entries):
        cover = None
        try:
            with self._cover_semaphore:
                cover = find_cover(artist, album, title)
        except Exception as exc:
            print(f"[soulseek] Cover lookup error: {exc}")
        finally:
            with self._cover_lock:
                self._cover_cache[key] = cover
                self._cover_pending.discard(key)

        if not cover:
            return
        for entry in entries:
            entry["cover_data"] = cover
        if self.cover_callback:
            self.cover_callback(key, cover)

    @staticmethod
    def _selection_title(selection: List[dict]) -> str:
        albums = {item.get("album", "") for item in selection if item.get("album")}
        if len(albums) == 1:
            return albums.pop()
        return "Soulseek selection"

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------

    def cancel_download(self) -> None:
        self._cancelled = True
        self._cancel_transfers()
        print("[soulseek] Cancellation requested")

    def start_download(self, config: DownloadConfig) -> None:
        self._cancelled = False
        self._current_config = config
        self._transfer_ids.clear()
        self._enqueued_users.clear()
        thread = threading.Thread(target=self._download_process, args=(config,), daemon=True)
        thread.start()

    def _cancel_transfers(self) -> None:
        client = self._client
        if client is None:
            return
        for username in set(self._enqueued_users):
            try:
                client.cancel_user_downloads(username)
            except Exception as exc:
                print(f"[soulseek] Could not cancel downloads for {username}: {exc}")

    def _download_process(self, config: DownloadConfig) -> None:
        """Monitor slskd transfers while a worker finalizes completed files."""
        finalize_queue: "queue.Queue" = queue.Queue()
        worker = threading.Thread(
            target=self._finalize_worker,
            args=(config, finalize_queue),
            daemon=True,
        )
        worker.start()

        error_message = None
        try:
            self._download_loop(config, finalize_queue)
        except SoulseekCredentialsMissing as exc:
            error_message = str(exc)
        except (SlskdUnavailable, SlskdError) as exc:
            error_message = str(exc)
        except Exception as exc:  # pragma: no cover - defensive
            error_message = f"Soulseek download failed: {exc}"
        finally:
            if error_message or self._cancelled:
                self._cancel_transfers()
            finalize_queue.put(None)
            worker.join()
            self._transfer_ids.clear()
            self._enqueued_users.clear()

        if error_message:
            self._cleanup_partial_files()
            self._emit_error(error_message)
            return

        if self._cancelled:
            self._cleanup_partial_files()
            if self.cancel_callback:
                self.cancel_callback()
            return

        send_completion_notification(config, self.video_infos, self.progress)
        if self.completion_callback:
            self.completion_callback()

    def _download_loop(self, config: DownloadConfig, finalize_queue) -> None:
        """Poll slskd and enqueue completed files for finalization."""
        client = self._ensure_client(self._emit_status)
        selection = config.soulseek_selection or []
        if not selection:
            raise SlskdError(t("soulseek.error.no_selection"))

        entries = self._entry_map(config, selection)

        pending = {self._transfer_key(item.get("username", ""), item.get("filename", ""))
                   for item in selection}
        ignored_transfer_ids = self._existing_terminal_transfer_ids(client, pending)

        by_user: Dict[str, List[dict]] = {}
        for item in selection:
            by_user.setdefault(item.get("username", ""), []).append(item)

        for username, items in by_user.items():
            keys = {self._transfer_key(item.get("username", ""), item.get("filename", ""))
                    for item in items}
            self._enqueued_users.add(username)
            try:
                client.enqueue_downloads(username, items)
            except SlskdError as exc:
                print(f"[soulseek] Could not enqueue from {username}: {exc}")
                for key in keys:
                    self._emit_skipped(entries.get(key, {}), "soulseek.reason.transfer_failed")
                pending -= keys

        finalized = set()

        while pending and not self._cancelled:
            downloads = client.downloads()
            for transfer in client.iter_transfers(downloads):
                username = transfer.get("username", "") or ""
                filename = transfer.get("filename", "") or ""
                key = self._transfer_key(username, filename)
                if key not in pending:
                    continue

                transfer_id = transfer.get("id")
                if transfer_id and str(transfer_id) in ignored_transfer_ids.get(key, set()):
                    continue
                if transfer_id:
                    self._transfer_ids[key] = (username, str(transfer_id))

                entry = entries.get(key, {})
                state = client.transfer_state(transfer)
                percent = client.transfer_percent(transfer)

                if any(token in state for token in
                       ("errored", "rejected", "timedout", "cancelled", "aborted")):
                    pending.discard(key)
                    self._emit_skipped(entry, self._reason_key(state))
                    continue

                if "succeeded" in state and "completed" in state:
                    if key not in finalized:
                        finalized.add(key)
                        self._emit_progress(transfer, entry, "finished", 100.0)
                        local_path = self._resolve_local_path(
                            self._daemon.downloads_dir, filename, username
                        )
                        for _ in range(5):
                            if local_path or self._cancelled:
                                break
                            time.sleep(0.4)
                            local_path = self._resolve_local_path(
                                self._daemon.downloads_dir, filename, username
                            )
                        if local_path:
                            finalize_queue.put((str(local_path), dict(entry)))
                        else:
                            self._emit_skipped(entry, "soulseek.reason.file_missing")
                    pending.discard(key)
                    continue

                # Queued / requested / in progress
                status = "downloading" if "inprogress" in state else "queued"
                self._emit_progress(transfer, entry, status, percent)

            time.sleep(0.75)

    @staticmethod
    def _existing_terminal_transfer_ids(client: SlskdClient, pending: set) -> Dict[Tuple[str, str], set]:
        """Snapshot old completed/failed transfers so they are not mistaken for new ones."""
        try:
            downloads = client.downloads()
        except SlskdError:
            return {}
        ignored: Dict[Tuple[str, str], set] = {}
        for transfer in client.iter_transfers(downloads):
            key = SoulseekController._transfer_key(
                transfer.get("username", ""), transfer.get("filename", "")
            )
            if key not in pending:
                continue
            state = client.transfer_state(transfer)
            if any(token in state for token in (
                "completed", "succeeded", "errored", "rejected",
                "timedout", "cancelled", "aborted",
            )):
                transfer_id = transfer.get("id")
                if transfer_id:
                    ignored.setdefault(key, set()).add(str(transfer_id))
        return ignored

    def _finalize_worker(self, config: DownloadConfig, jobs) -> None:
        """Finalize completed files sequentially, off the monitoring thread."""
        while True:
            job = jobs.get()
            try:
                if job is None:
                    return
                if self._cancelled:
                    continue

                file_path, entry = job
                info = dict(entry)
                soulseek = entry.get("soulseek") or {}
                live = self._live_video_entry(
                    soulseek.get("username", ""), soulseek.get("filename", "")
                )
                if live and live.get("cover_data"):
                    info["cover_data"] = live["cover_data"]
                info["filepath"] = file_path
                final_path = finalize_media(
                    file_path, info, config,
                    on_track_summary=self.normalize_callback,
                    preserve_source_tags=True,
                )
                if not final_path:
                    self._emit_skipped(entry, "soulseek.reason.finalize_failed")
            except Exception as exc:  # pragma: no cover - defensive
                print(f"[soulseek] Finalization failed: {exc}")
                if job is not None:
                    self._emit_skipped(job[1], "soulseek.reason.finalize_failed")
            finally:
                jobs.task_done()

    def _cleanup_partial_files(self) -> None:
        """Remove incomplete files left by a cancelled/failed batch."""
        if self._daemon is None:
            return
        root = self._daemon.incomplete_dir
        try:
            for path in root.rglob("*"):
                if path.is_file():
                    try:
                        path.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Progress helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _transfer_key(username: str, filename: str) -> Tuple[str, str]:
        """Normalise a peer/filename pair (slskd may change separators)."""
        return (username or "", (filename or "").replace("\\", "/").lower())

    def _entry_map(self, config: DownloadConfig, selection: List[dict]) -> Dict[Tuple[str, str], dict]:
        total = len(selection)
        entries = {}
        for index, item in enumerate(selection, start=1):
            entry = selection_to_entry(item, index, total)
            key = self._transfer_key(item.get("username", ""), item.get("filename", ""))
            live = self._live_video_entry(item.get("username", ""), item.get("filename", ""))
            if live and live.get("cover_data"):
                entry["cover_data"] = live["cover_data"]
            entries[key] = entry
        return entries

    def _live_video_entry(self, username: str, filename: str) -> Optional[dict]:
        info = self.video_infos
        if not isinstance(info, dict):
            return None
        entries = info.get("entries")
        if not isinstance(entries, list):
            entries = [info]
        target = self._transfer_key(username, filename)
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            soulseek = entry.get("soulseek") or {}
            key = self._transfer_key(
                soulseek.get("username", ""), soulseek.get("filename", "")
            )
            if key == target:
                return entry
        return None

    def _emit_progress(self, transfer: dict, entry: dict, status: str, percent: float) -> None:
        if not self.progress_callback:
            return
        info_dict = dict(entry)
        info_dict["playlist_autonumber"] = entry.get("playlist_index", 1)
        info_dict["n_entries"] = entry.get("n_entries", 1)
        info_dict["playlist_title"] = entry.get("playlist_title", "")
        state = self._client.transfer_state(transfer) if self._client else ""
        payload = {
            "status": "finished" if status == "finished" else "downloading",
            "_percent_str": f"{percent:.1f}%",
            "downloaded_bytes": int(transfer.get("bytesTransferred", 0) or 0),
            "total_bytes": int(transfer.get("size", 0) or 0),
            "info_dict": info_dict,
        }
        if status == "queued":
            payload["_eta_str"] = "queued"
        self.progress_callback(payload, self.video_infos, self.progress)

    def _emit_skipped(self, entry: dict, reason_key: str) -> None:
        if not self.skipped_callback:
            return
        self.skipped_callback(
            {
                "title": entry.get("track") or entry.get("title", "Unknown"),
                "channel": entry.get("artist", "") or "",
                "id": entry.get("id"),
                "soulseek": entry.get("soulseek"),
            },
            reason_key,
        )

    @staticmethod
    def _reason_key(state: str) -> str:
        if "timedout" in state:
            return "soulseek.reason.timed_out"
        if "rejected" in state:
            return "soulseek.reason.rejected"
        if "cancelled" in state or "aborted" in state:
            return "soulseek.reason.cancelled"
        return "soulseek.reason.transfer_failed"

    # ------------------------------------------------------------------
    # Local files
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_local_path(downloads_dir: Path, remote_filename: str,
                            username: str = "") -> Optional[Path]:
        path = (remote_filename or "").replace("\\", "/")
        parts = [part for part in path.split("/") if part and part not in (".", "..")]
        if parts and ":" in parts[0]:
            parts = parts[1:]
        if not parts:
            return None

        root = Path(downloads_dir)
        candidates = [root.joinpath(*parts)]
        if username:
            candidates.insert(0, root / username / Path(*parts))
            candidates.append(root / username / parts[-1])
        for candidate in candidates:
            if candidate.is_file():
                return candidate

        # slskd's local layout can vary; fall back to a filename search.
        basename = parts[-1]
        try:
            matches = [p for p in root.rglob(basename) if p.is_file()]
        except OSError:
            matches = []
        if not matches:
            return None
        if username:
            user_matches = [
                p for p in matches
                if username.lower() in {part.lower() for part in p.parts}
            ]
            if user_matches:
                matches = user_matches
        return max(matches, key=lambda p: p.stat().st_mtime)

    # ------------------------------------------------------------------
    # Connection test (used by the settings dialog)
    # ------------------------------------------------------------------

    def shutdown(self) -> None:
        if self._daemon is not None:
            self._daemon.stop()
            self._daemon = None
            self._client = None
