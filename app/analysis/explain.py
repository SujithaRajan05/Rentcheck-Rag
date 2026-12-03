"""Explain clauses and answer tenancy questions strictly from retrieved sources."""

from __future__ import annotations

import os
from typing import Any, Callable

from dotenv import load_dotenv

from app.analysis.llm import LLMCallable, call_llm_json
from app.analysis.verify import (
    DISCLAIMER_EN,
    DISCLAIMER_TA,
    build_refusal_message,
    check_scope,
    verify_result,
)
from app.ingest.build_index import PROJECT_ROOT, format_document_text
from app.retrieval.hybrid import (
    get_applicability_records,
    is_applicability_question,
    release_embedder,
    resolve_rerank_top_n,
    search,
)
from app.retrieval.rerank import release_reranker, rerank


_EXPLAIN_PROMPT_PATH = PROJECT_ROOT / "app" / "prompts" / "explain.txt"
_ASK_PROMPT_PATH = PROJECT_ROOT / "app" / "prompts" / "ask.txt"

RetrieverCallable = Callable[[str], list[dict[str, Any]]]


def _default_retrieve(query: str, top_k_final: int = 5) -> list[dict[str, Any]]:
    """Run hybrid search -> rerank sequentially, plus applicability records if applicable."""
    candidates = search(query, top_k=resolve_rerank_top_n())
    release_embedder()
    reranked = rerank(query, candidates, top_k=top_k_final)
    release_reranker()

    if is_applicability_question(query):
        existing_ids = {item["id"] for item in reranked}
        for app_rec in get_applicability_records(query):
            if app_rec["id"] not in existing_ids:
                reranked.append(
                    {
                        "id": app_rec["id"],
                        "type": "amendment",
                        "text": format_document_text(app_rec),
                        "score": 1.0,
                        "rank_vector": None,
                        "rank_bm25": None,
                        "attached": False,
                        "related_ids": [],
                        "status": "amendment",
                        "kind": "applicability",
                        "human_verified": bool(app_rec.get("human_verified", False)),
                        "source_url": app_rec.get("source_url", ""),
                    }
                )
    return reranked


def _format_sources_block(retrieved_items: list[dict[str, Any]]) -> str:
    blocks: list[str] = []
    for item in retrieved_items:
        tag = "AMENDMENT (attached)" if item.get("attached") else item.get("type", "source").upper()
        blocks.append(
            f"SOURCE ID: {item['id']} | TYPE: {tag} | HUMAN_VERIFIED: {item.get('human_verified', False)}\n"
            f"{item.get('text', '')}"
        )
    return "\n\n---\n\n".join(blocks)


def explain_clause(
    clause_text: str,
    *,
    clause_type: str = "other",
    language: str = "en",
    retriever_fn: RetrieverCallable | None = None,
    llm_fn: LLMCallable | None = None,
    verify_llm_fn: LLMCallable | None = None,
    score_threshold: float | None = None,
    verified_map: dict[str, bool] | None = None,
    run_llm_support_check: bool = True,
) -> dict[str, Any]:
    """Retrieve applicable law for a clause, explain via LLM, and verify with safety layer."""
    load_dotenv()
    threshold = (
        float(score_threshold)
        if score_threshold is not None
        else float(os.getenv("SCORE_THRESHOLD", "0.25"))
    )

    scope_reason = check_scope(clause_text)
    if scope_reason:
        return {
            "clause_text": clause_text,
            "clause_type": clause_type,
            "risk": "unknown",
            "explanation_en": build_refusal_message(scope_reason),
            "explanation_ta": "",
            "citations": [],
            "confidence": 0.0,
            "refused": True,
            "blocked": False,
            "refusal_reason": scope_reason,
            "disclaimer": DISCLAIMER_EN,
            "disclaimer_ta": DISCLAIMER_TA,
            "sources": [],
        }

    retrieved = retriever_fn(clause_text) if retriever_fn else _default_retrieve(clause_text)
    primary_scores = [
        float(item.get("score", 0.0)) for item in retrieved if not item.get("attached")
    ]
    best_score = max(primary_scores) if primary_scores else 0.0

    if not retrieved or best_score < threshold:
        reason = (
            f"Best retrieval score ({best_score:.3f}) is below safety threshold ({threshold:.3f})"
        )
        return {
            "clause_text": clause_text,
            "clause_type": clause_type,
            "risk": "unknown",
            "explanation_en": build_refusal_message(reason),
            "explanation_ta": "",
            "citations": [],
            "confidence": 0.0,
            "refused": True,
            "blocked": False,
            "refusal_reason": reason,
            "disclaimer": DISCLAIMER_EN,
            "disclaimer_ta": DISCLAIMER_TA,
            "sources": retrieved,
        }

    template = _EXPLAIN_PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        template.replace("{language}", language)
        .replace("{clause_type}", clause_type)
        .replace("{clause_text}", clause_text)
        .replace("{sources}", _format_sources_block(retrieved))
    )
    raw_resp = call_llm_json(
        "You are RentCheck. Follow the rules and return valid JSON only.",
        user_prompt,
        llm_fn=llm_fn,
    )
    raw_resp.setdefault("clause_text", clause_text)
    raw_resp.setdefault("clause_type", clause_type)

    verified = verify_result(
        raw_resp,
        retrieved,
        query_or_clause=clause_text,
        score_threshold=threshold,
        verified_map=verified_map,
        verify_llm_fn=verify_llm_fn,
        run_llm_support_check=run_llm_support_check,
    )
    verified["sources"] = [
        item for item in retrieved if item["id"] in set(verified.get("citations", []))
    ]
    return verified


