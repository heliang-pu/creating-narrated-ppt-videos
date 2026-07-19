---
name: creating-narrated-ppt-videos
description: Use when turning a PowerPoint (.pptx) with speaker notes into a narrated MP4, especially with local voice cloning, synchronized slide timing, terminology-aware pronunciation, Whisper-aligned subtitles, or SRT output on macOS.
---

# Creating Narrated PPT Videos

Turn a fully-noted PowerPoint deck into a clean narrated video, a hard-subtitled video, and an editable SRT file. The source deck is never modified.

## Required behavior

1. Extract every slide's speaker notes before rendering or synthesizing. If any note is empty, stop and report all missing slide numbers.
2. Resolve pronunciation before TTS. Keep the original wording for subtitles; apply pronunciation changes only to narration text. User or project overrides take precedence over contextual Agent judgment, bundled seeds, and acronym fallbacks. Decide from context whether a term is spoken as a word (`SLAM`, `LoRA`) or letter by letter (`VLA`, `VLM`, `OOD`). Read Arabic numerals in Mandarin, including integers, decimals, percentages, and numerals adjacent to Latin parameter units (`5B` → `五B`, never `five B`).
3. Use the local cloned voice by default from `NARRATED_PPT_REF_AUDIO`/`NARRATED_PPT_REF_TEXT`, then `~/Music/LocalTTS/VoiceClone/reference_clean.wav` and `reference_transcript.txt`. Require audio and transcript together when overriding.
4. Measure each generated WAV with ffprobe. Keep each slide visible for its actual narration duration plus a 0.75-second page pause; never switch early.
5. Transcribe each WAV locally with `mlx_whisper --word-timestamps True`, align timestamps back to the original note text, and stop if coverage is below 90% or cues cross a slide boundary.
6. Always write UTF-8 SRT. Use the Pillow transparent-overlay fallback when FFmpeg has no `subtitles`/libass filter. Keep subtitles bottom-centered, white, semi-transparent, and at most two lines. Prefer complete clauses of about 50 mixed-language characters per cue so rapid fragments do not create a false impression of audio/subtitle drift.
7. Verify H.264/AAC, 1920×1080, full decode, slide count, duration, alignment coverage, and representative frames before claiming completion.

## Command

Run the bundled entry point:

```bash
python3 creating-narrated-ppt-videos/scripts/build_narrated_video.py deck.pptx
```

Useful options:

```text
--dry-run                         validate notes, voice, and dependencies only
--output-dir DIR                  choose output directory
--ref-audio WAV --ref-text TXT    override the cloned voice as a pair
--pronunciations JSON             pass Agent-resolved term readings
--slides 1-3,7                   smoke-test a subset after full note validation
--force                           replace existing output videos
```

Outputs are `<deck>_讲解视频.mp4`, `<deck>_讲解视频_带字幕.mp4`, and `<deck>_讲解视频_带字幕.srt`, plus a hidden scratch workspace. Do not commit generated media, voice references, model caches, secrets, or machine-specific paths.

## Scripts

- `ppt_notes.py`: OOXML note extraction and missing-note detection.
- `pronunciation.py`: contextual pronunciation-plan application and audit records.
- `generate_narration.py`: one-load MLX Qwen3-TTS batch generation.
- `subtitle_alignment.py`: Whisper word-timestamp alignment and SRT writing.
- `render_subtitle_overlay.py`: transparent CJK subtitle frames and FFV1 overlay manifest.
- `verify_outputs.py`: measured timing manifests, ffprobe checks, and full decode validation.
- `build_narrated_video.py`: end-to-end orchestration.
