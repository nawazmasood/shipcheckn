"""Retrieval of remediation guidance. ChromaDB + Ollama embeddings when available, keyword fallback otherwise.

RAG retrieves *guidance*; it never decides whether a defect exists (FR-12)."""
from __future__ import annotations

import hashlib
import re
from typing import Callable, List, Optional

import config
from models.enums import Category
from models.schemas import Issue
from rag.ingestion import Chunk, load_chunks

CATEGORY_TO_KB = {
    Category.MOBILE_UX: "responsive_design", Category.PERFORMANCE: "performance", Category.ACCESSIBILITY: "accessibility",
    Category.SECURITY_LINKS: "security", Category.SEO_CONTENT: "seo",
}
STOP = set("the a an of to in is and or for on with as are be this that it by at from not no".split())


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 2}


class Retriever:
    def __init__(self, embed_fn: Optional[Callable[[str], Optional[List[float]]]] = None, use_chroma: bool = True):
        self.chunks = load_chunks()
        self.embed_fn = embed_fn
        self.collection = None
        self.mode = "keyword"
        if use_chroma and embed_fn is not None:
            try:
                self._init_chroma()
            except Exception:
                self.collection = None
                self.mode = "keyword"

    # -- chroma ---------------------------------------------------------------------
    def _init_chroma(self) -> None:
        import chromadb

        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        digest = hashlib.sha1("".join(c.text for c in self.chunks).encode()).hexdigest()[:10]
        name = "shipcheck_knowledge"
        col = client.get_or_create_collection(name, metadata={"hash": digest})
        if col.count() != len(self.chunks) or (col.metadata or {}).get("hash") != digest:
            client.delete_collection(name)
            col = client.get_or_create_collection(name, metadata={"hash": digest})
            embs = [self.embed_fn(f"{c.title}. {c.text}") for c in self.chunks]  # type: ignore[misc]
            if any(e is None for e in embs):
                raise RuntimeError("embedding failed")
            col.add(ids=[c.chunk_id for c in self.chunks], embeddings=embs, documents=[c.text for c in self.chunks],
                    metadatas=[{"category": c.category, "title": c.title} for c in self.chunks])
        self.collection = col
        self.mode = "chroma"

    # -- public ---------------------------------------------------------------------
    def retrieve(self, issue: Issue, k: int = 3) -> List[Chunk]:
        kb = CATEGORY_TO_KB[issue.category]
        query = f"{issue.title}. {issue.description} {issue.recommendation}"
        if self.collection is not None:
            try:
                q = self.embed_fn(query)  # type: ignore[misc]
                if q is not None:
                    res = self.collection.query(query_embeddings=[q], n_results=k, where={"category": kb})
                    by_id = {c.chunk_id: c for c in self.chunks}
                    found = [by_id[i] for i in res["ids"][0] if i in by_id]
                    if found:
                        return found
            except Exception:
                pass
        return self._keyword(query, kb, k)

    def _keyword(self, query: str, kb: str, k: int) -> List[Chunk]:
        q = _tokens(query)
        scored = []
        for c in self.chunks:
            if c.category != kb:
                continue
            scored.append((len(q & _tokens(c.title + " " + c.text)) + 2 * len(q & _tokens(c.title)), c))
        scored.sort(key=lambda t: -t[0])
        return [c for s, c in scored[:k] if s > 0] or [c for _, c in scored[:1]]
