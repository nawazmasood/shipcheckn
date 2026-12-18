"""Markdown ingestion and chunking for the RAG knowledge base (FR-12)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

import config


@dataclass
class Chunk:
    chunk_id: str
    category: str   # file stem, e.g. "security"
    title: str
    text: str

    @property
    def source(self) -> str:
        return f"{self.category}.md: {self.title}"


def load_chunks(directory: Path | None = None) -> List[Chunk]:
    directory = directory or config.KNOWLEDGE_DIR
    chunks: List[Chunk] = []
    for md in sorted(directory.glob("*.md")):
        parts = md.read_text(encoding="utf-8").split("\n## ")
        for n, part in enumerate(parts[1:], 1):
            title, _, body = part.partition("\n")
            chunks.append(Chunk(f"{md.stem}-{n}", md.stem, title.strip(), body.strip()))
    return chunks
