import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

_TEST_HOME = tempfile.mkdtemp(prefix="gui-tests-home-")
os.environ["HOME"] = _TEST_HOME
os.environ["XDG_CONFIG_HOME"] = os.path.join(_TEST_HOME, "config")
os.environ["XDG_DATA_HOME"] = os.path.join(_TEST_HOME, "data")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from models import DownloadConfig
from utils import media_finalizer, metadata_enricher_utils as mex
from utils.metadata_enricher_utils import EnrichedMetadata
from utils.track_number_utils import read_track_number


_MB_RELEASE = {
    "id": "rel1",
    "title": "Discovery",
    "media": [
        {
            "position": 1,
            "track-count": 14,
            "tracks": [
                {"number": "1", "recording": {"id": "other"}},
                {"number": "5", "recording": {"id": "rec1"}},
            ],
        },
        {
            "position": 2,
            "track-count": 10,
            "tracks": [
                {"number": "3", "recording": {"id": "rec-disc2"}},
            ],
        },
    ],
}

_MB_SEARCH = {
    "recordings": [
        {
            "id": "rec1",
            "title": "One More Time",
            "score": 100,
            "artist-credit": [{"name": "Daft Punk"}],
            "releases": [
                {
                    "id": "rel1",
                    "title": "Discovery",
                    "date": "2001-03-12",
                    "track-offset": 0,
                    "track-count": 14,
                    "release-group": {
                        "id": "rg1",
                        "primary-type": "Album",
                        "artist-credit": [{"name": "Daft Punk"}],
                    },
                }
            ],
        }
    ]
}


class MusicBrainzTrackTests(unittest.TestCase):
    def test_track_position_comes_from_release_recordings(self):
        with mock.patch.object(
            mex, "_request", return_value=json.dumps(_MB_RELEASE).encode()
        ):
            self.assertEqual(
                mex._get_mb_track_position("rec1", "rel1"), ("5", "14")
            )
            self.assertEqual(
                mex._get_mb_track_position("rec-disc2", "rel1"), ("3", "10")
            )
            self.assertEqual(mex._get_mb_track_position("missing", "rel1"), ("", ""))

    def test_candidates_use_real_track_position_not_track_offset(self):
        def fake_request(url, timeout=10):
            if "/ws/2/recording?" in url:
                return json.dumps(_MB_SEARCH).encode()
            if "/ws/2/release/rel1?" in url:
                return json.dumps(_MB_RELEASE).encode()
            return None

        with mock.patch.object(mex, "_request", side_effect=fake_request):
            results = mex.search_metadata_candidates(
                "Daft Punk", "One More Time", "Discovery", limit=1
            )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["track_number"], "5")
        self.assertEqual(results[0]["total_tracks"], "14")

    def test_enrichment_uses_release_track_position(self):
        def fake_request(url, timeout=10):
            if "/ws/2/recording?" in url:
                return json.dumps(_MB_SEARCH).encode()
            if "/ws/2/release/rel1?" in url:
                return json.dumps(_MB_RELEASE).encode()
            if "itunes.apple.com/search" in url:
                return b'{"results": []}'
            return None

        infos = {
            "title": "Daft Punk - One More Time",
            "artists": ["Daft Punk"],
            "track": "One More Time",
            "album": "Discovery",
            "release_year": 2001,
            "duration": 320,
        }
        with mock.patch.object(mex, "_request", side_effect=fake_request), \
                mock.patch.object(mex, "fetch_lyrics", return_value=(None, None)):
            enriched = mex.enrich_metadata(infos)
        self.assertIsNotNone(enriched)
        self.assertEqual(enriched.track_number, "5")
        self.assertEqual(enriched.total_tracks, "14")


