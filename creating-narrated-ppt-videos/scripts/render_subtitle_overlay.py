#!/usr/bin/env python3
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


TOKEN_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-πΠ")
PRIMARY_BREAKS = "。！？!?；;：:，,、"
SECONDARY_BREAKS = " )]}》」』】〉"
SAFE_BOX_WIDTH_RATIO = 0.88
SAFE_BOX_HEIGHT_RATIO = 0.18
MIN_FONT_SIZE = 12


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


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip()


def _unsafe_boundary(text: str, index: int) -> bool:
    return 0 < index < len(text) and text[index - 1] in TOKEN_CHARS and text[index] in TOKEN_CHARS


def _text_bbox(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, spacing: int, stroke: int):
    return draw.multiline_textbbox((0, 0), text, font=font, spacing=spacing, align="center", stroke_width=stroke)


def _single_line_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, stroke: int) -> int:
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    return bbox[2] - bbox[0]


def _candidate_breaks(text: str) -> list[int]:
    midpoint = len(text) / 2
    ranked = []
    for index in range(1, len(text)):
        if _unsafe_boundary(text, index):
            continue
        left, right = text[:index].strip(), text[index:].strip()
        if not left or not right:
            continue
        previous = text[index - 1]
        current = text[index]
        if previous in PRIMARY_BREAKS:
            priority = 0
        elif previous.isspace() or current.isspace():
            priority = 1
        elif previous in SECONDARY_BREAKS:
            priority = 2
        else:
            priority = 3
        ranked.append((priority, abs(index - midpoint), index))
    ranked.sort()
    return [index for _, __, index in ranked]


