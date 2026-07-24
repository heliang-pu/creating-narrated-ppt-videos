import json
import tempfile
import unittest
from pathlib import Path

from tests.creating_narrated_ppt_videos_imports import write_social_copy


class SocialCopyTests(unittest.TestCase):
    def test_writes_all_platform_markdown_files(self):
        payload = {
            "xiaohongshu": "# 小红书标题\n正文",
            "douyin": "# 抖音标题\n正文",
            "bilibili": "# B站标题\n正文",
            "linkedin_en": "# LinkedIn title\nBody",
            "youtube_en": "# YouTube title\nDescription",
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "copy.json"
            source.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            outputs = write_social_copy.write_social_copy(source, root / "delivery")
            self.assertEqual(len(outputs), 5)
            self.assertEqual(
                sorted(path.name for path in (root / "delivery").glob("*.md")),
                sorted(
                    [
                        "小红书.md",
                        "抖音.md",
                        "B站.md",
                        "LinkedIn-English.md",
                        "YouTube-English.md",
                    ]
                ),
            )

    def test_rejects_incomplete_platform_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "copy.json"
            source.write_text('{"xiaohongshu": "only one"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                write_social_copy.write_social_copy(source, Path(directory) / "delivery")


if __name__ == "__main__":
    unittest.main()
