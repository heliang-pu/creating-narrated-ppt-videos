#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


PLATFORMS = {
    "xiaohongshu": "小红书.md",
    "douyin": "抖音.md",
    "bilibili": "B站.md",
    "linkedin_en": "LinkedIn-English.md",
    "youtube_en": "YouTube-English.md",
}


def write_social_copy(source: Path, output_dir: Path):
    payload = json.loads(Path(source).read_text(encoding="utf-8"))
    missing = [key for key in PLATFORMS if not str(payload.get(key, "")).strip()]
    if missing:
        raise ValueError(f"social copy is missing non-empty fields: {missing}")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for key, filename in PLATFORMS.items():
        path = output_dir / filename
        path.write_text(str(payload[key]).strip() + "\n", encoding="utf-8")
        outputs[key] = str(path)
    return outputs


def main():
    parser = argparse.ArgumentParser(
        description="Write Chinese and English platform copy into a narrated-video delivery folder."
    )
    parser.add_argument("social_copy", type=Path, help="JSON containing all five platform fields")
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(write_social_copy(args.social_copy, args.output_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
