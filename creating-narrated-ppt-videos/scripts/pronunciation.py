#!/usr/bin/env python3
import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PlanEntry:
    term: str
    spoken: str
    source: str
    style: str
    rationale: str


@dataclass(frozen=True)
class AuditEntry:
    term: str
    spoken: str
    source: str
    start: int
    end: int


@dataclass(frozen=True)
class PronunciationResult:
    text: str
    audit: list[AuditEntry]


def load_mapping(path: Path) -> dict[str, str]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        raise ValueError(f"pronunciation mapping must contain string pairs: {path}")
    return data


def resolve_plan(terms, user_overrides, agent_decisions, seeds, conventions) -> dict[str, PlanEntry]:
    plan = {}
    spoken_words = set(conventions.get("spoken_words", []))
    letter_terms = set(conventions.get("letter_by_letter", []))
    all_terms = set(terms) | set(seeds) | set(agent_decisions) | set(user_overrides)
    for term in all_terms:
        if term in user_overrides:
            spoken, source, style = user_overrides[term], "user", "override"
        elif term in agent_decisions:
            spoken, source, style = agent_decisions[term], "agent", "contextual"
        elif term in seeds:
            spoken, source, style = seeds[term], "seed", "mapped"
        elif term in spoken_words:
            spoken, source, style = term, "convention", "word"
        elif term in letter_terms or re.fullmatch(r"[A-Z]{2,5}", term):
            spoken, source, style = " ".join(term), "fallback", "letters"
        else:
            continue
        plan[term] = PlanEntry(term, spoken, source, style, f"{style} reading from {source}")
    return plan


def _term_pattern(term: str) -> re.Pattern:
    return re.compile(rf"(?<![A-Za-z0-9_]){re.escape(term)}(?![A-Za-z_])")


_ZH_DIGITS = "零一二三四五六七八九"
_ZH_SMALL_UNITS = ("", "十", "百", "千")
_ZH_BIG_UNITS = ("", "万", "亿", "兆")
_YEAR_PATTERN = re.compile(r"(?<!\d)(19\d{2}|20[0-3]\d)(?![\dA-Za-z])")


def _four_digits_to_zh(value: int) -> str:
    if value == 0:
        return ""
    digits = [value // 1000, value // 100 % 10, value // 10 % 10, value % 10]
    parts = []
    pending_zero = False
    for index, digit in enumerate(digits):
        unit_index = 3 - index
        if digit == 0:
            if parts:
                pending_zero = True
            continue
        if pending_zero:
            parts.append("零")
            pending_zero = False
        parts.append(_ZH_DIGITS[digit] + _ZH_SMALL_UNITS[unit_index])
    return "".join(parts)


def _integer_to_zh(raw: str) -> str:
    value = int(raw)
    if value == 0:
        return "零"
    groups = []
    while value:
        groups.append(value % 10000)
        value //= 10000
    parts = []
    need_zero = False
    for index in range(len(groups) - 1, -1, -1):
        group = groups[index]
        if group == 0:
            if parts:
                need_zero = True
            continue
        if parts and (need_zero or group < 1000):
            parts.append("零")
        parts.append(_four_digits_to_zh(group) + _ZH_BIG_UNITS[index])
        need_zero = False
    result = "".join(parts)
    if result.startswith("一十"):
        result = result[1:]
    return result


def _number_to_zh(raw: str) -> str:
    if "." not in raw:
        return _integer_to_zh(raw)
    integer, fraction = raw.split(".", 1)
    return _integer_to_zh(integer) + "点" + "".join(_ZH_DIGITS[int(char)] for char in fraction)


def _year_to_zh(raw: str) -> str:
    return "".join(_ZH_DIGITS[int(char)] for char in raw)


def normalize_arabic_numbers(text: str) -> str:
    """Render Arabic numerals as natural Mandarin while preserving adjacent Latin units."""
    text = _YEAR_PATTERN.sub(lambda match: _year_to_zh(match.group(1)), text)
    text = re.sub(
        r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])",
        lambda match: _integer_to_zh(match.group(0).replace(",", "")),
        text,
    )
    text = re.sub(
        r"(?<![\d.])(\d+(?:\.\d+)?)\s*%",
        lambda match: "百分之" + _number_to_zh(match.group(1)),
        text,
    )
    return re.sub(
        r"(?<![\d.])\d+(?:\.\d+)?(?!\d)",
        lambda match: _number_to_zh(match.group(0)),
        text,
    )


def apply_pronunciation_plan(text: str, plan: dict[str, PlanEntry]) -> PronunciationResult:
    transformed = text
    audit = []
    for term in sorted(plan, key=len, reverse=True):
        entry = plan[term]
        pattern = _term_pattern(term)
        matches = list(pattern.finditer(transformed))
        if not matches:
            continue
        for match in matches:
            audit.append(AuditEntry(term, entry.spoken, entry.source, match.start(), match.end()))
        transformed = pattern.sub(entry.spoken, transformed)
    transformed = normalize_arabic_numbers(transformed)
    return PronunciationResult(transformed, audit)