def _fit_subtitle_layout(
    text: str,
    draw: ImageDraw.ImageDraw,
    font_path: Path,
    width: int,
    height: int,
    font_size: int,
):
    plain = _normalize_text(text)
    safe_box_width = int(width * SAFE_BOX_WIDTH_RATIO)
    safe_box_height = int(height * SAFE_BOX_HEIGHT_RATIO)
    best = None

    for size in range(font_size, MIN_FONT_SIZE - 1, -2):
        font = ImageFont.truetype(str(font_path), size)
        spacing = max(6, size // 5)
        stroke = max(1, size // 28)
        px, py = max(14, size // 2), max(10, size // 4)
        max_text_width = safe_box_width - 2 * px

        layouts = []
        if _single_line_width(draw, plain, font, stroke) <= max_text_width:
            layouts.append(plain)
        for cut in _candidate_breaks(plain)[:16]:
            left, right = plain[:cut].strip(), plain[cut:].strip()
            if not left or not right:
                continue
            layouts.append(left + "\n" + right)

        fitted_candidates = []
        for candidate in dict.fromkeys(layouts):
            bbox = _text_bbox(draw, candidate, font, spacing, stroke)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            bw, bh = tw + 2 * px, th + 2 * py
            lines = candidate.splitlines() or [candidate]
            line_widths = [_single_line_width(draw, line, font, stroke) for line in lines]
            candidate_score = (
                max(0, bw - safe_box_width) + max(0, bh - safe_box_height),
                max(line_widths) if line_widths else 0,
                abs(line_widths[0] - line_widths[-1]) if len(line_widths) > 1 else 0,
                bw,
                bh,
            )
            if bw <= safe_box_width and bh <= safe_box_height:
                fitted_candidates.append((candidate_score, candidate, font, spacing, stroke, px, py, bbox, bw, bh))
            if best is None or candidate_score < best[0]:
                best = (candidate_score, candidate, font, spacing, stroke, px, py, bbox, bw, bh)
        if fitted_candidates:
            _, candidate, font, spacing, stroke, px, py, bbox, bw, bh = min(fitted_candidates, key=lambda item: item[0])
            return candidate, font, spacing, stroke, px, py, bbox, bw, bh

    if best is None:
        fallback_font = ImageFont.truetype(str(font_path), MIN_FONT_SIZE)
        spacing = max(6, MIN_FONT_SIZE // 5)
        stroke = max(1, MIN_FONT_SIZE // 28)
        px, py = max(22, MIN_FONT_SIZE * 2 // 3), max(12, MIN_FONT_SIZE // 3)
        candidate = plain
        bbox = _text_bbox(draw, candidate, fallback_font, spacing, stroke)
        bw = (bbox[2] - bbox[0]) + 2 * px
        bh = (bbox[3] - bbox[1]) + 2 * py
        return candidate, fallback_font, spacing, stroke, px, py, bbox, bw, bh

    _, candidate, font, spacing, stroke, px, py, bbox, bw, bh = best
    return candidate, font, spacing, stroke, px, py, bbox, bw, bh


def subtitle_layout_info(text, font_path=None, width=1920, height=1080, font_size=42):
    font_path = font_path or find_cjk_font()
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    candidate, font, spacing, stroke, px, py, bbox, bw, bh = _fit_subtitle_layout(
        text, draw, font_path, width, height, font_size
    )
    safe_box_width = int(width * SAFE_BOX_WIDTH_RATIO)
    safe_box_height = int(height * SAFE_BOX_HEIGHT_RATIO)
    return {
        "text": candidate,
        "fits": bw <= safe_box_width and bh <= safe_box_height,
        "box_width": bw,
        "box_height": bh,
        "safe_box_width": safe_box_width,
        "safe_box_height": safe_box_height,
        "font_size": getattr(font, "size", font_size),
    }


def fit_subtitle_text(text, font_path=None, width=1920, height=1080, font_size=42):
    return subtitle_layout_info(
        text, font_path=font_path, width=width, height=height, font_size=font_size
    )["text"]


def _normalized_weight(text: str) -> int:
    compact = re.sub(r"\s+", "", _normalize_text(text))
    return max(1, len(compact))


def split_overflowing_cues(cues, font_path=None, width=1920, height=1080, font_size=42, min_piece_seconds=1.2, max_depth=2):
    font_path = font_path or find_cjk_font()

    def expand(cue, depth=0):
        layout = subtitle_layout_info(
            cue["text"], font_path=font_path, width=width, height=height, font_size=font_size
        )
        normalized_text = _normalize_text(cue["text"])
        fitted_cue = {**cue, "text": layout["text"]}
        duration = float(cue["end"]) - float(cue["start"])
        if layout["fits"] or depth >= max_depth or duration < min_piece_seconds * 2:
            return [fitted_cue]

        best = None
        for cut in _candidate_breaks(normalized_text)[:24]:
            left, right = normalized_text[:cut].strip(), normalized_text[cut:].strip()
            if not left or not right:
                continue
            left_layout = subtitle_layout_info(left, font_path=font_path, width=width, height=height, font_size=font_size)
            right_layout = subtitle_layout_info(right, font_path=font_path, width=width, height=height, font_size=font_size)
            overflow = (
                max(0, left_layout["box_width"] - left_layout["safe_box_width"])
                + max(0, left_layout["box_height"] - left_layout["safe_box_height"])
                + max(0, right_layout["box_width"] - right_layout["safe_box_width"])
                + max(0, right_layout["box_height"] - right_layout["safe_box_height"])
            )
            score = (
                0 if left_layout["fits"] else 1,
                0 if right_layout["fits"] else 1,
                overflow,
                abs(_normalized_weight(left) - _normalized_weight(right)),
            )
            if best is None or score < best[0]:
                best = (score, left, right)
            if score[:3] == (0, 0, 0):
                break

        if best is None:
            return [fitted_cue]

        _, left_text, right_text = best
        total_weight = _normalized_weight(left_text) + _normalized_weight(right_text)
        split_point = float(cue["start"]) + duration * (_normalized_weight(left_text) / total_weight)
        split_point = min(float(cue["end"]) - min_piece_seconds, max(float(cue["start"]) + min_piece_seconds, split_point))
        if split_point <= float(cue["start"]) or split_point >= float(cue["end"]):
            return [fitted_cue]

        left_cue = {**cue, "end": split_point, "text": left_text}
        right_cue = {**cue, "start": split_point, "text": right_text}
        return expand(left_cue, depth + 1) + expand(right_cue, depth + 1)

    expanded = []
    for cue in cues:
        expanded.extend(expand(cue))
    return expanded


def render_subtitle_frame(text, font_path, width=1920, height=1080, font_size=42, bottom_margin=48):
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    text, font, spacing, stroke, px, py, bbox, bw, bh = _fit_subtitle_layout(text, draw, font_path, width, height, font_size)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    left = max(0, round((width - bw) / 2))
    top = max(0, height - bottom_margin - bh)
    draw.rounded_rectangle((left, top, left + bw, top + bh), radius=max(10, getattr(font, "size", font_size) // 3), fill=(0, 0, 0, 165))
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
    cues = split_overflowing_cues(cues, font_path=font_path)
    for stale in output_dir.glob("cue-*.png"):
        stale.unlink()
    for stale in (output_dir / "blank.png", output_dir / "overlay.ffconcat"):
        if stale.exists():
            stale.unlink()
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
