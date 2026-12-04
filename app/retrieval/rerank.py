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
                max_length=256,
                cache_folder=str(cache_dir),
                local_files_only=True,
            )
        except Exception:
            _RERANKER_CACHE[resolved] = CrossEncoder(
                resolved,
                device=device,
                max_length=256,
                cache_folder=str(cache_dir),
            )
    return _RERANKER_CACHE[resolved]


def release_reranker() -> None:
    """Unload cached cross-encoder model to free RAM."""
    _RERANKER_CACHE.clear()
    gc.collect()


def _attach_amendments(
    top_primary: list[dict[str, Any]],
    sections_by_id: dict[str, dict[str, Any]],
    amendments_by_id: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    top_ids = {c["id"] for c in top_primary}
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


def _load_corpus_maps(
    sections_path: Path | str | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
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
    return (
        {r["id"]: r for r in load_jsonl(sec_p)},
        {r["id"]: r for r in load_jsonl(amd_p)},
    )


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
    return rerank_batch(
        [query],
        [candidates],
        top_k=top_k,
        model_name=model_name,
        sections_path=sections_path,
    )[0]


def rerank_batch(
    queries: list[str],
    candidates_list: list[list[dict[str, Any]]],
    top_k: int = 5,
    *,
    model_name: str | None = None,
    sections_path: Path | str | None = None,
) -> list[list[dict[str, Any]]]:
    """Batch-rerank multiple queries together while loading corpus maps and model once."""
    if not queries:
        return []

    primaries: list[list[dict[str, Any]]] = []
    flat_pairs: list[tuple[str, str]] = []
    offsets: list[tuple[int, int]] = []

    for q, cands in zip(queries, candidates_list):
        prim = [dict(c) for c in cands if not c.get("attached")]
        primaries.append(prim)
        start = len(flat_pairs)
        for c in prim:
            flat_pairs.append((q, c["text"][:1000]))
        offsets.append((start, len(flat_pairs)))

    if not flat_pairs:
        return [[] for _ in queries]

    import torch

    reranker = _get_reranker(model_name)
    with torch.inference_mode():
        scores = reranker.predict(flat_pairs, batch_size=16, show_progress_bar=False)

    sections_by_id, amendments_by_id = _load_corpus_maps(sections_path)
    results: list[list[dict[str, Any]]] = []
    for prim, (start, end) in zip(primaries, offsets):
        if not prim:
            results.append([])
            continue
        for item, score in zip(prim, scores[start:end]):
            item["score"] = float(score)
        prim.sort(key=lambda x: x["score"], reverse=True)
        top_primary = prim[:top_k]
        results.append(_attach_amendments(top_primary, sections_by_id, amendments_by_id))
    return results
