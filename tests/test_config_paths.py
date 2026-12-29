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


class MigrationTests(unittest.TestCase):
    def test_legacy_app_directory_is_moved_once(self):
        import unittest.mock as mock
        from utils import config_paths

        root = Path(tempfile.mkdtemp())
        legacy = root / config_paths.LEGACY_APP_DIR_NAME
        legacy.mkdir()
        (legacy / "settings.txt").write_text("keep me", encoding="utf-8")

        with mock.patch.object(config_paths, "_config_base", return_value=root):
            migrated = config_paths.get_config_dir()
            self.assertEqual(migrated, root / config_paths.APP_DIR_NAME)
            self.assertFalse(legacy.exists())
            self.assertEqual((migrated / "settings.txt").read_text(encoding="utf-8"), "keep me")
            # A second call must be a no-op
            self.assertEqual(config_paths.get_config_dir(), migrated)

    def test_legacy_config_file_is_renamed(self):
        import unittest.mock as mock
        from utils import settings_utils

        root = Path(tempfile.mkdtemp())
        legacy = root / settings_utils.LEGACY_CONFIG_FILE_NAME
        legacy.write_text('{"language": "fr"}', encoding="utf-8")

        with mock.patch.object(settings_utils, "get_config_dir", return_value=root), \
             mock.patch.object(settings_utils, "migrate_legacy_file", return_value=False):
            manager = settings_utils.SettingsManager()

        self.assertEqual(manager.config_file, root / settings_utils.CONFIG_FILE_NAME)
        self.assertTrue(manager.config_file.is_file())
        self.assertFalse(legacy.exists())
        self.assertEqual(manager.config_file.read_text(encoding="utf-8"), '{"language": "fr"}')


if __name__ == "__main__":
    unittest.main()
