#!/usr/bin/env python3
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import ppt_notes
import pronunciation
import render_subtitle_overlay
import subtitle_alignment
import verify_outputs
import write_social_copy


PAGE_PAUSE = 0.75
WHISPER_MODEL = "mlx-community/whisper-small-mlx"
INTERMEDIATE_SEGMENT_EXT = ".mkv"


def _command(name):
    value = shutil.which(name)
    if not value:
        raise FileNotFoundError(f"required command not found: {name}")
    return value


def _discover_renderer():
    renderers = sorted(
        Path.home().glob(
            ".codex/plugins/cache/openai-primary-runtime/presentations/*/skills/presentations/container_tools/render_slides.py"
        )
    )
    runtimes = sorted(Path.home().glob(".cache/codex-runtimes/*/dependencies/python/bin/python3"))
    if not renderers or not runtimes:
        raise FileNotFoundError("presentation render runtime was not found; install the presentations Skill")
    return runtimes[-1], renderers[-1]


def _tts_python():
    path = Path.home() / ".local/share/uv/tools/mlx-audio/bin/python"
    if not path.exists():
        raise FileNotFoundError("MLX-Audio uv runtime was not found; install mlx-audio as a uv tool")
    return path


def _default_voice(language="zh"):
    if language == "en":
        audio = Path(
            os.environ.get(
                "NARRATED_PPT_REF_AUDIO_EN",
                os.environ.get("NARRATED_PPT_REF_AUDIO", "~/Music/LocalTTS/VoiceClone/reference_clean.wav"),
            )
        ).expanduser()
        text = Path(
            os.environ.get(
                "NARRATED_PPT_REF_TEXT_EN",
                os.environ.get("NARRATED_PPT_REF_TEXT", "~/Music/LocalTTS/VoiceClone/reference_transcript.txt"),
            )
        ).expanduser()
        return audio, text
    audio = Path(os.environ.get("NARRATED_PPT_REF_AUDIO", "~/Music/LocalTTS/VoiceClone/reference_clean.wav")).expanduser()
    text = Path(os.environ.get("NARRATED_PPT_REF_TEXT", "~/Music/LocalTTS/VoiceClone/reference_transcript.txt")).expanduser()
    return audio, text


def parse_slides(value: str | None, available: list[int]):
    if not value:
        return available
    selected = set()
    for part in value.split(","):
        if "-" in part:
            start, end = (int(item) for item in part.split("-", 1))
            selected.update(range(start, end + 1))
        else:
            selected.add(int(part))
    invalid = sorted(selected - set(available))
    if invalid:
        raise ValueError(f"requested slides do not exist: {invalid}")
    return [slide for slide in available if slide in selected]


def _terms(texts):
    return sorted(set(re.findall(r"(?<![A-Za-z0-9_])[A-Za-zπΠ][A-Za-z0-9_.-]*", "\n".join(texts))))


def _run(command, **kwargs):
    print("RUN", " ".join(str(item) for item in command), flush=True)
    return subprocess.run([str(item) for item in command], check=True, **kwargs)


def _ffmpeg_filter_has(ffmpeg, name):
    result = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, check=True)
    return bool(re.search(rf"\s{name}\s", result.stdout))


def _load_english_notes(path, expected_slides):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("English notes must be a JSON list of slide/text objects")
    notes = []
    for item in payload:
        slide = int(item["slide"])
        text = str(item["text"]).strip()
        if not text:
            raise ValueError(f"English speaker note is empty on slide {slide}")
        notes.append(ppt_notes.SlideNote(slide=slide, text=text))
    actual = [note.slide for note in notes]
    if actual != expected_slides:
        raise ValueError(f"English note slides must exactly match {expected_slides}; got {actual}")
    return notes


def _strip_embedded_translation_blocks(text: str) -> str:
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if re.match(r"^(E\s*N|EN|English)\s*:", line, flags=re.IGNORECASE):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


