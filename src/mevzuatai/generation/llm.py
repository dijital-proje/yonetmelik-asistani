"""LLM providers behind core.interfaces.LLMProvider.

- ollama (default, local): Ollama /api/chat
- openai: any OpenAI-compatible /chat/completions endpoint (vLLM, LM Studio, ...)
- anthropic: Anthropic API via the official SDK (see generation/anthropic_provider.py)
External providers are only used when explicitly enabled in .env (KVKK, see brief §7).
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence

import httpx

from mevzuatai.core.config import Settings
from mevzuatai.core.interfaces import ChatMessage, LLMProvider


def _msgs(messages: Sequence[ChatMessage]) -> list[dict[str, str]]:
    return [{"role": m.role, "content": m.content} for m in messages]


class OllamaProvider:
    def __init__(
        self, base_url: str, model: str, timeout: float = 300.0, num_ctx: int = 8192
    ) -> None:
        self.name = f"ollama:{model}"
        self.num_ctx = num_ctx
        self.model = model
        self._client = httpx.Client(base_url=base_url, timeout=timeout)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        body: dict = {
            "model": self.model,
            "messages": _msgs(messages),
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": self.num_ctx,
            },
        }
        if json_mode:
            body["format"] = "json"
        r = self._client.post("/api/chat", json=body)
        r.raise_for_status()
        return str(r.json()["message"]["content"])

    def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> Iterator[str]:
        body = {
            "model": self.model,
            "messages": _msgs(messages),
            "stream": True,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": self.num_ctx,
            },
        }
        with self._client.stream("POST", "/api/chat", json=body) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                if chunk := data.get("message", {}).get("content"):
                    yield chunk
                if data.get("done"):
                    break


class OpenAICompatibleProvider:
    def __init__(
        self, base_url: str, api_key: str | None, model: str, timeout: float = 300.0
    ) -> None:
        self.name = f"openai:{model}"
        self.model = model
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(base_url=base_url, headers=headers, timeout=timeout)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        body: dict = {
            "model": self.model,
            "messages": _msgs(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        r = self._client.post("/chat/completions", json=body)
        r.raise_for_status()
        return str(r.json()["choices"][0]["message"]["content"])

    def stream(
        self, messages: Sequence[ChatMessage], *, temperature: float = 0.0, max_tokens: int = 1024
    ) -> Iterator[str]:
        body = {
            "model": self.model,
            "messages": _msgs(messages),
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        with self._client.stream("POST", "/chat/completions", json=body) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data: ") or line.strip() == "data: [DONE]":
                    continue
                delta = json.loads(line[6:])["choices"][0].get("delta", {})
                if chunk := delta.get("content"):
                    yield chunk


def build_llm(
    settings: Settings,
    provider: str | None = None,
    model: str | None = None,
    num_ctx: int = 8192,
) -> LLMProvider:
    """num_ctx only applies to Ollama, which silently drops the start of longer prompts."""
    p = provider or settings.llm_provider
    if p == "ollama":
        return OllamaProvider(settings.ollama_url, model or settings.llm_model, num_ctx=num_ctx)
    if p == "openai":
        return OpenAICompatibleProvider(
            settings.openai_base_url, settings.openai_api_key, model or settings.llm_model
        )
    if p == "anthropic":
        from mevzuatai.generation.anthropic_provider import AnthropicProvider

        anthropic_model = model or settings.anthropic_model
        if not anthropic_model:
            raise ValueError("anthropic sağlayıcısı için MEVZUATAI_ANTHROPIC_MODEL ayarlanmalı")
        return AnthropicProvider(settings.anthropic_api_key, anthropic_model)
    raise ValueError(f"Bilinmeyen LLM sağlayıcısı: {p}")
