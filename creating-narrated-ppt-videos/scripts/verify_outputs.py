#!/usr/bin/env python3
import json
import subprocess
from pathlib import Path


def build_timing_manifest(audio_durations: list[float], page_pause: float = 0.75) -> list[dict]:
    timings = []
    cursor = 0.0
    for index, duration in enumerate(audio_durations, 1):
        if duration <= 0:
            raise ValueError(f"slide {index} has non-positive audio duration")
        audio_end = cursor + duration
        image_end = audio_end + page_pause
        timings.append(
            {
                "slide": index,
                "start": round(cursor, 6),
                "audio_duration": round(duration, 6),
                "audio_end": round(audio_end, 6),
                "page_pause": page_pause,
                "image_end": round(image_end, 6),
            }
        )
        cursor = image_end
    return timings


def media_duration(path: Path, ffprobe: str = "ffprobe") -> float:
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def probe(path: Path, ffprobe: str = "ffprobe") -> dict:
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=codec_name,codec_type,width,height,pix_fmt,r_frame_rate,sample_rate,channels", "-show_entries", "format=duration,size", "-of", "json", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def verify_video(path: Path, expected_duration: float, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict:
    info = probe(path, ffprobe)
    streams = {stream["codec_type"]: stream for stream in info["streams"]}
    video, audio = streams.get("video", {}), streams.get("audio", {})
    errors = []
    if video.get("codec_name") != "h264" or (video.get("width"), video.get("height")) != (1920, 1080):
        errors.append("video must be H.264 at 1920x1080")
    if audio.get("codec_name") != "aac":
        errors.append("audio must be AAC")
    actual = float(info["format"]["duration"])
    # Container/frame timestamp rounding can accumulate by a few video frames
    # across long, many-slide concatenations without changing A/V sync.
    if abs(actual - expected_duration) > 0.25:
        errors.append(f"duration mismatch: expected {expected_duration:.3f}, got {actual:.3f}")
    if errors:
        raise ValueError("; ".join(errors))
    subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], check=True)
    return info