def answer_question(
    question: str,
    *,
    language: str = "en",
    retriever_fn: RetrieverCallable | None = None,
    llm_fn: LLMCallable | None = None,
    verify_llm_fn: LLMCallable | None = None,
    score_threshold: float | None = None,
    verified_map: dict[str, bool] | None = None,
    run_llm_support_check: bool = True,
) -> dict[str, Any]:
    """Answer a tenant question using retrieved law text and verify with safety layer."""
    load_dotenv()
    threshold = (
        float(score_threshold)
        if score_threshold is not None
        else float(os.getenv("SCORE_THRESHOLD", "0.25"))
    )

    scope_reason = check_scope(question)
    if scope_reason:
        return {
            "question": question,
            "answer_en": build_refusal_message(scope_reason),
            "answer_ta": "",
            "citations": [],
            "confidence": 0.0,
            "answered": False,
            "refused": True,
            "blocked": False,
            "refusal_reason": scope_reason,
            "disclaimer": DISCLAIMER_EN,
            "disclaimer_ta": DISCLAIMER_TA,
            "sources": [],
        }

    retrieved = retriever_fn(question) if retriever_fn else _default_retrieve(question)
    primary_scores = [
        float(item.get("score", 0.0)) for item in retrieved if not item.get("attached")
    ]
    best_score = max(primary_scores) if primary_scores else 0.0

    if not retrieved or best_score < threshold:
        reason = (
            f"Best retrieval score ({best_score:.3f}) is below safety threshold ({threshold:.3f})"
        )
        return {
            "question": question,
            "answer_en": build_refusal_message(reason),
            "answer_ta": "",
            "citations": [],
            "confidence": 0.0,
            "answered": False,
            "refused": True,
            "blocked": False,
            "refusal_reason": reason,
            "disclaimer": DISCLAIMER_EN,
            "disclaimer_ta": DISCLAIMER_TA,
            "sources": retrieved,
        }

    template = _ASK_PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        template.replace("{language}", language)
        .replace("{question}", question)
        .replace("{sources}", _format_sources_block(retrieved))
    )
    raw_resp = call_llm_json(
        "You are RentCheck. Follow the rules and return valid JSON only.",
        user_prompt,
        llm_fn=llm_fn,
    )
    raw_resp.setdefault("question", question)

    verified = verify_result(
        raw_resp,
        retrieved,
        query_or_clause=question,
        score_threshold=threshold,
        verified_map=verified_map,
        verify_llm_fn=verify_llm_fn,
        run_llm_support_check=run_llm_support_check,
    )
    verified["sources"] = [
        item for item in retrieved if item["id"] in set(verified.get("citations", []))
    ]
    return verified
