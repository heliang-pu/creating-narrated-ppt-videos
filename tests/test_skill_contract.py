import subprocess
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "creating-narrated-ppt-videos"


class SkillContractTests(unittest.TestCase):
    def test_required_skill_files_exist(self):
        required = [
            "SKILL.md",
            "agents/openai.yaml",
            "assets/pronunciation-seeds.json",
            "assets/pronunciation-conventions.json",
            "scripts/build_narrated_video.py",
            "scripts/ppt_notes.py",
            "scripts/pronunciation.py",
            "scripts/subtitle_alignment.py",
            "scripts/generate_narration.py",
            "scripts/render_subtitle_overlay.py",
            "scripts/verify_outputs.py",
            "scripts/write_social_copy.py",
        ]
        missing = [relative for relative in required if not (SKILL / relative).exists()]
        self.assertEqual(missing, [], f"missing Skill files: {missing}")

    def test_skill_contains_no_private_machine_paths(self):
        self.assertTrue(SKILL.exists(), "Skill directory has not been initialized")
        forbidden = ["/Users/puheliang", "九杜路237号", "LingBot-VLA-2_0.pptx"]
        for path in SKILL.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".ttf", ".ttc"}:
                content = path.read_text(encoding="utf-8")
                for value in forbidden:
                    self.assertNotIn(value, content, f"private value in {path}")

    def test_entry_point_exposes_help(self):
        entry = SKILL / "scripts/build_narrated_video.py"
        self.assertTrue(entry.exists(), "entry point has not been implemented")
        result = subprocess.run(
            ["python3", str(entry), "--help"], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("speaker notes", result.stdout.lower())
        self.assertIn("--dry-run", result.stdout)
        self.assertIn("--english-notes", result.stdout)
        self.assertIn("--social-copy", result.stdout)
        self.assertIn("--english-only", result.stdout)

    def test_skill_defaults_to_bilingual_subtitled_delivery(self):
        content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Chinese and English", content)
        self.assertIn("Do not publish a subtitle-free video", content)
        self.assertIn("小红书.md", content)
        self.assertIn("LinkedIn-English.md", content)
        self.assertIn("YouTube-English.md", content)

    def test_social_copy_writer_is_bundled(self):
        writer = SKILL / "scripts/write_social_copy.py"
        self.assertTrue(writer.exists(), "social copy writer is missing")


if __name__ == "__main__":
    unittest.main()
