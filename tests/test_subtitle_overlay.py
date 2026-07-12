import unittest
from pathlib import Path

from tests.creating_narrated_ppt_videos_imports import render_subtitle_overlay


class SubtitleOverlayTests(unittest.TestCase):
    def test_transparent_subtitle_is_bottom_centered(self):
        font = Path("/System/Library/Fonts/STHeiti Medium.ttc")
        if not font.exists():
            self.skipTest("macOS CJK font unavailable")
        image = render_subtitle_overlay.render_subtitle_frame(
            "同步字幕", font, width=640, height=360, font_size=28, bottom_margin=20
        )
        alpha = image.getchannel("A")
        bbox = alpha.getbbox()
        self.assertEqual(image.mode, "RGBA")
        self.assertGreater(bbox[1], 180)
        self.assertAlmostEqual((bbox[0] + bbox[2]) / 2, 320, delta=3)


if __name__ == "__main__":
    unittest.main()
