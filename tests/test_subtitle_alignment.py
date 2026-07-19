import unittest

from tests.creating_narrated_ppt_videos_imports import subtitle_alignment


class SubtitleAlignmentTests(unittest.TestCase):
    def test_aligns_original_script_to_word_timestamps(self):
        words = [
            {"word": "大家好", "start": 0.1, "end": 0.9},
            {"word": "介绍", "start": 1.0, "end": 1.5},
            {"word": "VLA", "start": 1.6, "end": 2.1},
            {"word": "模型", "start": 2.2, "end": 2.8},
        ]
        result = subtitle_alignment.align_script(
            "大家好，介绍 VLA 模型。", words, audio_duration=3.0, minimum_coverage=0.9
        )
        self.assertGreaterEqual(result.coverage, 0.9)
        self.assertTrue(result.cues)
        self.assertEqual("".join(cue.text.replace("\n", "") for cue in result.cues), "大家好，介绍 VLA 模型。")
        self.assertLessEqual(result.cues[-1].end, 3.0)
        self.assertTrue(all(a.end <= b.start for a, b in zip(result.cues, result.cues[1:])))

    def test_low_coverage_falls_back_to_measured_audio_duration(self):
        result = subtitle_alignment.align_script(
            "完全不同的原始讲稿。第二个完整分句。",
            [{"word": "hello", "start": 0.1, "end": 0.6}],
            2.0,
            0.9,
        )
        self.assertLess(result.coverage, 0.9)
        self.assertTrue(result.cues)
        self.assertEqual(
            "".join(cue.text.replace("\n", "") for cue in result.cues),
            "完全不同的原始讲稿。第二个完整分句。",
        )
        self.assertAlmostEqual(result.cues[-1].end, 2.0)


if __name__ == "__main__":
    unittest.main()
