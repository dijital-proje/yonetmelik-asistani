"""Optional Anthropic provider (official `anthropic` SDK). Install with `uv sync --extra anthropic`
and enable via MEVZUATAI_LLM_PROVIDER=anthropic + MEVZUATAI_ANTHROPIC_API_KEY + MEVZUATAI_ANTHROPIC_MODEL in .env."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

from mevzuatai.core.interfaces import ChatMessage

# Server-side fallback: if a request is declined by a safety classifier, the API re-runs it
# on Anthropic's recommended fallback model instead of returning a refusal.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    def __init__(
        self, api_key: str | None, model: str, effort: str = "low"
    ) -> None:
        import anthropic

        self.name = f"anthropic:{model}"
        self.model = model
        # Short, grounded answers over retrieved articles: low effort keeps latency down.
        self.effort = effort
        self._client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()

    def _split(self, messages: Sequence[ChatMessage]) -> tuple[str, list[dict[str, str]]]:
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        rest = [{"role": m.role, "content": m.content} for m in messages if m.role != "system"]
        return system, rest

    def _params(self, messages: Sequence[ChatMessage], max_tokens: int) -> dict[str, Any]:
        system, msgs = self._split(messages)
        return {
            "model": self.model,
            # Thinking is adaptive by default on this model; budget is the model's own.
            "max_tokens": max(max_tokens, 16000),
            "system": system,
            "messages": msgs,
            "output_config": {"effort": self.effort},
            "betas": [_FALLBACK_BETA],
            "fallbacks": "default",
        }

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,  # not supported by current Anthropic models; ignored
        max_tokens: int = 1024,
        json_mode: bool = False,  # JSON is requested via the prompt
    ) -> str:
        with self._client.beta.messages.stream(**self._params(messages, max_tokens)) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            return ""
        return "".join(b.text for b in msg.content if b.type == "text")

    def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> Iterator[str]:
        with self._client.beta.messages.stream(**self._params(messages, max_tokens)) as stream:
            yield from stream.text_stream
