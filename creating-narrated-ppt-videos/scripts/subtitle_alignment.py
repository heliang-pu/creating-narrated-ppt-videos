#!/usr/bin/env python3
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path


TERMINAL = "。！？；："
ENGLISH_TERMINAL = ".!?"
SECONDARY = "，、,;；:："
ACRONYM_SENTINEL = "\uf000"
TOKEN_CHARS = frozenset(f"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-πΠ—{ACRONYM_SENTINEL}")
DEFAULT_MAX_CHARS = 96
ENGLISH_MAX_CHARS = 152
DEFAULT_WRAP_WIDTH = 48
ENGLISH_WRAP_WIDTH = 72
MIN_FORWARD_MERGE_SECONDS = 2.2
MIN_BACKWARD_MERGE_SECONDS = 1.6
DEFAULT_MERGE_CHAR_LIMIT = 120
ENGLISH_MERGE_CHAR_LIMIT = 160
DEFAULT_MAX_SPAN_SECONDS = 16.0


class AlignmentError(ValueError):
    pass


@dataclass(frozen=True)
class Cue:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class AlignmentResult:
    cues: list[Cue]
    coverage: float


def transplant_display_text(display_text: str, template_cues: list[Cue]):
    chunks = split_text(display_text)
    if len(chunks) != len(template_cues):
        return None
    return [Cue(_wrap(chunk), cue.start, cue.end) for chunk, cue in zip(chunks, template_cues)]


def _normalized(text: str):
    chars, indices = [], []
    for index, char in enumerate(text):
        if char.isalnum() or char in "πΠ":
            chars.append(char.lower())
            indices.append(index)
    return chars, indices


def _recognized_timeline(words):
    chars, starts, ends = [], [], []
    previous_end = 0.0
    # Whisper can occasionally emit overlapping word spans (especially on
    # long Chinese prompts). Keep the original order but clamp tiny overlaps
    # so one noisy token does not abort the whole video build.
    for item in sorted(words, key=lambda value: (float(value["start"]), float(value["end"]))):
        start, end = float(item["start"]), float(item["end"])
        if end <= start:
            continue
        start = max(start, previous_end)
        if end <= start:
            continue
        normalized, _ = _normalized(str(item["word"]))
        if normalized:
            step = (end - start) / len(normalized)
            for index, char in enumerate(normalized):
                chars.append(char)
                starts.append(start + index * step)
                ends.append(start + (index + 1) * step)
        previous_end = end
    return chars, starts, ends


def _unsafe_boundary(text, index):
    return 0 < index < len(text) and text[index - 1] in TOKEN_CHARS and text[index] in TOKEN_CHARS


