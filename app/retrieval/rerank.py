"""Cross-encoder reranking over hybrid retrieval candidates."""

from __future__ import annotations

import gc
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.ingest.build_index import (
    PROJECT_ROOT,
    format_document_text,
    get_free_ram_gb,
    load_jsonl,
    resolve_model_cache_dir,
)


_RERANKER_CACHE: dict[str, Any] = {}


def _get_reranker(model_name: str | None = None):
    load_dotenv()
    resolved = model_name or os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base")
    if resolved not in _RERANKER_CACHE:
        import torch
        from sentence_transformers import CrossEncoder

        free_gb = get_free_ram_gb()
        if free_gb < 1.5:
            raise RuntimeError(
                f"Insufficient free RAM ({free_gb:.2f} GB) to load reranker model."
            )
        cache_dir = resolve_model_cache_dir()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        try:
            _RERANKER_CACHE[resolved] = CrossEncoder(
                resolved,
                device=device,
                cache_folder=str(cache_dir),
                local_files_only=True,
            )
        except Exception:
            _RERANKER_CACHE[resolved] = CrossEncoder(
                resolved, device=device, cache_folder=str(cache_dir)
            )
    return _RERANKER_CACHE[resolved]


def release_reranker() -> None:
    """Unload cached cross-encoder model to free RAM."""
    _RERANKER_CACHE.clear()
    gc.collect()


def rerank(
    query: str,
    candidates: list[dict[str, Any]],
    top_k: int = 5,
    *,
    model_name: str | None = None,
    sections_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Rerank primary candidates using RERANK_MODEL while preserving attached amendments.

    Attached amendments do not consume the top_k ranked slots.
    """
    if not candidates:
        return []

    primary = [dict(c) for c in candidates if not c.get("attached")]

    if not primary:
        return []

    reranker = _get_reranker(model_name)
    pairs = [(query, c["text"]) for c in primary]
    scores = reranker.predict(pairs, show_progress_bar=False)

    for item, score in zip(primary, scores):
        item["score"] = float(score)

    primary.sort(key=lambda x: x["score"], reverse=True)
    top_primary = primary[:top_k]

    # Attach all linked amendments for retained top_k sections (even if an amendment
    # was in primary top-20 and dropped below top_k during reranking)
    top_ids = {c["id"] for c in top_primary}
    load_dotenv()
    sec_p = Path(
        sections_path or os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    )
    if not sec_p.is_absolute():
        sec_p = PROJECT_ROOT / sec_p
    amd_p = Path(
        os.getenv("AMENDMENTS_PATH", "data/processed/amendments.jsonl")
    )
    if not amd_p.is_absolute():
        amd_p = PROJECT_ROOT / amd_p

    sections_by_id = {r["id"]: r for r in load_jsonl(sec_p)}
    amendments_by_id = {r["id"]: r for r in load_jsonl(amd_p)}

    output = list(top_primary)
    seen = set(top_ids)
    for item in top_primary:
        if item["type"] != "section":
            continue
        sec = sections_by_id.get(item["id"])
        if not sec or sec.get("status") != "original_text_amended":
            continue
        for amd_id in sec.get("amended_by", []):
            if amd_id in seen:
                continue
            amd_rec = amendments_by_id.get(amd_id)
            if not amd_rec:
                continue
            seen.add(amd_id)
            output.append(
                {
                    "id": amd_id,
                    "type": "amendment",
                    "text": format_document_text(amd_rec),
                    "score": item["score"],
                    "rank_vector": None,
                    "rank_bm25": None,
                    "attached": True,
                    "attached_to": item["id"],
                    "related_ids": [],
                    "status": "amendment",
                    "kind": amd_rec.get("kind", "amendment"),
                    "human_verified": bool(amd_rec.get("human_verified", False)),
                    "source_url": amd_rec.get("source_url", ""),
                }
            )

    return output
