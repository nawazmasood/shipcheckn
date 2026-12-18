"""Chooses the LLM provider: Groq (hosted) or Ollama (local). Returns None when no AI is available."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Optional

import config
from ai import groq_client, ollama_client


@dataclass
class Provider:
    name: str
    chat_json: Callable[[str, str], Optional[dict]]
    embed: Optional[Callable[[str], Optional[List[float]]]] = None  # Groq has no embeddings -> keyword RAG


def get_provider(use_ai: bool = True) -> Optional[Provider]:
    if not use_ai:
        return None
    pref = (config.LLM_PROVIDER or "auto").lower()
    order = {"groq": ["groq"], "ollama": ["ollama"], "none": []}.get(pref, ["groq", "ollama"])
    for name in order:
        if name == "groq" and groq_client.available():
            return Provider("groq", groq_client.chat_json)
        if name == "ollama" and ollama_client.is_available():
            return Provider("ollama", ollama_client.chat_json, ollama_client.embed)
    return None
