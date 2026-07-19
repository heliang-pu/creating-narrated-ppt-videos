import unittest

from tests.creating_narrated_ppt_videos_imports import pronunciation


class PronunciationTests(unittest.TestCase):
    def test_user_override_and_seed_priority_are_audited(self):
        plan = pronunciation.resolve_plan(
            terms=["MoE", "VLA", "SLAM", "Qwen3"],
            user_overrides={"SLAM": "S L A M"},
            agent_decisions={"Qwen": "千问"},
            seeds={"MoE": "M O E", "VLA": "V L A"},
            conventions={"spoken_words": ["SLAM"], "letter_by_letter": ["VLA"]},
        )
        result = pronunciation.apply_pronunciation_plan(
            "MoE 和 VLA 使用 SLAM，模型是 Qwen3。", plan
        )
        self.assertEqual(result.text, "M O E 和 V L A 使用 S L A M，模型是 千问三。")
        self.assertEqual({item.source for item in result.audit}, {"seed", "user", "agent"})

    def test_replacements_do_not_match_accidental_substrings(self):
        plan = pronunciation.resolve_plan(
            terms=["MoE"], user_overrides={}, agent_decisions={}, seeds={"MoE": "M O E"}, conventions={}
        )
        self.assertEqual(
            pronunciation.apply_pronunciation_plan("MoE 和 SomeOther", plan).text,
            "M O E 和 SomeOther",
        )

    def test_arabic_numbers_are_read_in_mandarin(self):
        self.assertEqual(
            pronunciation.normalize_arabic_numbers("38,100 小时、5B、25%、π0.7"),
            "三万八千一百 小时、五B、百分之二十五、π零点七",
        )


if __name__ == "__main__":
    unittest.main()
