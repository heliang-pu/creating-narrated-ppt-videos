#!/usr/bin/env python3
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET


P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


@dataclass(frozen=True)
class SlideNote:
    slide: int
    text: str


def _slide_number(path: str) -> int:
    match = re.search(r"(\d+)\.xml$", path)
    if not match:
        raise ValueError(f"invalid slide path: {path}")
    return int(match.group(1))


def _extract_note_text(xml: bytes) -> str:
    root = ET.fromstring(xml)
    paragraphs = []
    for shape in root.findall(f".//{{{P_NS}}}sp"):
        placeholder = shape.find(f".//{{{P_NS}}}ph")
        if placeholder is None or placeholder.get("type") != "body":
            continue
        for paragraph in shape.findall(f".//{{{A_NS}}}p"):
            text = "".join(node.text or "" for node in paragraph.findall(f".//{{{A_NS}}}t")).strip()
            if text:
                paragraphs.append(text)
    return "\n".join(paragraphs).strip()


def extract_notes(pptx: Path) -> list[SlideNote]:
    pptx = Path(pptx)
    if not pptx.is_file() or pptx.suffix.lower() != ".pptx":
        raise ValueError(f"not a readable .pptx file: {pptx}")
    with zipfile.ZipFile(pptx) as archive:
        slide_paths = sorted(
            (
                name
                for name in archive.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
            ),
            key=_slide_number,
        )
        notes = []
        names = set(archive.namelist())
        for slide_path in slide_paths:
            slide = _slide_number(slide_path)
            note_path = f"ppt/notesSlides/notesSlide{slide}.xml"
            text = _extract_note_text(archive.read(note_path)) if note_path in names else ""
            notes.append(SlideNote(slide=slide, text=text))
    return notes


def missing_note_slides(notes: list[SlideNote]) -> list[int]:
    return [note.slide for note in notes if not note.text.strip()]
