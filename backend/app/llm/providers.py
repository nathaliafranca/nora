"""Text generation providers behind one small interface.

The RAG engine only knows `LLMProvider.generate`. Switching from a local model (Ollama) to an
API is a configuration change, not a code change. Both providers talk HTTP directly with
httpx, so there is no vendor SDK to learn.
"""

from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings


class LLMError(RuntimeError):
    """The model could not be reached or returned something unusable."""


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass(frozen=True)
class Generation:
    text: str
    input_tokens: int | None
    output_tokens: int | None


class LLMProvider(Protocol):
    name: str
    model: str

    def generate(self, messages: list[ChatMessage], json_mode: bool = True) -> Generation: ...


class OllamaProvider:
    """Local models served by Ollama (https://ollama.com). Free and private."""

    name = "ollama"

    def __init__(
        self, base_url: str, model: str, temperature: float, timeout: float, think: bool = False
    ) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + "/api/chat"
        self._temperature = temperature
        self._timeout = timeout
        self._think = think

    def generate(self, messages: list[ChatMessage], json_mode: bool = True) -> Generation:
        body: dict = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": self._temperature},
            # Reasoning models (qwen3.x) "think" before answering. On a CPU-only laptop that
            # took 212 s per answer vs 6 s without it, for this short extraction-style task.
            "think": self._think,
        }
        if json_mode:
            body["format"] = "json"
        data = _post(self._url, body, headers={}, timeout=self._timeout)
        try:
            text = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError("Unexpected response from Ollama") from exc
        return Generation(text, data.get("prompt_eval_count"), data.get("eval_count"))


class OpenAICompatibleProvider:
    """Any API that speaks the OpenAI chat-completions format (OpenAI, Groq, OpenRouter...)."""

    name = "openai_compatible"

    def __init__(
        self, base_url: str, model: str, api_key: str | None, temperature: float, timeout: float
    ) -> None:
        if not api_key:
            raise ValueError("NORA_LLM_API_KEY is required for the openai_compatible provider")
        self.model = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._temperature = temperature
        self._timeout = timeout

    def generate(self, messages: list[ChatMessage], json_mode: bool = True) -> Generation:
        body: dict = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self._temperature,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        data = _post(self._url, body, headers=self._headers, timeout=self._timeout)
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Unexpected response from the model API") from exc
        usage = data.get("usage") or {}
        return Generation(text, usage.get("prompt_tokens"), usage.get("completion_tokens"))


def _post(url: str, body: dict, headers: dict, timeout: float) -> dict:
    try:
        response = httpx.post(url, json=body, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response.json()
    except httpx.TimeoutException as exc:
        raise LLMError("The model took too long to answer") from exc
    except httpx.HTTPStatusError as exc:
        # Never echo the response body: it may contain request details.
        raise LLMError(f"Model API returned HTTP {exc.response.status_code}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise LLMError("Could not reach the model") from exc


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            settings.llm_base_url,
            settings.llm_model,
            settings.llm_temperature,
            settings.llm_timeout_seconds,
            think=settings.llm_think,
        )
    return OpenAICompatibleProvider(
        settings.llm_base_url,
        settings.llm_model,
        settings.llm_api_key,
        settings.llm_temperature,
        settings.llm_timeout_seconds,
    )
