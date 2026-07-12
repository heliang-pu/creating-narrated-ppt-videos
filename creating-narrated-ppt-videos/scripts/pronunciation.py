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
    return PronunciationResult(transformed, audit)
