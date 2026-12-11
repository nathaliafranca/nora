"""Test doubles. They exist ONLY in tests, so tests run fast, offline and deterministically.

- KeywordEmbedder: a bag-of-words vector. Texts sharing words are close. No model download.
- ScriptedLLM: returns answers decided by the test and records every prompt it received,
  so tests can assert what the model saw (e.g. never an unauthorized document).
"""

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Callable

from app.llm.providers import ChatMessage, Generation

_WORD = re.compile(r"[a-z0-9]+")
_STOP = {
    "a",
    "o",
    "as",
    "os",
    "de",
    "do",
    "da",
    "dos",
    "das",
    "e",
    "em",
    "no",
    "na",
    "um",
    "uma",
    "para",
    "por",
    "com",
    "que",
    "se",
    "ao",
    "eu",
    "meu",
    "minha",
    "posso",
    "como",
    "qual",
    "quais",
    "quando",
    "ha",
    "sao",
    "ser",
    "mais",
    "pelo",
    "pela",
}


def _words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return [w for w in _WORD.findall(text) if w not in _STOP and len(w) > 2]


class KeywordEmbedder:
    model_name = "test-keyword-embedder"
    dimension = 256

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in _words(text):
            index = int(hashlib.md5(word.encode(), usedforsecurity=False).hexdigest(), 16)
            vector[index % self.dimension] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


def cite_first(_: list[ChatMessage]) -> str:
    """Default behavior: answer using excerpt [1]."""
    return json.dumps(
        {"status": "answered", "answer": "Resposta com base no documento [1].", "citations": [1]}
    )


class ScriptedLLM:
    name = "scripted"
    model = "scripted-test-model"

    def __init__(self, respond: Callable[[list[ChatMessage]], str] = cite_first) -> None:
        self.respond = respond
        self.calls: list[list[ChatMessage]] = []

    def generate(self, messages: list[ChatMessage], json_mode: bool = True) -> Generation:
        self.calls.append(messages)
        return Generation(self.respond(messages), input_tokens=100, output_tokens=20)

    @property
    def prompts(self) -> str:
        return "\n".join(m.content for call in self.calls for m in call)
