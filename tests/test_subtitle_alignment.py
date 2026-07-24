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

    def test_long_cue_wraps_to_two_lines_without_overflow(self):
        text = "是否犯错，标记这个动作片段里机器人有没有犯错，比如没抓稳物体或者做错了子任务，这些标签由人工粗略标注。"
        wrapped = subtitle_alignment._wrap(text, width=25)
        lines = wrapped.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual("".join(lines), text)
        self.assertLessEqual(max(map(len, lines)), 32)

    def test_english_default_keeps_longer_semantic_cues(self):
        text = "Today we are going to talk about RECAP, which stands for RL with Experience and Corrections via Advantage-Conditioned Policies."
        chunks = subtitle_alignment.split_text(text)
        self.assertEqual(chunks, [text])
        wrapped = subtitle_alignment._wrap(text)
        lines = wrapped.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(" ".join(lines), text)
        self.assertLessEqual(max(map(len, lines)), 66)

    def test_english_default_prefers_sentence_boundaries(self):
        text = (
            "Today we are going to talk about RECAP, which stands for RL with Experience and Corrections via "
            "Advantage-Conditioned Policies. This is the reinforcement learning method used by Physical Intelligence."
        )
        chunks = subtitle_alignment.split_text(text)
        self.assertEqual(chunks[0], "Today we are going to talk about RECAP, which stands for RL with Experience and Corrections via Advantage-Conditioned Policies.")
        self.assertTrue(chunks[1].startswith("This is the reinforcement learning method"))
        self.assertTrue(all(not chunk.endswith(" and") for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
