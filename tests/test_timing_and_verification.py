import unittest

from tests.creating_narrated_ppt_videos_imports import verify_outputs


class TimingTests(unittest.TestCase):
    def test_manifest_uses_measured_audio_and_page_pause(self):
        timings = verify_outputs.build_timing_manifest([2.0, 3.5], page_pause=0.75)
        self.assertEqual(timings[0]["start"], 0.0)
        self.assertEqual(timings[0]["audio_end"], 2.0)
        self.assertEqual(timings[0]["image_end"], 2.75)
        self.assertEqual(timings[1]["start"], 2.75)
        self.assertEqual(timings[1]["image_end"], 7.0)


if __name__ == "__main__":
    unittest.main()
