#!/usr/bin/env python3
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def find_cjk_font() -> Path:
    candidates = [
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/System/Library/Fonts/STHeiti Medium.ttc"),
        Path("/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc"),
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("No supported macOS CJK font was found")


def render_subtitle_frame(text, font_path, width=1920, height=1080, font_size=42, bottom_margin=48):
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(font_path), font_size)
    spacing = max(6, font_size // 5)
    stroke = max(1, font_size // 28)
    bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align="center", stroke_width=stroke)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px, py = max(22, font_size * 2 // 3), max(12, font_size // 3)
    bw, bh = tw + 2 * px, th + 2 * py
    left, top = round((width - bw) / 2), height - bottom_margin - bh
    draw.rounded_rectangle((left, top, left + bw, top + bh), radius=max(10, font_size // 3), fill=(0, 0, 0, 165))
    draw.multiline_text(
        ((width - tw) / 2 - bbox[0], top + py - bbox[1]),
        text,
        font=font,
        fill=(255, 255, 255, 255),
        spacing=spacing,
        align="center",
        stroke_width=stroke,
        stroke_fill=(0, 0, 0, 210),
    )
    return image


def create_overlay_assets(cues, output_dir: Path, total_duration: float, font_path: Path | None = None):
    output_dir.mkdir(parents=True, exist_ok=True)
    font_path = font_path or find_cjk_font()
    blank = output_dir / "blank.png"
    Image.new("RGBA", (1920, 1080), (0, 0, 0, 0)).save(blank)
    states, cursor = [], 0.0
    for index, cue in enumerate(cues, 1):
        start, end = float(cue["start"]), float(cue["end"])
        if start > cursor:
            states.append((blank, start - cursor))
        frame = output_dir / f"cue-{index:04d}.png"
        render_subtitle_frame(cue["text"], font_path).save(frame)
        states.append((frame, end - start))
        cursor = end
    if total_duration > cursor:
        states.append((blank, total_duration - cursor))
    manifest = output_dir / "overlay.ffconcat"
    lines = ["ffconcat version 1.0"]
    for path, duration in states:
        lines.extend([f"file '{path.resolve()}'", f"duration {duration:.9f}"])
    lines.append(f"file '{blank.resolve()}'")
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest
