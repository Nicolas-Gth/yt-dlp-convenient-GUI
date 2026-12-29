import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import soulseek.daemon as daemon_module


class SlskdDaemonConfigTests(unittest.TestCase):
    def setUp(self):
        self.data_dir = Path(tempfile.mkdtemp())
        self._original = daemon_module.get_data_dir
        daemon_module.get_data_dir = lambda: self.data_dir

    def tearDown(self):
        daemon_module.get_data_dir = self._original

    def test_config_never_contains_credentials(self):
        share_dir = self.data_dir / "music"
        share_dir.mkdir()
        daemon = daemon_module.SlskdDaemon({
            "soulseek_username": "my-user",
            "soulseek_password": "super-secret",
            "soulseek_share_enabled": True,
            "soulseek_share_dir": str(share_dir),
        })
        daemon.port = 51234
        daemon.api_key = "k" * 32
        daemon._write_config()

        content = daemon.config_file.read_text(encoding="utf-8")
        self.assertNotIn("super-secret", content)
        self.assertNotIn("my-user", content)
        self.assertIn("127.0.0.1", content)
        self.assertIn("51234", content)
        self.assertIn(str(share_dir.resolve()), content)
        self.assertIn("api_keys", content)
        # GET /api/v0/server requires the administrator role in slskd >= 0.26.
        self.assertIn("role: administrator", content)
        # The sidecar must not expose slskd's default HTTPS port on all interfaces.
        self.assertIn("https:\n    disabled: true", content)

    def test_state_roundtrip(self):
        daemon = daemon_module.SlskdDaemon({"soulseek_username": "user"})
        daemon.port = 1234
        daemon.api_key = "secret"
        daemon._save_state()
        state = json.loads(daemon.state_file.read_text(encoding="utf-8"))
        self.assertEqual(state["port"], 1234)
        self.assertEqual(state["api_key"], "secret")
        self.assertEqual(state["username"], "user")

    def test_platform_fragment_is_supported(self):
        fragment = daemon_module._platform_fragment()
        self.assertTrue(any(fragment.endswith(arch) for arch in ("x64", "arm64", "arm")))


if __name__ == "__main__":
    unittest.main()
