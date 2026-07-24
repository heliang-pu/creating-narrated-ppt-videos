#!/usr/bin/env python3
import argparse
import json
import os
import re
import wave
from pathlib import Path


DEFAULT_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-6bit"
DEFAULT_ENGLISH_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-6bit"
DEFAULT_ENGLISH_VOICE = "ryan"


def _english_chunks(text, limit=180):
    sentences = [
        item.strip()
        for item in re.split(r"(?<=[.!?])(?:[\"']+)?\s+", text)
        if item.strip()
    ]
    pieces = []
    for sentence in sentences:
        clauses = [
            item.strip()
            for item in re.split(r"(?<=[,;:])\s+", sentence)
            if item.strip()
        ]
        for clause in clauses:
            if len(clause) <= limit:
                pieces.append(clause)
                continue
            words = clause.split()
            current = []
            for word in words:
                candidate = " ".join(current + [word])
                if current and len(candidate) > limit:
                    pieces.append(" ".join(current))
                    current = [word]
                else:
                    current.append(word)
            if current:
                pieces.append(" ".join(current))
    chunks = []
    for piece in pieces:
        if chunks and len(chunks[-1]) + 1 + len(piece) <= limit:
            chunks[-1] += " " + piece
        else:
            chunks.append(piece)
    return chunks


def _join_wavs(parts, output, pause_seconds=0.18):
    with wave.open(str(parts[0]), "rb") as first:
        params = first.getparams()
        frames = [first.readframes(first.getnframes())]
    silence = b"\x00" * int(params.framerate * pause_seconds) * params.nchannels * params.sampwidth
    for part in parts[1:]:
        with wave.open(str(part), "rb") as source:
            if (
                source.getnchannels(),
                source.getsampwidth(),
                source.getframerate(),
            ) != (params.nchannels, params.sampwidth, params.framerate):
                raise ValueError(f"incompatible WAV part: {part}")
            frames.extend([silence, source.readframes(source.getnframes())])
    with wave.open(str(output), "wb") as target:
        target.setparams(params)
        for frame in frames:
            target.writeframes(frame)


def generate_batch(
    notes_json: Path,
    output_dir: Path,
    ref_audio: Path,
    ref_text_path: Path,
    model_name=None,
    language="Chinese",
):
    os.environ.pop("HF_ENDPOINT", None)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model

    notes = json.loads(Path(notes_json).read_text(encoding="utf-8"))
    ref_text = Path(ref_text_path).read_text(encoding="utf-8").strip()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    model_name = model_name or (DEFAULT_ENGLISH_MODEL if language == "English" else DEFAULT_MODEL)
    model = load_model(model_path=model_name)
    english_has_reference = language == "English" and bool(ref_audio and ref_text)
    for index, note in enumerate(notes, 1):
        slide = int(note["slide"])
        output = output_dir / f"slide-{slide:02d}.wav"
        if output.exists() and output.stat().st_size > 1000:
            print(f"[{index}/{len(notes)}] slide {slide}: keeping existing narration", flush=True)
            continue
        print(f"[{index}/{len(notes)}] slide {slide}: generating narration", flush=True)
        chunks = _english_chunks(note["tts_text"]) if language == "English" else [note["tts_text"]]
        parts = []
        for part_index, chunk in enumerate(chunks, 1):
            prefix = (
                f"slide-{slide:02d}"
                if len(chunks) == 1
                else f"slide-{slide:02d}-part-{part_index:02d}"
            )
            generate_audio(
                text=chunk,
                model=model,
                max_tokens=None,
                lang_code=language,
                voice=(DEFAULT_ENGLISH_VOICE if language == "English" else None),
                ref_audio=(str(ref_audio) if english_has_reference or language != "English" else None),
                ref_text=(ref_text if english_has_reference or language != "English" else None),
                output_path=str(output_dir),
                file_prefix=prefix,
                audio_format="wav",
                join_audio=True,
                verbose=False,
            )
            parts.append(output_dir / f"{prefix}.wav")
        if len(parts) > 1:
            _join_wavs(parts, output)
        if not output.exists() or output.stat().st_size <= 1000:
            raise RuntimeError(f"narration was not created: {output}")


def main():
    parser = argparse.ArgumentParser(description="Generate per-slide narration with one Qwen3-TTS model load.")
    parser.add_argument("notes_json", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--ref-audio", type=Path, required=True)
    parser.add_argument("--ref-text", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--language", choices=["Chinese", "English"], default="Chinese")
    args = parser.parse_args()
    generate_batch(
        args.notes_json,
        args.output_dir,
        args.ref_audio,
        args.ref_text,
        args.model,
        args.language,
    )


if __name__ == "__main__":
    main()
