# Creating Narrated PPT Videos

An Agent Skill for turning PowerPoint speaker notes into synchronized Chinese and English subtitled videos with local voice cloning, contextual terminology pronunciation, SRT output, and platform publishing copy.

## What it does

- Checks that every slide has speaker notes and reports missing pages before synthesis.
- Generates one narration WAV per slide with local Qwen3-TTS.
- Uses measured audio durations to synchronize slide changes.
- Lets the Agent decide whether technical terms should be spoken as words or letter by letter. User pronunciation overrides take priority.
- Aligns Chinese and English subtitles to local Whisper word timestamps and produces hard-subtitled MP4s plus editable SRTs.
- Writes platform-specific Markdown copy for Xiaohongshu, Douyin, Bilibili, LinkedIn, and YouTube on every normal video run, even if the user only asked for the video.
- Verifies codecs, duration, slide boundaries, subtitle coverage, and full decoding.

## Install

Copy the `creating-narrated-ppt-videos/` directory into your local Skills directory:

```bash
cp -R creating-narrated-ppt-videos ~/.agents/skills/
```

The repository does not include voice references, presentations, generated media, model weights, or private configuration.

## Run

```bash
python3 creating-narrated-ppt-videos/scripts/build_narrated_video.py deck.pptx \
  --english-notes deck.english-notes.json \
  --social-copy deck.social-copy.json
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

The Skill creates a `<deck>_发布包/` delivery folder containing Chinese and English hard-subtitled MP4s, matching UTF-8 SRTs, and five platform-copy Markdown files. Those Markdown drafts are part of the default deliverable package, not an optional add-on. Subtitle-free video is retained only as a hidden intermediate and is not delivered.

## License

MIT. Models, fonts, and third-party tools retain their own licenses.