class ITunesTrackTests(unittest.TestCase):
    def test_enrichment_uses_itunes_track_number_and_total(self):
        song = {
            "artistName": "smush",
            "trackName": "milkweed butterfly",
            "collectionName": "milkweed butterfly - Single",
            "primaryGenreName": "Alternative",
            "trackNumber": 1,
            "trackCount": 1,
            "releaseDate": "2026-01-01T00:00:00Z",
            "trackId": 6808042785,
            "artworkUrl100": "",
        }

        def fake_request(url, timeout=10):
            if "itunes.apple.com/search" in url:
                query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                if query.get("entity") == ["song"]:
                    return json.dumps({"results": [song]}).encode()
                return b'{"results": []}'
            if "/ws/2/recording?" in url:
                return b'{"recordings": []}'
            return None

        infos = {
            "title": "smush - milkweed butterfly",
            "artists": ["smush"],
            "track": "milkweed butterfly",
            "album": "milkweed butterfly",
            "release_year": 2026,
            "duration": 182,
        }
        with mock.patch.object(mex, "_request", side_effect=fake_request), \
                mock.patch.object(mex, "fetch_lyrics", return_value=(None, None)):
            enriched = mex.enrich_metadata(infos)
        self.assertIsNotNone(enriched)
        self.assertEqual(enriched.track_number, "1")
        self.assertEqual(enriched.total_tracks, "1")
        self.assertEqual(enriched.genre, "Alternative")

    def test_itunes_wrong_album_is_rejected_for_track_info(self):
        songs = [
            {
                "artistName": "smush",
                "trackName": "milkweed butterfly",
                "collectionName": "Totally Different Compilation",
                "primaryGenreName": "Alternative",
                "trackNumber": 7,
                "trackCount": 20,
                "artworkUrl100": "",
            }
        ]
        with mock.patch.object(
            mex, "_request", return_value=json.dumps({"results": songs}).encode()
        ):
            self.assertIsNone(mex.fetch_cover_art_itunes("smush", "milkweed butterfly", "milkweed butterfly"))
            self.assertIsNone(mex._itunes_last_track_number)
            self.assertIsNone(mex._itunes_last_total_tracks)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not installed")
class EnrichedTagsTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.work, ignore_errors=True)

    def _make_opus(self):
        path = os.path.join(self.work, "smush - milkweed butterfly.opus")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "sine=frequency=440:duration=1", "-c:a", "libopus", path],
            check=True,
        )
        return path

    def test_finalize_enrichment_writes_opus_track_total_and_renames(self):
        src = self._make_opus()
        out = tempfile.mkdtemp(dir=self.work)
        config = DownloadConfig(
            output_directory=out,
            file_format="original",
            output_template="{tracknumber_02} - {artist} - {title}",
            enrich_metadata=True,
        )
        enriched = EnrichedMetadata(
            album="milkweed butterfly",
            track_number="1",
            total_tracks="1",
            date="2026",
            genre="Alternative",
        )
        info = {
            "title": "smush - milkweed butterfly",
            "artists": ["smush"],
            "track": "milkweed butterfly",
            "album": "milkweed butterfly",
            "release_year": 2026,
            "duration": 1,
        }
        with mock.patch.object(media_finalizer, "enrich_metadata", return_value=enriched):
            final = media_finalizer.finalize_media(src, info, config)

        self.assertIsNotNone(final)
        self.assertTrue(os.path.basename(final).startswith("01 - smush - milkweed butterfly"))
        from mutagen.oggopus import OggOpus
        audio = OggOpus(final)
        self.assertEqual(read_track_number(audio), ("1", "1"))
        self.assertEqual(audio.tags.get("genre"), ["Alternative"])

    def test_apply_enriched_mp4_writes_track_total(self):
        from mutagen.mp4 import MP4
        from utils.metadata_enricher_utils import apply_enriched_metadata_mp4

        path = os.path.join(self.work, "test.m4a")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "sine=frequency=440:duration=1", "-c:a", "aac", path],
            check=True,
        )
        apply_enriched_metadata_mp4(
            path,
            EnrichedMetadata(
                album="Album",
                album_artist="Artist",
                track_number="5",
                total_tracks="12",
                date="2026",
                genre="Rock",
                lyrics="hello",
            ),
        )
        audio = MP4(path)
        self.assertEqual(read_track_number(audio), ("5", "12"))
        self.assertEqual(audio.tags.get("\xa9alb"), ["Album"])
        self.assertEqual(audio.tags.get("\xa9lyr"), ["hello"])

    def test_identify_apply_writes_opus_track_total(self):
        from mutagen.oggopus import OggOpus
        from views.files_tab.identify import FilesIdentifyMixin

        path = self._make_opus()

        class Dummy:
            def _invalidate_multi_cache(self, paths):
                pass

            def _show_file_detail(self, filepath):
                pass

            def refresh_files_list(self):
                pass

        FilesIdentifyMixin._apply_metadata_result(
            Dummy(),
            path,
            {
                "title": "milkweed butterfly",
                "artist": "smush",
                "album": "milkweed butterfly - Single",
                "date": "2026",
                "genre": "Alternative",
                "track_number": "1",
                "total_tracks": "1",
            },
        )
        audio = OggOpus(path)
        self.assertEqual(read_track_number(audio), ("1", "1"))
        self.assertEqual(audio.tags.get("artist"), ["smush"])


if __name__ == "__main__":
    unittest.main()
