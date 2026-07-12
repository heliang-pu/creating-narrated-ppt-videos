import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.creating_narrated_ppt_videos_imports import ppt_notes


SLIDE = '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"/>'
NOTES = '''<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree><p:sp><p:nvSpPr><p:cNvPr id="1" name="Notes"/><p:cNvSpPr/><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:notes>'''


class PptNotesTests(unittest.TestCase):
    def test_reports_all_slides_with_empty_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            pptx = Path(directory) / "sample.pptx"
            with zipfile.ZipFile(pptx, "w") as archive:
                for slide in (1, 2, 3):
                    archive.writestr(f"ppt/slides/slide{slide}.xml", SLIDE)
                archive.writestr("ppt/notesSlides/notesSlide1.xml", NOTES.format(text="第一页讲稿"))
                archive.writestr("ppt/notesSlides/notesSlide2.xml", NOTES.format(text=""))
            notes = ppt_notes.extract_notes(pptx)
            self.assertEqual([note.slide for note in notes], [1, 2, 3])
            self.assertEqual(ppt_notes.missing_note_slides(notes), [2, 3])
            self.assertEqual(notes[0].text, "第一页讲稿")


if __name__ == "__main__":
    unittest.main()
