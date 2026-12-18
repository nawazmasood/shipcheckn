"""Groq (OpenAI-compatible) chat client. Used as a hosted alternative to Ollama."""
from __future__ import annotations

import json
from typing import Optional

import httpx

import config


def available() -> bool:
    return bool(config.GROQ_API_KEY)


def chat_json(system: str, user: str) -> Optional[dict]:
    try:
        r = httpx.post(
            f"{config.GROQ_URL}/chat/completions", timeout=config.GROQ_TIMEOUT_S,
            headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
            json={"model": config.GROQ_MODEL, "temperature": 0.2, "max_tokens": 700,
                  "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])
    except Exception:
        return None  # rate limit, network error or bad JSON -> caller uses deterministic fallback
