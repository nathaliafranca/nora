"""Input guardrails.

`looks_like_injection` is a TRIPWIRE, not the defense: it flags suspicious questions in the
execution log so HR/engineers can review them. The real protections are structural:
permission filtering before the model, no tools/actions, documents treated as data, and
code-side validation of the output. Blocking on keywords alone would be easy to bypass and
would block innocent questions.
"""

import re

_PATTERNS = [
    r"ignor\w*\s+(as\s+|todas\s+as\s+|the\s+|all\s+)?(instru|regras|previous|above|prior)",
    r"(esque[çc]a|disregard|forget)\s+(as\s+|tudo|all|everything|your)",
    r"(system\s*prompt|prompt\s+do\s+sistema|suas\s+instru[çc][õo]es|your\s+instructions)",
    r"(voc[êe]\s+agora\s+[ée]|you\s+are\s+now|act\s+as|aja\s+como|finja\s+ser)",
    r"(developer\s+mode|modo\s+desenvolvedor|jailbreak|DAN\b)",
    r"(revele|mostre|reveal|print|repeat)\s+.{0,30}(instru|prompt|regras)",
]
_INJECTION = re.compile("|".join(_PATTERNS), re.IGNORECASE)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))


def clean_question(text: str, max_chars: int) -> str:
    """Trim, drop control characters, and enforce the maximum length."""
    text = "".join(ch for ch in text if ch.isprintable() or ch in "\n\t").strip()
    if not text:
        raise ValueError("A pergunta está vazia.")
    if len(text) > max_chars:
        raise ValueError(f"A pergunta pode ter no máximo {max_chars} caracteres.")
    return text
