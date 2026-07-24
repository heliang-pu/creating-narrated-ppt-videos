---
name: creating-narrated-ppt-videos
description: Use when turning a PowerPoint (.pptx) with speaker notes into narrated Chinese and English videos, especially with local voice cloning, synchronized slide timing, terminology-aware pronunciation, subtitles, social publishing copy, or SRT output on macOS.
---

# Creating Narrated PPT Videos

Turn a fully-noted PowerPoint deck into Chinese and English hard-subtitled videos, editable SRT files, and platform-ready publishing copy. The source deck is never modified, and publishing copy is part of the default delivery rather than an optional extra.

## Required behavior

1. Extract every slide's speaker notes before rendering or synthesizing. If any note is empty, stop and report all missing slide numbers.
2. Resolve pronunciation before TTS. Keep the original wording for subtitles; apply pronunciation changes only to narration text. User or project overrides take precedence over contextual Agent judgment, bundled seeds, and acronym fallbacks. Decide from context whether a term is spoken as a word (`SLAM`, `LoRA`) or letter by letter (`VLA`, `VLM`, `OOD`). Read Arabic numerals in Mandarin, including integers, decimals, percentages, and numerals adjacent to Latin parameter units (`5B` → `五B`, never `five B`). Read year-like four-digit dates digit by digit (`2017` → `二零一七`, `2020年` → `二零二零年`) instead of cardinal-style `二千零一十七`.
3. Create a faithful, natural English spoken script for every speaker note, not a literal translation. Preserve slide numbers, technical meaning, quantities, and terminology, but rewrite sentence order and phrasing for an English explainer video: short active sentences, clear topic transitions, fewer stacked noun phrases, and no Chinglish or paper-abstract wording. Write it as a JSON list of `{"slide": 1, "text": "..."}` objects and pass it with `--english-notes`.
4. Use the local cloned voice by default from `NARRATED_PPT_REF_AUDIO`/`NARRATED_PPT_REF_TEXT`, then `~/Music/LocalTTS/VoiceClone/reference_clean.wav` and `reference_transcript.txt`. For English-specific cloning, prefer `NARRATED_PPT_REF_AUDIO_EN` / `NARRATED_PPT_REF_TEXT_EN` when available. Require audio and transcript together when overriding. Use the same voice identity for Chinese and English unless the user requests otherwise.
5. Measure each generated WAV with ffprobe. Keep each slide visible for its actual narration duration plus a 0.75-second page pause; never switch early.
6. Transcribe each WAV locally with `mlx_whisper --word-timestamps True`, align timestamps back to the corresponding Chinese or English note text, and stop if coverage is below 90% or cues cross a slide boundary.
7. Always write UTF-8 SRT. Use the Pillow transparent-overlay fallback when FFmpeg has no `subtitles`/libass filter. Keep subtitles bottom-centered, white, semi-transparent, and at most two lines. The subtitle box and every glyph must remain fully inside a conservative bottom safe area; never allow left/right clipping, off-screen overflow, or text cropped by the frame edge. If a cue would overflow, first reduce font size within a readable range, then rebalance the two-line break by clause or punctuation, and only then split the cue earlier. Prefer complete clauses so rapid fragments do not create a false impression of audio/subtitle drift. Merge overly short adjacent cues whenever space allows so the subtitle does not jump before the spoken clause finishes. For English, keep cues longer when space allows: about 110-130 characters per cue and 55-65 characters per line, but safe-area fit takes precedence over fixed character counts. Prefer sentence endings first, then commas/semicolons; avoid ending a cue on connectors such as `and`, `or`, `to`, `the`, or `of`. Keep Chinese near 50-80 characters per cue when layout permits, but shrink or rebalance before any clipping is allowed.
8. Always deliver both Chinese and English hard-subtitled videos. Do not publish a subtitle-free video. A clean intermediate may exist only inside the hidden scratch workspace.
9. After every successful full video build, always write five complete publishing drafts as UTF-8 Markdown in the same delivery folder: `小红书.md`, `抖音.md`, `B站.md`, `LinkedIn-English.md`, and `YouTube-English.md`. Do this even when the user only asked to "generate the video" and did not explicitly mention copywriting. Chinese platforms use Chinese; LinkedIn and YouTube use English. Include a strong title or hook, a concise summary, suitable tags or hashtags, and a platform-appropriate call to action. Do not merely translate one generic post across all platforms.
10. Verify H.264/AAC, 1920×1080, full decode, slide count, duration, alignment coverage, representative frames, both languages, and all five Markdown files before claiming completion.

## Command

Run the bundled entry point:

```bash
python3 creating-narrated-ppt-videos/scripts/build_narrated_video.py deck.pptx \
  --english-notes deck.english-notes.json \
  --social-copy deck.social-copy.json
```

Useful options:

```text
--dry-run                         validate notes, voice, and dependencies only
--output-dir DIR                  choose output directory
--ref-audio WAV --ref-text TXT    override the cloned voice as a pair
--ref-audio-en WAV --ref-text-en TXT  optional English-only cloned voice pair
--pronunciations JSON             pass Agent-resolved term readings
--english-notes JSON              English translation for every slide note
--social-copy JSON                five platform-specific publishing drafts
--english-only                    backfill English for an existing Chinese package
--slides 1-3,7                   smoke-test a subset after full note validation
--force                           replace existing output videos
```

The social-copy JSON must contain non-empty `xiaohongshu`, `douyin`, `bilibili`, `linkedin_en`, and `youtube_en` fields. For normal full builds, omitting this input is a workflow error rather than an acceptable simplification.

Use `--english-only` only when the Chinese subtitled video already exists and the user explicitly asks to backfill its missing English version. Point `--output-dir` at that video's existing folder. This mode must not modify or replace the Chinese video and does not require `--social-copy`.

By default, create a dedicated `<deck>_发布包/` folder beside the source deck. It contains `<deck>_中文讲解_带字幕.mp4`, `<deck>_中文讲解_带字幕.srt`, `<deck>_English_Narration_Subtitled.mp4`, `<deck>_English_Narration_Subtitled.srt`, and the five Markdown publishing drafts, plus a hidden scratch workspace. The publishing drafts are part of the required delivery bundle, not optional post-processing. Do not publish a subtitle-free MP4. Do not commit generated media, voice references, model caches, secrets, or machine-specific paths.

## Scripts

- `ppt_notes.py`: OOXML note extraction and missing-note detection.
- `pronunciation.py`: contextual pronunciation-plan application and audit records.
- `generate_narration.py`: one-load MLX Qwen3-TTS batch generation.
- `subtitle_alignment.py`: Whisper word-timestamp alignment and SRT writing.
- `render_subtitle_overlay.py`: transparent CJK subtitle frames and FFV1 overlay manifest.
- `repair_existing_subtitles.py`: batch-repair legacy Chinese subtitled videos after subtitle-safe-area or wrapping rules change.
- `verify_outputs.py`: measured timing manifests, ffprobe checks, and full decode validation.
- `write_social_copy.py`: validate and write the five platform Markdown drafts.
- `build_narrated_video.py`: end-to-end orchestration.
