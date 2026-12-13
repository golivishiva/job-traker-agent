"""One small function for talking to any supported AI provider.

We call each provider's HTTP API directly with `requests`, so there is no
provider-specific SDK to install and break.
"""
from __future__ import annotations

import json
import re
from typing import Dict

import requests

from .config import Settings

TIMEOUT = 60


class LLMError(Exception):
    pass


def complete(settings: Settings, system: str, user: str, max_tokens: int = 1200) -> str:
    if not settings.llm_enabled:
        raise LLMError("LLM is not configured (set LLM_PROVIDER and LLM_API_KEY in .env).")
    try:
        if settings.provider == "anthropic":
            r = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": settings.api_key, "anthropic-version": "2023-06-01",
                         "content-type": "application/json"},
                json={"model": settings.model, "max_tokens": max_tokens, "system": system,
                      "messages": [{"role": "user", "content": user}]},
                timeout=TIMEOUT)
            _check(r)
            return "".join(b.get("text", "") for b in r.json().get("content", []))
        if settings.provider == "gemini":
            url = ("https://generativelanguage.googleapis.com/v1beta/models/"
                   f"{settings.model}:generateContent")
            r = requests.post(
                url, headers={"x-goog-api-key": settings.api_key,
                              "content-type": "application/json"},
                json={"systemInstruction": {"parts": [{"text": system}]},
                      "contents": [{"role": "user", "parts": [{"text": user}]}],
                      "generationConfig": {"maxOutputTokens": max_tokens}},
                timeout=TIMEOUT)
            _check(r)
            parts = r.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        if settings.provider == "openai":   # also works for Groq / OpenRouter via OPENAI_BASE_URL
            r = requests.post(
                settings.openai_base_url,
                headers={"Authorization": f"Bearer {settings.api_key}",
                         "content-type": "application/json"},
                json={"model": settings.model, "max_tokens": max_tokens,
                      "messages": [{"role": "system", "content": system},
                                   {"role": "user", "content": user}]},
                timeout=TIMEOUT)
            _check(r)
            return r.json()["choices"][0]["message"]["content"]
    except LLMError:
        raise
    except Exception as exc:  # network errors, bad JSON shape...
        raise LLMError(f"{type(exc).__name__}: {exc}") from exc
    raise LLMError(f"Unknown provider: {settings.provider}")


def _check(r: requests.Response) -> None:
    if r.status_code >= 400:
        raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")


def extract_json(text: str) -> Dict:
    """Pull the first JSON object out of a model reply (handles ```json fences)."""
    text = re.sub(r"```(?:json)?", "", text or "")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise LLMError("No JSON object in model reply.")
    return json.loads(text[start:end + 1])
