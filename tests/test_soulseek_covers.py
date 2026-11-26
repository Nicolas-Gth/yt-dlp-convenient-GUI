import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from controllers.soulseek_controller import SoulseekController
import controllers.soulseek_controller as controller_module
from models import DownloadConfig
from soulseek.models import SoulseekFile


class SoulseekCoverTests(unittest.TestCase):
    def test_cover_key_groups_album_tracks(self):
        first = SoulseekController._cover_key("Artist", "Album", "One")
        second = SoulseekController._cover_key("artist", "album", "Two")
        self.assertEqual(first, second)

        single = SoulseekController._cover_key("Artist", "", "One")
        other = SoulseekController._cover_key("Artist", "", "Two")
        self.assertNotEqual(single, other)

    def test_prepare_prefetches_cover_once_per_album(self):
        calls = []
        cover = b"\xff\xd8fake-jpeg"
        release = threading.Event()

        def fake_find_cover(artist, album, title):
            calls.append((artist, album, title))
            return cover

        original = controller_module.find_cover
        controller_module.find_cover = fake_find_cover
        try:
            controller = SoulseekController(lambda: {})
            controller.set_cover_callback(lambda key, data: release.set())
            selection = [
                SoulseekFile(username="peer", filename=r"M\A\Al\01 - One.flac").as_selection(),
                SoulseekFile(username="peer", filename=r"M\A\Al\02 - Two.flac").as_selection(),
            ]
            config = DownloadConfig(source="soulseek", soulseek_selection=selection)
            info = controller.prepare(config)
            self.assertTrue(release.wait(5))

            self.assertEqual(len(calls), 1)
            self.assertTrue(all(entry.get("cover_data") == cover for entry in info["entries"]))

            # A second prepare with the same album must reuse the cache.
            controller.prepare(config)
            self.assertEqual(len(calls), 1)
        finally:
            controller_module.find_cover = original


if __name__ == "__main__":
    unittest.main()
