"""Minimal client for the slskd REST API (``/api/v0``).

Only the endpoints needed by the GUI are implemented, using the standard
library so no extra dependency is required.  Authentication uses an API key
sent in the ``X-API-Key`` header (slskd's ``web.authentication.api_keys``).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Dict, Iterable, List, Optional

from utils.i18n_utils import t

from .models import SoulseekFile, is_audio
from .search import rank_files

_USER_AGENT = "yt-dlp-convenient-GUI (Soulseek integration)"


class SlskdError(RuntimeError):
    """A slskd API call failed."""


class SlskdAuthError(SlskdError):
    """The API key or credentials were rejected."""


class SlskdClient:
    def __init__(self, base_url: str, api_key: str = "", timeout: float = 10.0):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.timeout = timeout

    # ------------------------------------------------------------------
    # Low level
    # ------------------------------------------------------------------

    def _url(self, path: str, params: Optional[dict] = None) -> str:
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return url

    def _request(self, method: str, path: str, body=None, params=None,
                 timeout: Optional[float] = None):
        data = None
        headers = {"Accept": "application/json", "User-Agent": _USER_AGENT}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        request = urllib.request.Request(
            self._url(path, params), data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
                payload = response.read()
                if not payload:
                    return None
                try:
                    return json.loads(payload.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    return payload.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                raw = exc.read().decode("utf-8", errors="replace")
                try:
                    parsed = json.loads(raw)
                    detail = parsed.get("detail") or parsed.get("title") or raw
                except ValueError:
                    detail = raw
            except Exception:
                pass
            finally:
                try:
                    exc.close()
                except Exception:
                    pass
            message = f"slskd HTTP {exc.code}: {detail or exc.reason}"
            if exc.code in (401, 403):
                raise SlskdAuthError(message) from exc
            raise SlskdError(message) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise SlskdError(f"slskd unreachable: {exc}") from exc

    # ------------------------------------------------------------------
    # Application / health
    # ------------------------------------------------------------------

    def application(self, timeout: float = 3.0) -> dict:
        return self._request("GET", "/api/v0/application", timeout=timeout) or {}

    def server(self, timeout: float = 5.0) -> dict:
        """Return slskd's Soulseek server state (connection/login flags).

        Recent slskd versions nest the flags under ``server`` and the account
        name under ``user``.  Flatten both into the top level so callers can
        keep using ``isConnected``, ``isLoggedIn`` and ``username`` directly.
        """
        state = self._request("GET", "/api/v0/server", timeout=timeout) or {}
        if not isinstance(state, dict):
            return {}
        flattened = dict(state)
        nested = state.get("server") or state.get("Server")
        if isinstance(nested, dict):
            flattened.update(nested)
        user = state.get("user") or state.get("User")
        if isinstance(user, dict) and not flattened.get("username"):
            flattened["username"] = user.get("username") or user.get("Username") or ""
        return flattened

    def is_ready(self, timeout: float = 2.0) -> bool:
        try:
            self.application(timeout=timeout)
            return True
        except SlskdError:
            return False

    def wait_for_login(self, timeout: float = 30.0, poll_interval: float = 0.6) -> dict:
        """Wait until slskd is logged in to the Soulseek server.

        Returns the flattened server state once logged in, or an empty dict on
        timeout. Authentication errors are raised immediately.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                state = self.server()
            except SlskdAuthError:
                raise
            except SlskdError:
                state = {}
            if state.get("isLoggedIn") or state.get("IsLoggedIn"):
                return state
            time.sleep(poll_interval)
        return {}

    # ------------------------------------------------------------------
    # Searches
    # ------------------------------------------------------------------

    def start_search(self, text: str, *, file_limit: int = 10000,
                     response_limit: int = 500,
                     filter_responses: bool = True) -> dict:
        """Start a search and return the search state (including its ``id``)."""
        body = {
            "searchText": text,
            "fileLimit": file_limit,
            "responseLimit": response_limit,
            "filterResponses": filter_responses,
            "minimumResponseFileCount": 1,
            "maximumPeerQueueLength": 1000000,
            "minimumPeerUploadSpeed": 0,
        }
        # ``searchTimeout`` is deliberately omitted: its unit changed across
        # slskd versions (seconds vs milliseconds).  The server default is
        # fine and polling stops as soon as ``isComplete`` is true.
        result = self._request("POST", "/api/v0/searches", body=body, timeout=20)
        if not isinstance(result, dict) or not (result.get("id") or result.get("Id")):
            raise SlskdError("slskd did not return a search id")
        return result

    def get_search(self, search_id: str, include_responses: bool = True) -> dict:
        return self._request(
            "GET", f"/api/v0/searches/{search_id}",
            params={"includeResponses": str(include_responses).lower()},
            timeout=30,
        ) or {}

    def delete_search(self, search_id: str) -> None:
        try:
            self._request("DELETE", f"/api/v0/searches/{search_id}", timeout=5)
        except SlskdError:
            pass

    def search(self, text: str, *, max_wait: float = 120.0,
               on_update: Optional[Callable[[dict], None]] = None,
               poll_interval: float = 0.5) -> dict:
        """Run a search and wait until slskd reports it as complete."""
        state = self.start_search(text)
        search_id = state.get("id") or state.get("Id")
        deadline = time.monotonic() + max_wait
        current = state
        try:
            while time.monotonic() < deadline:
                if current.get("isComplete") or current.get("IsComplete"):
                    break
                time.sleep(poll_interval)
                current = self.get_search(search_id)
                if on_update:
                    on_update(current)
            if not (current.get("isComplete") or current.get("IsComplete")):
                print(f"[soulseek] Search timed out after {max_wait:.0f}s, using partial results")
            # Keep the identifier so the caller can delete the search later.
            current.setdefault("id", search_id)
            return current
        except Exception:
            if search_id:
                self.delete_search(search_id)
            raise

    def get_search_responses(self, search_id: str) -> list:
        """Return the responses of a search through its dedicated endpoint."""
        return self._request(
            "GET", f"/api/v0/searches/{search_id}/responses", timeout=30
        ) or []

    @staticmethod
    def files_from_responses(responses) -> List[SoulseekFile]:
        """Flatten raw search responses into ``SoulseekFile`` objects."""
        files: List[SoulseekFile] = []
        for response in responses or []:
            username = response.get("username", "") or ""
            for file_data in response.get("files") or []:
                if not is_audio(file_data.get("filename", "")):
                    continue
                files.append(SoulseekFile.from_api(username, file_data, response))
            # Locked files are shown by the API in a separate list; skip them.
        return files

    def search_files(self, text: str, *, prefer_lossless: bool = True,
                     min_bitrate: int = 0, max_wait: float = 120.0,
                     on_update: Optional[Callable[[dict], None]] = None
                     ) -> List[SoulseekFile]:
        state = None
        search_id = None
        try:
            state = self.search(text, max_wait=max_wait, on_update=on_update)
            search_id = state.get("id") or state.get("Id") or ""
            if not (state.get("isComplete") or state.get("IsComplete")):
                raise SlskdError(t("soulseek.error.search_timeout"))

            responses = state.get("responses") or []
            expected = state.get("responseCount") or state.get("fileCount") or 0

            # slskd can report the search as complete a fraction of a second
            # before its responses are readable. Retry briefly before giving up.
            if not responses and expected and search_id:
                for _attempt in range(6):
                    time.sleep(0.5)
                    try:
                        responses = self.get_search_responses(search_id)
                    except SlskdError as exc:
                        print(f"[soulseek] Could not read search responses: {exc}")
                        responses = []
                    if responses:
                        break
                if not responses:
                    try:
                        refreshed = self.get_search(search_id, include_responses=True)
                        responses = refreshed.get("responses") or []
                    except SlskdError:
                        pass
                if not responses:
                    print(
                        f"[soulseek] Search complete but returned no responses "
                        f"(fileCount={state.get('fileCount')}, "
                        f"responseCount={state.get('responseCount')})"
                    )

            return rank_files(
                self.files_from_responses(responses),
                query=text,
                prefer_lossless=prefer_lossless,
                min_bitrate=min_bitrate,
            )
        finally:
            if search_id:
                self.delete_search(search_id)

    # ------------------------------------------------------------------
    # Transfers
    # ------------------------------------------------------------------

    def enqueue_downloads(self, username: str, files: Iterable[dict]) -> None:
        body = [
            {"filename": item.get("filename", ""), "size": int(item.get("size", 0) or 0)}
            for item in files
            if item.get("filename")
        ]
        if not body:
            return
        self._request(
            "POST", f"/api/v0/transfers/downloads/{urllib.parse.quote(username, safe='')}",
            body=body, timeout=20,
        )

    def downloads(self) -> list:
        return self._request("GET", "/api/v0/transfers/downloads", timeout=20) or []

    def cancel_user_downloads(self, username: str) -> None:
        try:
            self._request(
                "DELETE",
                f"/api/v0/transfers/downloads/{urllib.parse.quote(username, safe='')}",
                timeout=10,
            )
        except SlskdError as exc:
            print(f"[soulseek] Could not cancel downloads for {username}: {exc}")

    @staticmethod
    def iter_transfers(downloads) -> Iterable[dict]:
        """Yield every transfer from the grouped ``/transfers/downloads`` reply."""
        for user in downloads or []:
            for directory in user.get("directories") or []:
                for transfer in directory.get("files") or []:
                    transfer.setdefault("username", user.get("username", ""))
                    yield transfer

    @staticmethod
    def transfer_state(transfer: dict) -> str:
        """Return a normalised lower-case state string."""
        state = transfer.get("state", "")
        if isinstance(state, (list, tuple)):
            return ", ".join(str(part) for part in state).lower()
        return str(state).lower()

    @staticmethod
    def transfer_percent(transfer: dict) -> float:
        percent = transfer.get("percentComplete")
        if percent is not None:
            try:
                return max(0.0, min(100.0, float(percent)))
            except (TypeError, ValueError):
                pass
        size = float(transfer.get("size", 0) or 0)
        transferred = float(transfer.get("bytesTransferred", 0) or 0)
        if size > 0:
            return max(0.0, min(100.0, transferred / size * 100.0))
        return 0.0
