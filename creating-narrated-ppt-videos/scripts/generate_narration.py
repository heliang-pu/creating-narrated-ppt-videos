#!/usr/bin/env python3
import argparse
import json
import os
from pathlib import Path


DEFAULT_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-6bit"


def generate_batch(notes_json: Path, output_dir: Path, ref_audio: Path, ref_text_path: Path, model_name=DEFAULT_MODEL):
    os.environ.pop("HF_ENDPOINT", None)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model

    notes = json.loads(Path(notes_json).read_text(encoding="utf-8"))
    ref_text = Path(ref_text_path).read_text(encoding="utf-8").strip()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    model = load_model(model_path=model_name)
    for index, note in enumerate(notes, 1):
        slide = int(note["slide"])
        output = output_dir / f"slide-{slide:02d}.wav"
        if output.exists() and output.stat().st_size > 1000:
            print(f"[{index}/{len(notes)}] slide {slide}: keeping existing narration", flush=True)
            continue
        print(f"[{index}/{len(notes)}] slide {slide}: generating narration", flush=True)
        generate_audio(
            text=note["tts_text"],
            model=model,
            max_tokens=None,
            lang_code="Chinese",
            ref_audio=str(ref_audio),
            ref_text=ref_text,
            output_path=str(output_dir),
            file_prefix=f"slide-{slide:02d}",
            audio_format="wav",
            join_audio=True,
            verbose=False,
        )
        if not output.exists() or output.stat().st_size <= 1000:
            raise RuntimeError(f"narration was not created: {output}")


def main():
    parser = argparse.ArgumentParser(description="Generate per-slide narration with one Qwen3-TTS model load.")
    parser.add_argument("notes_json", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--ref-audio", type=Path, required=True)
    parser.add_argument("--ref-text", type=Path, required=True)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()
    generate_batch(args.notes_json, args.output_dir, args.ref_audio, args.ref_text, args.model)


if __name__ == "__main__":
    main()
