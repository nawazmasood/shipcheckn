"""Enriches issues with RAG guidance, explanations and fix prompts. Official scores are never touched here."""
from __future__ import annotations

from typing import Callable, List, Optional

import config
from ai.llm import get_provider
from ai.fix_generator import build_fix_prompt
from ai.issue_interpreter import fallback_explanation, interpret
from models.enums import SEVERITY_ORDER
from models.schemas import Issue
from rag.retrieval import Retriever


def enrich_issues(issues: List[Issue], language: str, use_ai: bool = True,
                  progress: Optional[Callable[[str], None]] = None) -> dict:
    """Returns stats: {'ai_available': bool, 'ai_explained': int, 'rag_mode': str}."""
    provider = get_provider(use_ai)
    ai_ok = provider is not None
    retriever = Retriever(embed_fn=provider.embed if provider else None)
    ai_budget = config.MAX_AI_ISSUES if ai_ok else 0
    ai_done = 0
    for n, issue in enumerate(sorted(issues, key=lambda i: SEVERITY_ORDER.index(i.severity))):
        chunks = retriever.retrieve(issue, k=3)
        issue.documentation_sources = [c.source for c in chunks]
        guidance = [f"{c.title}: {c.text}" for c in chunks]
        issue.fix_prompt = build_fix_prompt(issue, guidance)
        expl = None
        if ai_done < ai_budget:
            if progress:
                progress(f"Explaining issue {ai_done + 1}/{ai_budget} with {provider.name}")
            expl = interpret(issue, guidance, language, provider)
            if expl:
                ai_done += 1
        issue.explanation = expl or fallback_explanation(issue, language)
    return {"provider": provider.name if provider else None, "ai_available": ai_ok, "ai_explained": ai_done, "rag_mode": retriever.mode}
