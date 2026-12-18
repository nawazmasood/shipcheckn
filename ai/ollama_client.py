"""Thin Ollama client. Never raises to callers that use the *_safe helpers."""
from __future__ import annotations

import json
from typing import List, Optional

import httpx

import config


def is_available() -> bool:
    try:
        r = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=2.0)
        return r.status_code == 200
    except Exception:
        return False


def chat_json(system: str, user: str) -> Optional[dict]:
    try:
        r = httpx.post(f"{config.OLLAMA_URL}/api/chat", timeout=config.OLLAMA_TIMEOUT, json={
            "model": config.OLLAMA_MODEL, "stream": False, "format": "json",
            "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return json.loads(r.json()["message"]["content"])
    except Exception:
        return None


def embed(text: str) -> Optional[List[float]]:
    try:
        r = httpx.post(f"{config.OLLAMA_URL}/api/embeddings", timeout=30,
                       json={"model": config.OLLAMA_EMBED_MODEL, "prompt": text})
        r.raise_for_status()
        return r.json()["embedding"]
    except Exception:
        return None
