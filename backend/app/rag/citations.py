"""Citation validation, done by plain code (no second model).

The model may only cite excerpts it actually received. Markers pointing anywhere else are
removed. An "answered" reply left with no valid citation is not grounded, so the engine
turns it into an abstention.
"""

import re
from dataclasses import dataclass

_MARKER = re.compile(r"\[(\d{1,3})\]")


@dataclass(frozen=True)
class ValidatedCitations:
    answer: str  # answer text with invalid markers removed
    labels: list[int]  # valid labels, sorted


def validate_citations(answer: str, declared: list[int], available: int) -> ValidatedCitations:
    valid_range = set(range(1, available + 1))
    in_text = {int(m) for m in _MARKER.findall(answer)}

    def keep_or_drop(match: re.Match[str]) -> str:
        return match.group(0) if int(match.group(1)) in valid_range else ""

    cleaned = _MARKER.sub(keep_or_drop, answer)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    labels = sorted((in_text | set(declared)) & valid_range)
    return ValidatedCitations(answer=cleaned, labels=labels)
