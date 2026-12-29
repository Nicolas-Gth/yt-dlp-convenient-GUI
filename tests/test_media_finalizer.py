import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Keep the settings manager away from the real user configuration.
os.environ["HOME"] = tempfile.mkdtemp(prefix="gui-tests-home-")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from models import DownloadConfig
from utils.ffmpeg_utils import normalize_audio, probe_audio_params
from utils.media_finalizer import finalize_media, read_source_tags
from utils.track_number_utils import read_track_number


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


@unittest.skipUnless(_ffmpeg_available(), "ffmpeg/ffprobe not installed")
class MediaFinalizerTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp()
        self.out = tempfile.mkdtemp()
        self.src = os.path.join(self.work, "01 - First.flac")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "sine=frequency=440:duration=1", self.src],
            check=True,
        )
        from mutagen.flac import FLAC

        audio = FLAC(self.src)
        audio["artist"] = ["Test Artist"]
        audio["album"] = ["Test Album"]
        audio["title"] = ["First"]
        audio["date"] = ["2004"]
        audio["genre"] = ["Rock"]
        audio["tracknumber"] = ["1"]
        audio["tracktotal"] = ["10"]
        audio.save()

    def test_original_format_preserves_tags_and_template(self):
        config = DownloadConfig(
            output_directory=self.out,
            file_format="original",
            output_template="{artist}/{album}/{tracknumber} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src, {"title": "01 - First.flac", "duration": 1}, config,
            preserve_source_tags=True,
        )
        self.assertIsNotNone(final)
        self.assertTrue(os.path.isfile(final))
        self.assertTrue(final.endswith("1 - First.flac"))
        tags = read_source_tags(final)
        self.assertEqual(tags["artist"], "Test Artist")
        self.assertEqual(tags["album"], "Test Album")
        self.assertEqual(tags["track_number"], "1")
        self.assertEqual(tags["total_tracks"], "10")

    def test_single_selection_does_not_override_tagged_total(self):
        config = DownloadConfig(
            output_directory=self.out,
            file_format="original",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src,
            {"title": "01 - First.flac", "duration": 1,
             "tracknumber": 1, "track_total": 1},
            config,
            preserve_source_tags=True,
        )
        tags = read_source_tags(final)
        self.assertEqual(tags["track_number"], "1")
        self.assertEqual(tags["total_tracks"], "10")

    def test_mp3_conversion_keeps_source_metadata(self):
        config = DownloadConfig(
            output_directory=self.out,
            file_format="mp3",
            bitrate="best",
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src, {"title": "01 - First.flac", "duration": 1}, config,
            preserve_source_tags=True,
        )
        self.assertIsNotNone(final)
        self.assertTrue(final.endswith(".mp3"))
        from mutagen.id3 import ID3

        tags = ID3(final)
        self.assertEqual(str(tags["TPE1"]), "Test Artist")
        self.assertEqual(str(tags["TIT2"]), "First")
        self.assertEqual(str(tags["TALB"]), "Test Album")
        self.assertEqual(str(tags["TDRC"]), "2004")
        self.assertEqual(read_track_number(tags), ("1", "10"))

    def test_conversion_prefers_embedded_tags_over_parsed_metadata(self):
        config = DownloadConfig(
            output_directory=self.out,
            file_format="mp3",
            bitrate="best",
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src,
            {
                "title": "Wrong Artist - Wrong Title",
                "artist": "Wrong Artist",
                "track": "Wrong Title",
                "album": "Wrong Album",
                "tracknumber": 99,
                "track_total": 99,
                "duration": 1,
            },
            config,
            preserve_source_tags=True,
        )
        self.assertIsNotNone(final)
        from mutagen.id3 import ID3

        tags = ID3(final)
        self.assertEqual(str(tags["TPE1"]), "Test Artist")
        self.assertEqual(str(tags["TIT2"]), "First")
        self.assertEqual(str(tags["TALB"]), "Test Album")
        self.assertEqual(read_track_number(tags), ("1", "10"))

    def test_flac_to_opus_reencodes_audio(self):
        config = DownloadConfig(
            output_directory=self.out,
            file_format="opus",
            bitrate="best",
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src, {"title": "01 - First.flac", "duration": 1}, config,
            preserve_source_tags=True,
        )
        self.assertIsNotNone(final)
        self.assertTrue(final.endswith(".opus"))
        from mutagen.oggopus import OggOpus

        audio = OggOpus(final)
        self.assertGreater(audio.info.length, 0)
        self.assertEqual(audio["artist"], ["Test Artist"])
        self.assertEqual(audio["title"], ["First"])

    def test_original_mp3_is_normalized_in_place(self):
        mp3_path = os.path.join(self.work, "same-format.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "sine=frequency=330:duration=1", mp3_path],
            check=True,
        )
        from mutagen.id3 import ID3, TIT2, TPE1
        tags = ID3(mp3_path)
        tags.add(TPE1(encoding=3, text=["Same Artist"]))
        tags.add(TIT2(encoding=3, text=["Same Title"]))
        tags.save(mp3_path)

        summaries = []
        config = DownloadConfig(
            output_directory=self.out,
            file_format="original",
            normalize_volume=True,
            normalize_target=-14.0,
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            mp3_path, {"title": "same-format.mp3", "duration": 1}, config,
            on_track_summary=summaries.append, preserve_source_tags=True,
        )
        self.assertIsNotNone(final)
        self.assertTrue(final.endswith(".mp3"))
        self.assertIsNotNone(summaries[0]["volume"])
        tags = ID3(final)
        self.assertEqual(str(tags["TPE1"]), "Same Artist")
        self.assertEqual(str(tags["TIT2"]), "Same Title")

    def test_normalization_preserves_flac_rate_and_depth(self):
        src = os.path.join(self.work, "hires.flac")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "sine=frequency=440:duration=1", "-ar", "48000",
             "-sample_fmt", "s32", src],
            check=True,
        )
        out = os.path.join(self.work, "hires-normalized.flac")
        self.assertTrue(normalize_audio(src, out, -14.0))
        rate, bits = probe_audio_params(out)
        self.assertEqual(rate, 48000)
        self.assertEqual(bits, 24)

    def test_track_summary_keeps_source_id(self):
        summaries = []
        config = DownloadConfig(
            output_directory=self.out,
            file_format="original",
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        finalize_media(
            self.src,
            {"id": "soulseek:peer:file.flac", "title": "01 - First.flac",
             "duration": 1},
            config,
            on_track_summary=summaries.append,
            preserve_source_tags=True,
        )
        self.assertEqual(summaries[0]["id"], "soulseek:peer:file.flac")

    def test_prefetched_cover_is_embedded(self):
        cover_path = os.path.join(self.work, "prefetched.png")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "color=c=blue:s=32x32:d=1", "-frames:v", "1", cover_path],
            check=True,
        )
        with open(cover_path, "rb") as handle:
            cover_data = handle.read()

        config = DownloadConfig(
            output_directory=self.out,
            file_format="original",
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src,
            {"title": "01 - First.flac", "duration": 1,
             "artist": "Test Artist", "album": "Test Album",
             "track": "First", "cover_data": cover_data},
            config,
            preserve_source_tags=True,
        )
        self.assertTrue(read_source_tags(final)["has_cover"])

    def test_cover_is_reembedded_after_conversion(self):
        from mutagen.flac import FLAC, Picture

        cover_path = os.path.join(self.work, "cover.png")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi",
             "-i", "color=c=red:s=16x16:d=1", "-frames:v", "1", cover_path],
            check=True,
        )
        with open(cover_path, "rb") as handle:
            cover_data = handle.read()

        audio = FLAC(self.src)
        picture = Picture()
        picture.type = 3
        picture.mime = "image/png"
        picture.desc = "Cover"
        picture.data = cover_data
        audio.add_picture(picture)
        audio.save()

        config = DownloadConfig(
            output_directory=self.out,
            file_format="mp3",
            bitrate="best",
            output_template="{artist} - {title}",
            preserve_source_tags=True,
        )
        final = finalize_media(
            self.src, {"title": "01 - First.flac", "duration": 1}, config,
            preserve_source_tags=True,
        )
        from mutagen.id3 import ID3

        tags = ID3(final)
        apics = tags.getall("APIC")
        self.assertTrue(apics)
        self.assertEqual(apics[0].data, cover_data)


if __name__ == "__main__":
    unittest.main()
