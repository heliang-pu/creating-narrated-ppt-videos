#!/usr/bin/env python3
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image


SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import render_subtitle_overlay
import verify_outputs


SEVERE_MARGIN = 1
TIGHT_MARGIN = 12


def _command(name):
    value = shutil.which(name)
    if not value:
        raise FileNotFoundError(f"required command not found: {name}")
    return value


def _run(command):
    print("RUN", " ".join(str(item) for item in command), flush=True)
    subprocess.run([str(item) for item in command], check=True)


def _parse_srt_time(value: str) -> float:
    hours, minutes, seconds, milliseconds = value.replace(",", ":").split(":")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(milliseconds) / 1000.0


def _format_srt_time(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    secs, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{milliseconds:03d}"


def _read_srt(path: Path):
    content = path.read_text(encoding="utf-8-sig").strip()
    if not content:
        return []
    blocks = re.split(r"\n\s*\n", content)
    cues = []
    for block in blocks:
        lines = [line.rstrip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        if "-->" in lines[0]:
            time_line = lines[0]
            text_lines = lines[1:]
        else:
            time_line = lines[1]
            text_lines = lines[2:]
        start_text, end_text = [item.strip() for item in time_line.split("-->")]
        cues.append(
            {
                "start": _parse_srt_time(start_text),
                "end": _parse_srt_time(end_text),
                "text": "\n".join(text_lines).strip(),
            }
        )
    return cues


def _write_srt(cues, path: Path):
    blocks = []
    for index, cue in enumerate(cues, 1):
        blocks.append(
            f"{index}\n{_format_srt_time(cue['start'])} --> {_format_srt_time(cue['end'])}\n{cue['text']}\n"
        )
    path.write_text("\n".join(blocks), encoding="utf-8")


def _issue_counts(overlay_dir: Path):
    severe = 0
    tight = 0
    for png in overlay_dir.glob("cue-*.png"):
        image = Image.open(png).convert("RGBA")
        bbox = image.getchannel("A").getbbox()
        if not bbox:
            continue
        left, top, right, bottom = bbox
        right_margin = image.width - right
        bottom_margin = image.height - bottom
        min_lr = min(left, right_margin)
        if min_lr <= SEVERE_MARGIN or bottom_margin <= SEVERE_MARGIN:
            severe += 1
        elif min_lr <= TIGHT_MARGIN or bottom_margin <= TIGHT_MARGIN:
            tight += 1
    return severe, tight


def _discover_targets(root: Path):
    targets = []
    for overlay_dir in sorted(root.rglob("subtitle-overlay")):
        lang_dir = overlay_dir.parent
        if lang_dir.name != "zh":
            continue
        severe, tight = _issue_counts(overlay_dir)
        if not severe and not tight:
            continue
        video_dir = lang_dir.parent.parent
        targets.append(
            {
                "video_dir": video_dir,
                "lang_dir": lang_dir,
                "overlay_dir": overlay_dir,
                "severe_count": severe,
                "tight_count": tight,
            }
        )
    targets.sort(key=lambda item: (-item["severe_count"], -item["tight_count"], str(item["video_dir"])))
    return targets


def _canonical_chinese_srt(video_dir: Path):
    matches = sorted(video_dir.glob("*中文讲解_带字幕.srt"))
    if matches:
        return matches[0]
    matches = sorted(path for path in video_dir.glob("*_带字幕.srt") if "English" not in path.name)
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Chinese SRT was not found in {video_dir}")


def _canonical_chinese_video(video_dir: Path):
    matches = sorted(video_dir.glob("*中文讲解_带字幕.mp4"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Chinese subtitled video was not found in {video_dir}")


def _fit_cues(cues, font_path):
    fitted = [
        {
            "start": cue["start"],
            "end": cue["end"],
            "text": cue["text"],
        }
        for cue in cues
    ]
    return render_subtitle_overlay.split_overflowing_cues(fitted, font_path=font_path)


def _discover_variants(video_dir: Path, lang_dir: Path):
    canonical_srt = _canonical_chinese_srt(video_dir)
    canonical_video = _canonical_chinese_video(video_dir)
    canonical_clean = lang_dir / "narrated-clean.mkv"
    if not canonical_clean.exists():
        raise FileNotFoundError(f"canonical clean video was not found: {canonical_clean}")

    variants = [
        {
            "label": "canonical",
            "clean_video": canonical_clean,
            "output_video": canonical_video,
            "srt": canonical_srt,
            "overlay_dir": lang_dir / "subtitle-overlay",
            "overlay_video": lang_dir / "subtitle-overlay.ffv1.mkv",
        }
    ]
    seen = {canonical_video.resolve()}
    for output_video in sorted(video_dir.glob("*_带字幕.mp4")):
        if "English" in output_video.name:
            continue
        resolved = output_video.resolve()
        if resolved in seen:
            continue
        base_name = output_video.name.replace("_带字幕.mp4", ".mp4")
        clean_video = output_video.with_name(base_name)
        if not clean_video.exists():
            continue
        srt = output_video.with_suffix(".srt")
        variants.append(
            {
                "label": output_video.stem,
                "clean_video": clean_video,
                "output_video": output_video,
                "srt": srt if srt.exists() else canonical_srt,
                "overlay_dir": lang_dir / f"subtitle-overlay-{output_video.stem}",
                "overlay_video": lang_dir / f"subtitle-overlay-{output_video.stem}.ffv1.mkv",
            }
        )
        seen.add(resolved)
    return variants


def _repair_variant(variant, ffmpeg, ffprobe, font_path):
    cues = _fit_cues(_read_srt(variant["srt"]), font_path)
    _write_srt(cues, variant["srt"])
    total_duration = verify_outputs.media_duration(variant["clean_video"], ffprobe)
    manifest = render_subtitle_overlay.create_overlay_assets(cues, variant["overlay_dir"], total_duration, font_path)
    _run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            manifest,
            "-fps_mode",
            "vfr",
            "-c:v",
            "ffv1",
            "-level",
            "3",
            "-pix_fmt",
            "yuva444p",
            variant["overlay_video"],
        ]
    )
    temp_output = variant["output_video"].with_name(variant["output_video"].stem + ".repairing.mp4")
    _run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            variant["clean_video"],
            "-i",
            variant["overlay_video"],
            "-filter_complex",
            "[0:v][1:v]overlay=0:0:eof_action=pass:format=auto[v]",
            "-map",
            "[v]",
            "-map",
            "0:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            temp_output,
        ]
    )
    verify_outputs.verify_video(temp_output, total_duration, ffmpeg, ffprobe)
    temp_output.replace(variant["output_video"])
    return {
        "output_video": str(variant["output_video"]),
        "srt": str(variant["srt"]),
        "duration": total_duration,
    }


def repair_targets(root: Path):
    ffmpeg = _command("ffmpeg")
    ffprobe = _command("ffprobe")
    font_path = render_subtitle_overlay.find_cjk_font()
    targets = _discover_targets(root)
    repaired = []
    for target in targets:
        print(
            json.dumps(
                {
                    "repairing": str(target["video_dir"]),
                    "severe_count": target["severe_count"],
                    "tight_count": target["tight_count"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        variants = _discover_variants(target["video_dir"], target["lang_dir"])
        repaired_variants = [_repair_variant(variant, ffmpeg, ffprobe, font_path) for variant in variants]
        repaired.append(
            {
                "video_dir": str(target["video_dir"]),
                "severe_count": target["severe_count"],
                "tight_count": target["tight_count"],
                "variants": repaired_variants,
            }
        )
    result = {"repaired_count": len(repaired), "targets": repaired}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(
        description="Repair legacy Chinese subtitled videos after subtitle-safe-area or wrapping rules change."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.home() / "study/ppt",
        help="Root directory to scan for affected zh subtitle-overlay workspaces",
    )
    args = parser.parse_args()
    repair_targets(args.root.expanduser().resolve())


if __name__ == "__main__":
    main()
