# Creating Narrated PPT Videos

An Agent Skill for turning PowerPoint speaker notes into synchronized narrated videos with local voice cloning, contextual terminology pronunciation, Whisper-aligned subtitles, and SRT output.

## What it does

- Checks that every slide has speaker notes and reports missing pages before synthesis.
- Generates one narration WAV per slide with local Qwen3-TTS.
- Uses measured audio durations to synchronize slide changes.
- Lets the Agent decide whether technical terms should be spoken as words or letter by letter. User pronunciation overrides take priority.
- Aligns subtitles to local Whisper word timestamps and produces both hard-subtitled MP4 and editable SRT.
- Verifies codecs, duration, slide boundaries, subtitle coverage, and full decoding.

## Install

Copy the `creating-narrated-ppt-videos/` directory into your local Skills directory:

```bash
cp -R creating-narrated-ppt-videos ~/.agents/skills/
```

The repository does not include voice references, presentations, generated media, model weights, or private configuration.

## Run

```bash
python3 creating-narrated-ppt-videos/scripts/build_narrated_video.py deck.pptx
```

The default cloned voice is resolved from:

```text
NARRATED_PPT_REF_AUDIO
NARRATED_PPT_REF_TEXT
```

If those variables are unset, the Skill checks `~/Music/LocalTTS/VoiceClone/` for the reference WAV and transcript. Override both together when using another voice:

```bash
python3 creating-narrated-ppt-videos/scripts/build_narrated_video.py deck.pptx \
  --ref-audio /path/reference.wav \
  --ref-text /path/reference.txt
```

Use `--dry-run` to validate notes and dependencies without generating media. Use `--slides 1-2` for a small smoke test after the full deck passes note validation.

## Outputs

The Skill writes a clean narrated MP4, a hard-subtitled MP4, an editable UTF-8 SRT, and a scratch workspace containing timing, pronunciation, alignment, and QA manifests.

## License

MIT. Models, fonts, and third-party tools retain their own licenses.
