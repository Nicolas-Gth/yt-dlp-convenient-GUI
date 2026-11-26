import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from utils.config_paths import ensure_dir, harden_file, migrate_legacy_file


class ConfigPathsTests(unittest.TestCase):
    def test_migrate_legacy_file_copies_once(self):
        root = Path(tempfile.mkdtemp())
        legacy = root / "legacy.json"
        target = root / "config" / "settings.json"
        legacy.write_text('{"language": "fr"}', encoding="utf-8")

        self.assertTrue(migrate_legacy_file(legacy, target))
        self.assertEqual(target.read_text(encoding="utf-8"), '{"language": "fr"}')
        self.assertTrue(legacy.exists(), "the legacy file must be kept as a backup")
        self.assertFalse(migrate_legacy_file(legacy, target))

    def test_private_permissions_on_posix(self):
        if os.name != "posix":
            self.skipTest("POSIX permissions only")
        directory = ensure_dir(Path(tempfile.mkdtemp()) / "private")
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        path = directory / "secret.json"
        path.write_text("{}", encoding="utf-8")
        harden_file(path)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
