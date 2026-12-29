import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soulseek.client import SlskdClient


class _State:
    polls = 0
    deleted = []


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/v0/application"):
            self._json(200, {"version": "test"})
        elif self.path.startswith("/api/v0/server"):
            self._json(200, {"isConnected": True, "isLoggedIn": True, "username": "tester"})
        elif self.path.startswith("/api/v0/searches/"):
            _State.polls += 1
            responses = [{
                "username": "peer1",
                "hasFreeUploadSlot": True,
                "uploadSpeed": 1000000,
                "queueLength": 0,
                "files": [
                    {"filename": "Music\\Artist\\Album\\01 - One.flac",
                     "size": 1000, "bitRate": 1000, "length": 200},
                    {"filename": "Music\\Artist\\Album\\cover.jpg", "size": 10},
                ],
            }]
            self._json(200, {
                "id": "s1",
                "isComplete": _State.polls > 1,
                "fileCount": 1,
                "responses": responses,
            })
        elif self.path.startswith("/api/v0/transfers/downloads"):
            self._json(200, [{
                "username": "peer1",
                "directories": [{
                    "directory": "Music\\Artist\\Album",
                    "files": [
                        {"id": "t1", "filename": "Music\\Artist\\Album\\01 - One.flac",
                         "size": 1000, "bytesTransferred": 500, "state": "InProgress"},
                        {"id": "t2", "filename": "Music\\Artist\\Album\\02 - Two.flac",
                         "size": 1000, "bytesTransferred": 1000,
                         "state": "Completed, Succeeded"},
                    ],
                }],
            }])
        else:
            self._json(404, {"detail": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length) if length else b""
        self.last_body = body
        if self.path.startswith("/api/v0/searches"):
            _State.polls = 0
            self._json(200, {"id": "s1", "isComplete": False})
        elif self.path.startswith("/api/v0/transfers/downloads"):
            if self.headers.get("X-API-Key") != "secret":
                self._json(401, {"detail": "bad key"})
                return
            self.send_response(201)
            self.end_headers()
        else:
            self._json(404, {"detail": "not found"})

    def do_DELETE(self):
        if self.path.startswith("/api/v0/searches/"):
            _State.deleted.append(self.path.rsplit("/", 1)[-1])
        self.send_response(204)
        self.end_headers()


class SlskdClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_application_and_login_state(self):
        client = SlskdClient(self.base, "secret")
        self.assertTrue(client.is_ready())
        state = client.server()
        self.assertTrue(state["isLoggedIn"])
        waited = client.wait_for_login(timeout=1)
        self.assertTrue(waited["isLoggedIn"])

    def test_server_state_nested_shape(self):
        # slskd >= 0.26 nests flags under "server" and account under "user".
        original = _Handler.do_GET

        def nested_get(handler):
            if handler.path.startswith("/api/v0/server"):
                handler._json(200, {
                    "server": {"isConnected": True, "isLoggedIn": True},
                    "user": {"username": "HubertusCervus"},
                })
            else:
                original(handler)

        _Handler.do_GET = nested_get
        try:
            client = SlskdClient(self.base, "secret")
            state = client.server()
            self.assertTrue(state["isConnected"])
            self.assertTrue(state["isLoggedIn"])
            self.assertEqual(state["username"], "HubertusCervus")
        finally:
            _Handler.do_GET = original

    def test_search_filters_non_audio_and_polls(self):
        _State.deleted.clear()
        client = SlskdClient(self.base, "secret")
        files = client.search_files("Artist", max_wait=5)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].title, "One")
        self.assertEqual(files[0].album, "Album")
        self.assertIn("s1", _State.deleted)

    def test_transfer_helpers(self):
        client = SlskdClient(self.base, "secret")
        downloads = client.downloads()
        transfers = list(client.iter_transfers(downloads))
        self.assertEqual(len(transfers), 2)
        self.assertEqual(client.transfer_state(transfers[0]), "inprogress")
        self.assertAlmostEqual(client.transfer_percent(transfers[0]), 50.0)
        self.assertIn("succeeded", client.transfer_state(transfers[1]))

    def test_bad_api_key(self):
        from soulseek.client import SlskdAuthError

        client = SlskdClient(self.base, "wrong")
        with self.assertRaises(SlskdAuthError):
            client.enqueue_downloads("peer1", [{"filename": "x", "size": 1}])


if __name__ == "__main__":
    unittest.main()
