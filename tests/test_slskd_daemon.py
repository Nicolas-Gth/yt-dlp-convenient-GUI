import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import soulseek.daemon as daemon_module
from utils import slskd_utils, startup_utils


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

    def _fake_binary(self, version):
        path = slskd_utils.binary_path(version, data_dir=self.data_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fake")
        return path

    def test_startup_check_detects_missing_outdated_and_installed(self):
        original = slskd_utils.get_data_dir
        slskd_utils.get_data_dir = lambda: self.data_dir
        try:
            missing = startup_utils.check_slskd()
            self.assertFalse(missing.ok)
            self.assertEqual(missing.status, "missing")

            self._fake_binary("0.25.0")
            outdated = startup_utils.check_slskd()
            self.assertFalse(outdated.ok)
            self.assertEqual(outdated.status, "outdated")
            self.assertEqual(outdated.version, "0.25.0")

            self._fake_binary(slskd_utils.PINNED_VERSION)
            installed = startup_utils.check_slskd()
            self.assertTrue(installed.ok)
            self.assertEqual(installed.status, "installed")
            self.assertEqual(installed.version, slskd_utils.PINNED_VERSION)
        finally:
            slskd_utils.get_data_dir = original

    def test_startup_checks_include_slskd(self):
        original = slskd_utils.get_data_dir
        slskd_utils.get_data_dir = lambda: self.data_dir
        try:
            report = startup_utils.run_all_checks()
            names = [component.name for component in report.components]
            self.assertIn("slskd", names)
        finally:
            slskd_utils.get_data_dir = original


if __name__ == "__main__":
    unittest.main()
