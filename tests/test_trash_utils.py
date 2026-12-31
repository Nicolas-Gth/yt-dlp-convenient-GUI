import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from utils.trash_utils import TrashUnavailableError, move_to_trash


class TrashUtilsTests(unittest.TestCase):
    def test_move_to_trash_uses_send2trash(self):
        fake = types.ModuleType("send2trash")
        fake.send2trash = mock.Mock()
        with mock.patch.dict(sys.modules, {"send2trash": fake}):
            move_to_trash(Path("/tmp/song.mp3"))
        fake.send2trash.assert_called_once_with("/tmp/song.mp3")

    def test_move_to_trash_propagates_errors(self):
        fake = types.ModuleType("send2trash")
        fake.send2trash = mock.Mock(side_effect=PermissionError("denied"))
        with mock.patch.dict(sys.modules, {"send2trash": fake}):
            with self.assertRaises(PermissionError):
                move_to_trash("/tmp/song.mp3")

    def test_missing_send2trash_raises_trash_unavailable(self):
        with mock.patch.dict(sys.modules, {"send2trash": None}):
            with self.assertRaises(TrashUnavailableError):
                move_to_trash("/tmp/song.mp3")


if __name__ == "__main__":
    unittest.main()