def _build_language(args, language):
    pptx = args.pptx.expanduser().resolve()
    source_notes = ppt_notes.extract_notes(pptx)
    missing = ppt_notes.missing_note_slides(source_notes)
    if missing:
        raise ValueError(f"speaker notes are missing on slides: {missing}")
    if language == "zh":
        source_notes = [
            ppt_notes.SlideNote(slide=note.slide, text=_strip_embedded_translation_blocks(note.text))
            for note in source_notes
        ]
    notes = (
        source_notes
        if language == "zh"
        else _load_english_notes(args.english_notes, [note.slide for note in source_notes])
    )
    selected_slides = parse_slides(args.slides, [note.slide for note in notes])

    if language == "en":
        default_audio, default_text = _default_voice("en")
        ref_audio = (args.ref_audio_en or args.ref_audio or default_audio).expanduser().resolve()
        ref_text = (args.ref_text_en or args.ref_text or default_text).expanduser().resolve()
    else:
        default_audio, default_text = _default_voice("zh")
        ref_audio = (args.ref_audio or default_audio).expanduser().resolve()
        ref_text = (args.ref_text or default_text).expanduser().resolve()
    if not ref_audio.is_file() or not ref_text.is_file():
        raise FileNotFoundError(
            "reference voice is missing; set NARRATED_PPT_REF_AUDIO / NARRATED_PPT_REF_TEXT "
            "or NARRATED_PPT_REF_AUDIO_EN / NARRATED_PPT_REF_TEXT_EN, "
            "or pass --ref-audio / --ref-text (and optionally --ref-audio-en / --ref-text-en)"
        )
    ffmpeg, ffprobe, whisper = _command("ffmpeg"), _command("ffprobe"), _command("mlx_whisper")
    render_python, renderer = _discover_renderer()
    tts_python = _tts_python()

    output_dir = (args.output_dir or (pptx.parent / f"{pptx.stem}_发布包")).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    scratch = output_dir / f".{pptx.stem}-narrated-work" / language
    slides_dir, audio_dir = scratch / "slides", scratch / "audio"
    segments_dir, align_dir = scratch / "segments", scratch / "alignment"
    for path in (slides_dir, audio_dir, segments_dir, align_dir, scratch / "qa"):
        path.mkdir(parents=True, exist_ok=True)

    plan = {}
    if language == "zh":
        seeds = pronunciation.load_mapping(SKILL_DIR / "assets/pronunciation-seeds.json")
        conventions = json.loads((SKILL_DIR / "assets/pronunciation-conventions.json").read_text(encoding="utf-8"))
        agent_decisions = pronunciation.load_mapping(args.pronunciations) if args.pronunciations else {}
        plan = pronunciation.resolve_plan(
            _terms([note.text for note in notes]), {}, agent_decisions, seeds, conventions
        )
    selected_notes, pronunciation_manifest = [], []
    for note in notes:
        if note.slide not in selected_slides:
            continue
        result = pronunciation.apply_pronunciation_plan(note.text, plan) if language == "zh" else None
        tts_text = result.text if result else note.text
        selected_notes.append({"slide": note.slide, "text": note.text, "tts_text": tts_text})
        pronunciation_manifest.append(
            {
                "slide": note.slide,
                "original_text": note.text,
                "tts_text": tts_text,
                "matches": [entry.__dict__ for entry in result.audit] if result else [],
            }
        )
    notes_json = scratch / "notes.json"
    notes_json.write_text(json.dumps(selected_notes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (scratch / "pronunciation-manifest.json").write_text(
        json.dumps(pronunciation_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    preflight = {
        "pptx": str(pptx),
        "slides": len(notes),
        "selected_slides": selected_slides,
        "language": language,
        "ffmpeg": ffmpeg,
        "ffprobe": ffprobe,
        "renderer": str(renderer),
        "tts_runtime": str(tts_python),
        "whisper": whisper,
    }
    print(json.dumps(preflight, ensure_ascii=False, indent=2))
    if args.dry_run:
        return {"dry_run": True, **preflight}

    if not list(slides_dir.glob("slide-*.png")):
        _run([render_python, renderer, pptx, "--output_dir", slides_dir, "--width", "1920", "--height", "1080"])
    if len(list(slides_dir.glob("slide-*.png"))) != len(notes):
        raise RuntimeError("rendered slide count does not match source slide count")

    _run(
        [
            tts_python,
            SCRIPT_DIR / "generate_narration.py",
            notes_json,
            audio_dir,
            "--ref-audio",
            ref_audio,
            "--ref-text",
            ref_text,
            "--language",
            "Chinese" if language == "zh" else "English",
        ],
        env={**os.environ, "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_XET": "1"},
    )

    durations = [verify_outputs.media_duration(audio_dir / f"slide-{slide:02d}.wav", ffprobe) for slide in selected_slides]
    for note, duration in zip(selected_notes, durations):
        if language == "en":
            word_count = len(re.findall(r"\b[\w'-]+\b", note["text"]))
            maximum = max(30.0, word_count / 1.15 + 12.0)
            severe_limit = max(maximum + 20.0, maximum * 1.5)
            if duration > severe_limit:
                raise RuntimeError(
                    f"English narration duration is abnormal on slide {note['slide']}: "
                    f"{duration:.1f}s for {word_count} words (soft limit {maximum:.1f}s, severe limit {severe_limit:.1f}s)"
                )
            if duration > maximum:
                print(
                    f"WARN slide {note['slide']}: English narration is slower than expected "
                    f"({duration:.1f}s for {word_count} words; soft limit {maximum:.1f}s)",
                    flush=True,
                )
    timings = verify_outputs.build_timing_manifest(durations, PAGE_PAUSE)
    for timing, slide in zip(timings, selected_slides):
        timing["slide"] = slide
    (scratch / "timings.json").write_text(json.dumps(timings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    segment_paths = []
    for timing in timings:
        slide = timing["slide"]
        image = slides_dir / f"slide-{slide}.png"
        audio = audio_dir / f"slide-{slide:02d}.wav"
        segment = segments_dir / f"slide-{slide:02d}{INTERMEDIATE_SEGMENT_EXT}"
        duration = timing["image_end"] - timing["start"]
        _run(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-framerate", "30", "-i", image, "-i", audio,
                "-vf", "scale=1920:1080,setsar=1,format=yuv420p",
                "-af", f"apad=pad_dur={PAGE_PAUSE}", "-t", f"{duration:.6f}", "-r", "30", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-tune", "stillimage",
                "-c:a", "pcm_s16le", segment,
            ]
        )
        segment_paths.append(segment)

    concat = scratch / "concat.txt"
    concat.write_text("".join(f"file '{path.resolve()}'\n" for path in segment_paths), encoding="utf-8")
    clean_video = scratch / "narrated-clean.mkv"
    if language == "zh":
        subtitled_video = output_dir / f"{pptx.stem}_中文讲解_带字幕.mp4"
        srt = output_dir / f"{pptx.stem}_中文讲解_带字幕.srt"
    else:
        subtitled_video = output_dir / f"{pptx.stem}_English_Narration_Subtitled.mp4"
        srt = output_dir / f"{pptx.stem}_English_Narration_Subtitled.srt"
    for output in (subtitled_video, srt):
        if output.exists() and not args.force:
            raise FileExistsError(f"output exists; pass --force to replace it: {output}")
    _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", clean_video])

    global_cues, coverages = [], []
    note_map = {item["slide"]: item["text"] for item in selected_notes}
    spoken_map = {item["slide"]: item["tts_text"] for item in selected_notes}
    for timing in timings:
        slide = timing["slide"]
        audio = audio_dir / f"slide-{slide:02d}.wav"
        output_name = f"slide-{slide:02d}"
        transcript = align_dir / f"{output_name}.json"
        if not transcript.exists():
            _run(
                [whisper, audio, "--model", WHISPER_MODEL, "--output-dir", align_dir, "--output-name", output_name, "--output-format", "json", "--language", language, "--word-timestamps", "True", "--initial-prompt", spoken_map[slide], "--verbose", "False"],
                env={**os.environ, "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_XET": "1"},
            )
        result = json.loads(transcript.read_text(encoding="utf-8"))
        words = subtitle_alignment.whisper_words(result)
        if note_map[slide] != spoken_map[slide]:
            spoken_alignment = subtitle_alignment.align_script(
                spoken_map[slide], words, timing["audio_duration"], args.minimum_alignment
            )
            transplanted = subtitle_alignment.transplant_display_text(note_map[slide], spoken_alignment.cues)
            alignment = (
                subtitle_alignment.AlignmentResult(transplanted, spoken_alignment.coverage)
                if transplanted
                else subtitle_alignment.align_script(
                    note_map[slide], words, timing["audio_duration"], args.minimum_alignment
                )
            )
        else:
            alignment = subtitle_alignment.align_script(
                note_map[slide], words, timing["audio_duration"], args.minimum_alignment
            )
        coverages.append({"slide": slide, "coverage": alignment.coverage})
        for cue in alignment.cues:
            global_cues.append({"slide": slide, "start": timing["start"] + cue.start, "end": timing["start"] + cue.end, "text": cue.text})
    global_cues = render_subtitle_overlay.split_overflowing_cues(global_cues)
    subtitle_alignment.write_srt(global_cues, srt)
    (scratch / "alignment-coverage.json").write_text(json.dumps(coverages, indent=2) + "\n", encoding="utf-8")

    total_duration = timings[-1]["image_end"]
    if _ffmpeg_filter_has(ffmpeg, "subtitles"):
        escaped = str(srt).replace("'", "\\'")
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", clean_video, "-vf", f"subtitles=filename='{escaped}'", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", subtitled_video])
    else:
        overlay_dir = scratch / "subtitle-overlay"
        manifest = render_subtitle_overlay.create_overlay_assets(global_cues, overlay_dir, total_duration)
        overlay_video = scratch / "subtitle-overlay.ffv1.mkv"
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", manifest, "-fps_mode", "vfr", "-c:v", "ffv1", "-level", "3", "-pix_fmt", "yuva444p", overlay_video])
        _run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", clean_video, "-i", overlay_video, "-filter_complex", "[0:v][1:v]overlay=0:0:eof_action=pass:format=auto[v]", "-map", "[v]", "-map", "0:a:0", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", subtitled_video])

    verify_outputs.verify_video(subtitled_video, total_duration, ffmpeg, ffprobe)
    result = {
        "language": language,
        "subtitled_video": str(subtitled_video),
        "srt": str(srt),
        "slides": len(selected_slides),
        "duration": total_duration,
        "subtitle_cues": len(global_cues),
        "alignment": coverages,
    }
    (scratch / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def build(args):
    pptx = args.pptx.expanduser().resolve()
    output_dir = (args.output_dir or (pptx.parent / f"{pptx.stem}_发布包")).expanduser().resolve()
    if args.english_only:
        result = {"english": _build_language(args, "en")}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result
    results = {
        "chinese": _build_language(args, "zh"),
        "english": _build_language(args, "en"),
    }
    if not args.dry_run:
        results["social_copy"] = write_social_copy.write_social_copy(args.social_copy, output_dir)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Turn PowerPoint speaker notes into Chinese and English synchronized subtitled videos."
    )
    parser.add_argument("pptx", type=Path, help="PowerPoint .pptx containing speaker notes")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--ref-audio", type=Path)
    parser.add_argument("--ref-text", type=Path)
    parser.add_argument("--ref-audio-en", type=Path, help="Optional English reference audio for cloned English narration")
    parser.add_argument("--ref-text-en", type=Path, help="Optional transcript paired with --ref-audio-en")
    parser.add_argument("--pronunciations", type=Path, help="Agent-resolved JSON pronunciation overrides")
    parser.add_argument(
        "--english-notes",
        type=Path,
        required=True,
        help="Agent-authored JSON list containing an English translation for every slide note",
    )
    parser.add_argument(
        "--social-copy",
        type=Path,
        help="Agent-authored JSON copy for Xiaohongshu, Douyin, Bilibili, LinkedIn, and YouTube",
    )
    parser.add_argument(
        "--english-only",
        action="store_true",
        help="Backfill only the English subtitled video without changing an existing Chinese version",
    )
    parser.add_argument("--slides", help="Comma-separated slide numbers or ranges, for example 1-3,7")
    parser.add_argument("--minimum-alignment", type=float, default=0.90)
    parser.add_argument("--dry-run", action="store_true", help="Validate notes, voice, and dependencies without generating media")
    parser.add_argument("--force", action="store_true", help="Replace existing output videos")
    args = parser.parse_args()
    if bool(args.ref_audio) != bool(args.ref_text):
        parser.error("--ref-audio and --ref-text must be supplied together")
    if bool(args.ref_audio_en) != bool(args.ref_text_en):
        parser.error("--ref-audio-en and --ref-text-en must be supplied together")
    if not args.english_only and not args.social_copy:
        parser.error("--social-copy is required unless --english-only is used")
    build(args)


if __name__ == "__main__":
    main()
