import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soulseek.models import SoulseekFile
from soulseek.search import (
    build_selection_info,
    group_by_folder,
    parse_filename,
    rank_files,
)


class ParseFilenameTests(unittest.TestCase):
    def test_track_artist_title_album(self):
        parsed = parse_filename(r"Music\Artist Name\Album (2005)\01 - Song Title.flac")
        self.assertEqual(parsed["artist"], "Artist Name")
        self.assertEqual(parsed["title"], "Song Title")
        self.assertEqual(parsed["album"], "Album")
        self.assertEqual(parsed["track_number"], 1)
        self.assertEqual(parsed["year"], "2005")

    def test_artist_from_filename(self):
        parsed = parse_filename("Daft Punk - One More Time.mp3")
        self.assertEqual(parsed["artist"], "Daft Punk")
        self.assertEqual(parsed["title"], "One More Time")

    def test_folder_artist_when_missing(self):
        parsed = parse_filename(r"Music\Daft Punk\Discovery\07 - Something.flac")
        self.assertEqual(parsed["artist"], "Daft Punk")
        self.assertEqual(parsed["album"], "Discovery")
        self.assertEqual(parsed["track_number"], 7)

    def test_non_audio_and_generic_folders(self):
        parsed = parse_filename(r"Downloads\Music\Cover.jpg")
        self.assertEqual(parsed["album"], "")


class RankingTests(unittest.TestCase):
    def _file(self, **kwargs):
        defaults = dict(username="peer", filename=r"Music\Artist\Album\01 - Song.flac",
                        size=100, length=200)
        defaults.update(kwargs)
        return SoulseekFile(**defaults)

    def test_lossless_preferred(self):
        flac = self._file(filename=r"Music\Artist\Album\01 - Song.flac", bitrate=1000)
        mp3 = self._file(username="other", filename=r"Music\Artist\Album\01 - Song.mp3",
                         bitrate=320)
        ranked = rank_files([mp3, flac], "Artist Song")
        self.assertTrue(ranked[0].lossless)
        self.assertEqual(ranked[0].title, "Song")

    def test_min_bitrate_filters_lossy(self):
        low = self._file(filename=r"Music\Artist\Album\01 - Song.mp3", bitrate=128)
        ranked = rank_files([low], "Artist", min_bitrate=192)
        self.assertEqual(ranked, [])

    def test_locked_files_are_dropped(self):
        locked = self._file(locked=True)
        self.assertEqual(rank_files([locked], "Artist"), [])

    def test_free_slot_scores_higher(self):
        slow = self._file(username="slow", has_free_slot=False, queue_length=30)
        fast = self._file(username="fast", has_free_slot=True)
        ranked = rank_files([slow, fast], "Artist")
        self.assertEqual(ranked[0].username, "fast")


class GroupingTests(unittest.TestCase):
    def test_group_by_peer_and_folder(self):
        files = [
            SoulseekFile(username="a", filename=r"Music\Artist\Album\01 - One.flac"),
            SoulseekFile(username="a", filename=r"Music\Artist\Album\02 - Two.flac"),
            SoulseekFile(username="a", filename=r"Music\Artist\Other\01 - X.flac"),
            SoulseekFile(username="b", filename=r"Music\Artist\Album\01 - One.flac"),
        ]
        groups = group_by_folder(files)
        self.assertEqual(len(groups), 3)
        album = max(groups, key=lambda g: len(g.files))
        self.assertEqual(len(album.files), 2)
        self.assertEqual([f.track_number for f in album.sorted_files()], [1, 2])

    def test_selection_info_shape(self):
        files = [
            SoulseekFile(username="a", filename=r"Music\Artist\Album\02 - Two.flac",
                         bitrate=320, length=180),
            SoulseekFile(username="a", filename=r"Music\Artist\Album\01 - One.flac",
                         bitrate=320, length=170),
        ]
        ranked = rank_files(files, "Artist")
        info = build_selection_info([f.as_selection() for f in ranked])
        self.assertEqual(info["playlist_count"], 2)
        first = info["entries"][0]
        for key in ("title", "track", "artist", "album", "duration", "soulseek"):
            self.assertIn(key, first)
        self.assertEqual(first["duration"], ranked[0].length)


if __name__ == "__main__":
    unittest.main()
