import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtGui import QColor

from utils.theme_utils import _contrast_text_color, _parse_rgb


class SystemAccentParsingTests(unittest.TestCase):
    def test_parse_kde_rgb_triplet(self):
        color = _parse_rgb("255,170,0")
        self.assertEqual((color.red(), color.green(), color.blue()), (255, 170, 0))

    def test_parse_hex_color(self):
        color = _parse_rgb("#3584e4")
        self.assertEqual(color.name(), "#3584e4")

    def test_invalid_values_are_rejected(self):
        self.assertIsNone(_parse_rgb(""))
        self.assertIsNone(_parse_rgb("300,0,0"))
        self.assertIsNone(_parse_rgb("nope"))

    def test_contrast_text_is_readable(self):
        for bg in ("#3584e4", "#ffaa00", "#1b1b1b", "#f5f5f5"):
            text = _contrast_text_color(QColor(bg))
            self.assertIn(text, ("#ffffff", "#14100c"))


if __name__ == "__main__":
    unittest.main()