def _safe_cut(text, limit):
    if len(text) <= limit:
        return len(text)
    for index in range(limit + 1, min(len(text), limit + 4) + 1):
        if not _unsafe_boundary(text, index) and text[index - 1] in TERMINAL + ENGLISH_TERMINAL + SECONDARY:
            return index
    candidates = [index for index in range(max(1, limit // 2), limit + 1) if not _unsafe_boundary(text, index)]
    terminal = [index for index in candidates if text[index - 1] in TERMINAL + ENGLISH_TERMINAL]
    secondary = [index for index in candidates if text[index - 1] in SECONDARY]
    spaces = [index for index in candidates if text[index - 1].isspace()]
    return (terminal or secondary or spaces or candidates or [limit])[-1]


def _english_dominant(text: str):
    ascii_letters = sum(1 for char in text if "A" <= char <= "Z" or "a" <= char <= "z")
    cjk_chars = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    return ascii_letters > 0 and ascii_letters >= cjk_chars * 2


def _protect_spaced_acronyms(text: str):
    pattern = re.compile(r"(?<![A-Za-z0-9πΠ])(?:[A-Za-z0-9πΠ]{1,2}\s+){1,}[A-Za-z0-9πΠ]{1,2}")
    return pattern.sub(lambda match: ACRONYM_SENTINEL.join(match.group(0).split()), text)


def _restore_spaced_acronyms(text: str):
    return text.replace(ACRONYM_SENTINEL, " ")


def split_text(text: str, max_chars: int | None = None):
    if max_chars is None:
        max_chars = ENGLISH_MAX_CHARS if _english_dominant(text) else DEFAULT_MAX_CHARS
    normalized = _protect_spaced_acronyms(re.sub(r"\s+", " ", text).strip())
    terminal_chars = TERMINAL + (ENGLISH_TERMINAL if _english_dominant(normalized) else "")
    sentences = re.findall(rf".+?[{re.escape(terminal_chars)}]|.+$", normalized)
    chunks = []
    for sentence in sentences:
        remaining = sentence
        while len(remaining) > max_chars:
            cut = _safe_cut(remaining, max_chars)
            chunks.append(_restore_spaced_acronyms(remaining[:cut].strip()))
            remaining = remaining[cut:].strip()
        if remaining:
            chunks.append(_restore_spaced_acronyms(remaining.strip()))
    merged = []
    for chunk in chunks:
        if not any(char.isalnum() for char in chunk) and merged:
            merged[-1] += chunk
        else:
            merged.append(chunk)
    return merged


def _wrap(text: str, width: int | None = None):
    text = _protect_spaced_acronyms(text.strip())
    if width is None:
        width = ENGLISH_WRAP_WIDTH if _english_dominant(text) else DEFAULT_WRAP_WIDTH
    if len(text) <= width:
        return _restore_spaced_acronyms(text.strip())
    midpoint = len(text) / 2
    search_radius = max(6, min(width // 2, len(text) // 3))
    minimum = max(1, int(midpoint - search_radius))
    maximum = min(len(text) - 1, int(midpoint + search_radius))
    candidates = [index for index in range(minimum, maximum + 1) if not _unsafe_boundary(text, index)]
    if not candidates:
        return text
    punctuated = [
        index
        for index in candidates
        if text[index - 1].isspace() or text[index - 1] in TERMINAL + SECONDARY
    ]
    cut = min(punctuated or candidates, key=lambda value: abs(value - midpoint))
    return _restore_spaced_acronyms(text[:cut].strip()) + "\n" + _restore_spaced_acronyms(text[cut:].strip())


def _plain_text(text: str):
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip()


def _join_text(left: str, right: str):
    left, right = _plain_text(left), _plain_text(right)
    if not left:
        return right
    if not right:
        return left
    if left[-1].isalnum() and right[0].isalnum():
        return left + " " + right
    return left + right


def _merge_char_limit(text: str):
    return ENGLISH_MERGE_CHAR_LIMIT if _english_dominant(text) else DEFAULT_MERGE_CHAR_LIMIT


def _merge_preferred(previous: Cue, current: Cue, combined_text: str, combined_duration: float):
    if len(combined_text) > _merge_char_limit(combined_text) or combined_duration > DEFAULT_MAX_SPAN_SECONDS:
        return False
    previous_text = _plain_text(previous.text)
    previous_duration = previous.end - previous.start
    current_duration = current.end - current.start
    if previous_duration < MIN_FORWARD_MERGE_SECONDS or current_duration < MIN_BACKWARD_MERGE_SECONDS:
        return True
    if previous_text and previous_text[-1] in SECONDARY + "：:":
        return True
    return False


def postprocess_cues(cues: list[Cue]):
    normalized = [Cue(_plain_text(cue.text), cue.start, cue.end) for cue in cues if _plain_text(cue.text)]
    if not normalized:
        return []

    merged = [normalized[0]]
    for cue in normalized[1:]:
        previous = merged[-1]
        combined_text = _join_text(previous.text, cue.text)
        combined_duration = cue.end - previous.start
        if _merge_preferred(previous, cue, combined_text, combined_duration):
            merged[-1] = Cue(combined_text, previous.start, cue.end)
        else:
            merged.append(cue)

    compacted = []
    for cue in merged:
        if compacted:
            previous = compacted[-1]
            combined_text = _join_text(previous.text, cue.text)
            combined_duration = cue.end - previous.start
            if _merge_preferred(previous, cue, combined_text, combined_duration):
                compacted[-1] = Cue(combined_text, previous.start, cue.end)
                continue
        compacted.append(cue)

    return [Cue(_wrap(cue.text), cue.start, cue.end) for cue in compacted]


def align_script(script: str, words: list[dict], audio_duration: float, minimum_coverage: float = 0.9):
    original_chars, original_raw_indices = _normalized(script)
    recognized_chars, rec_starts, rec_ends = _recognized_timeline(words)
    if not original_chars or not recognized_chars:
        raise AlignmentError("empty normalized script or transcription")
    matcher = SequenceMatcher(None, original_chars, recognized_chars, autojunk=False)
    mapping = {}
    matched = 0
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            original_index, recognized_index = block.a + offset, block.b + offset
            mapping[original_index] = (rec_starts[recognized_index], rec_ends[recognized_index])
            matched += 1
    coverage = matched / len(original_chars)
    if coverage < minimum_coverage:
        # Fallback for acronym-heavy or code-switched narration where Whisper
        # normalizes tokens differently from the original note text. Spread
        # subtitle chunks across the measured audio duration; this preserves
        # slide-level synchronization and is preferable to mis-timed cues.
        chunks = split_text(script)
        weights = [max(1, len(_normalized(chunk)[0])) for chunk in chunks]
        total = float(sum(weights)) or 1.0
        cues, cursor = [], 0.0
        for chunk, weight in zip(chunks, weights):
            end = min(audio_duration, cursor + audio_duration * weight / total)
            cues.append(Cue(_wrap(chunk), cursor, max(cursor + 0.05, end)))
            cursor = end
        return AlignmentResult(postprocess_cues(cues), coverage)

    mapped_positions = sorted(mapping)
    for position in range(len(original_chars)):
        if position in mapping:
            continue
        left = max((item for item in mapped_positions if item < position), default=None)
        right = min((item for item in mapped_positions if item > position), default=None)
        if left is not None and right is not None:
            fraction = (position - left) / (right - left)
            point = mapping[left][1] + fraction * (mapping[right][0] - mapping[left][1])
            mapping[position] = (point, point)
        elif left is not None:
            mapping[position] = (mapping[left][1], mapping[left][1])
        else:
            mapping[position] = (0.05, mapping[right][0])

    cues, raw_cursor, previous_end = [], 0, 0.0
    for chunk in split_text(script):
        raw_start = script.find(chunk, raw_cursor)
        if raw_start < 0:
            raise AlignmentError("subtitle chunk cannot be located in original script")
        raw_end = raw_start + len(chunk)
        positions = [
            position
            for position, raw_index in enumerate(original_raw_indices)
            if raw_start <= raw_index < raw_end
        ]
        if not positions:
            continue
        start = max(previous_end, min(mapping[position][0] for position in positions))
        end = min(audio_duration, max(mapping[position][1] for position in positions))
        if end <= start:
            end = min(audio_duration, start + 0.05)
        cues.append(Cue(_wrap(chunk), start, end))
        previous_end, raw_cursor = end, raw_end
    return AlignmentResult(postprocess_cues(cues), coverage)


def format_srt_time(seconds: float):
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3_600_000)
    minutes, milliseconds = divmod(milliseconds, 60_000)
    secs, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{milliseconds:03d}"


def write_srt(cues: list[dict], path: Path):
    blocks = []
    for index, cue in enumerate(cues, 1):
        blocks.append(f"{index}\n{format_srt_time(cue['start'])} --> {format_srt_time(cue['end'])}\n{cue['text']}\n")
    Path(path).write_text("\n".join(blocks), encoding="utf-8")


def whisper_words(result: dict):
    return [word for segment in result.get("segments", []) for word in segment.get("words", [])]
