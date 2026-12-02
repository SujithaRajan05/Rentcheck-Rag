"""Hybrid retrieval (Chroma vector search + BM25 + RRF) with amendment attachment."""

from __future__ import annotations

import gc
import json
import os
import pickle
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.ingest.build_index import (
    AMENDMENTS_COLLECTION,
    PROJECT_ROOT,
    SECTIONS_COLLECTION,
    format_document_text,
    format_query_text,
    get_free_ram_gb,
    load_jsonl,
    resolve_model_cache_dir,
    tokenize_for_bm25,
)

# Keywords identifying questions about Act commencement or pre-commencement tenancies.
APPLICABILITY_KEYWORDS: tuple[str, ...] = (
    "when did the act start",
    "when the act started",
    "commencement",
    "come into force",
    "came into force",
    "effective date",
    "older tenanc",
    "old tenanc",
    "existing tenanc",
    "before the act",
    "before commencement",
    "prior to commencement",
    "retrospective",
    "ordinance",
    "applicable to",
    "does this act apply",
    "நடைமுறைக்கு",
    "பழைய வாடகை",
)

_EMBEDDER_CACHE: dict[str, Any] = {}
_CHROMA_CACHE: dict[str, Any] = {}
_BM25_CACHE: dict[str, Any] = {}
_RECORDS_CACHE: dict[str, Any] = {}

VALID_AMENDMENTS_MODES = {"ranked", "attach_only"}


def resolve_amendments_mode(amendments_mode: str | None = None) -> str:
    """Resolve and validate AMENDMENTS_MODE ('ranked' or 'attach_only')."""
    load_dotenv()
    mode = (amendments_mode or os.getenv("AMENDMENTS_MODE", "ranked")).strip().lower()
    if mode not in VALID_AMENDMENTS_MODES:
        raise ValueError(
            f"Invalid AMENDMENTS_MODE={mode!r}; expected one of {sorted(VALID_AMENDMENTS_MODES)}"
        )
    return mode


def resolve_rerank_top_n(rerank_top_n: int | None = None) -> int:
    """Resolve RERANK_TOP_N (default 20)."""
    load_dotenv()
    if rerank_top_n is not None:
        return int(rerank_top_n)
    return int(os.getenv("RERANK_TOP_N", "20"))


def _resolve_path(raw: str | Path) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else PROJECT_ROOT / p


def _get_config(
    chroma_dir: Path | str | None = None,
    bm25_path: Path | str | None = None,
    sections_path: Path | str | None = None,
    amendments_path: Path | str | None = None,
    model_name: str | None = None,
) -> dict[str, Any]:
    load_dotenv()
    return {
        "chroma_dir": _resolve_path(chroma_dir or os.getenv("CHROMA_DIR", "indexes/chroma")),
        "bm25_path": _resolve_path(bm25_path or os.getenv("BM25_PATH", "indexes/bm25.pkl")),
        "sections_path": _resolve_path(
            sections_path or os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
        ),
        "amendments_path": _resolve_path(
            amendments_path
            or os.getenv("AMENDMENTS_PATH", "data/processed/amendments.jsonl")
        ),
        "embed_model": model_name
        or os.getenv("EMBED_MODEL")
        or os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base"),
    }


def _get_embedder(model_name: str):
    if model_name not in _EMBEDDER_CACHE:
        import torch
        from sentence_transformers import SentenceTransformer

        free_gb = get_free_ram_gb()
        if free_gb < 2.0:
            raise RuntimeError(
                f"Insufficient free RAM ({free_gb:.2f} GB) to load embedding model."
            )
        cache_dir = resolve_model_cache_dir()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        try:
            _EMBEDDER_CACHE[model_name] = SentenceTransformer(
                model_name,
                device=device,
                cache_folder=str(cache_dir),
                local_files_only=True,
            )
        except Exception:
            _EMBEDDER_CACHE[model_name] = SentenceTransformer(
                model_name, device=device, cache_folder=str(cache_dir)
            )
    return _EMBEDDER_CACHE[model_name]


def release_embedder() -> None:
    """Unload cached embedding model to free RAM before loading the reranker."""
    _EMBEDDER_CACHE.clear()
    gc.collect()


def _get_chroma_collections(chroma_dir: Path):
    key = str(chroma_dir)
    if key not in _CHROMA_CACHE:
        import chromadb

        client = chromadb.PersistentClient(path=key)
        _CHROMA_CACHE[key] = (
            client.get_collection(SECTIONS_COLLECTION),
            client.get_collection(AMENDMENTS_COLLECTION),
        )
    return _CHROMA_CACHE[key]


def _get_bm25_payload(bm25_path: Path) -> dict[str, Any]:
    key = str(bm25_path)
    if key not in _BM25_CACHE:
        with bm25_path.open("rb") as f:
            _BM25_CACHE[key] = pickle.load(f)
    return _BM25_CACHE[key]


def _get_record_maps(sections_path: Path, amendments_path: Path) -> dict[str, Any]:
    key = f"{sections_path}|{amendments_path}"
    if key not in _RECORDS_CACHE:
        sections = load_jsonl(sections_path)
        amendments = load_jsonl(amendments_path)
        _RECORDS_CACHE[key] = {
            "sections_by_id": {r["id"]: r for r in sections},
            "amendments_by_id": {r["id"]: r for r in amendments},
        }
    return _RECORDS_CACHE[key]


def is_applicability_question(query: str) -> bool:
    """Return True if query asks when the Act started or applies to older tenancies."""
    low = (query or "").lower()
    return any(kw in low for kw in APPLICABILITY_KEYWORDS)


def get_applicability_records(
    query: str | None = None,
    *,
    amendments_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Return 'kind': 'applicability' records only for commencement/applicability queries.

    If query is None, returns all applicability records directly. If query is provided,
    returns them only when is_applicability_question(query) is True, else [].
    """
    if query is not None and not is_applicability_question(query):
        return []
    cfg = _get_config(amendments_path=amendments_path)
    amendments = load_jsonl(cfg["amendments_path"])
    return [r for r in amendments if r.get("kind") == "applicability"]


def _build_related_ids(record: dict[str, Any], active_ids: set[str]) -> list[str]:
    """Return cross-referenced section IDs from 'refs' that exist in the active index."""
    return [ref for ref in record.get("refs", []) if ref in active_ids]


def _attach_amendments(
    primary_results: list[dict[str, Any]],
    sections_by_id: dict[str, dict[str, Any]],
    amendments_by_id: dict[str, dict[str, Any]],
    active_ids: set[str],
) -> list[dict[str, Any]]:
    """Attach linked amendment records for any retrieved original_text_amended section."""
    output = list(primary_results)
    seen_ids = {item["id"] for item in output}

    for item in primary_results:
        if item["type"] != "section":
            continue
        sec_rec = sections_by_id.get(item["id"])
        if not sec_rec or sec_rec.get("status") != "original_text_amended":
            continue
        for amd_id in sec_rec.get("amended_by", []):
            if amd_id in seen_ids:
                continue
            amd_rec = amendments_by_id.get(amd_id)
            if not amd_rec:
                continue
            seen_ids.add(amd_id)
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


def get_active_primary_ids(
    amendments_mode: str | None = None,
    *,
    bm25_path: Path | str | None = None,
) -> list[str]:
    """Return active V1 primary document IDs for the given AMENDMENTS_MODE."""
    mode = resolve_amendments_mode(amendments_mode)
    cfg = _get_config(bm25_path=bm25_path)
    payload = _get_bm25_payload(cfg["bm25_path"])
    out: list[str] = []
    for rid, rtype, rec in zip(payload["ids"], payload["types"], payload["records"]):
        if rec.get("kind") == "applicability":
            continue
        if rec.get("status") == "possibly_superseded":
            continue
        if mode == "attach_only" and rtype == "amendment":
            continue
        out.append(rid)
    return out


def vector_search(
    query: str,
    top_k: int = 20,
    include_superseded: bool = False,
    *,
    amendments_mode: str | None = None,
    chroma_dir: Path | str | None = None,
    bm25_path: Path | str | None = None,
    sections_path: Path | str | None = None,
    amendments_path: Path | str | None = None,
    model_name: str | None = None,
) -> list[dict[str, Any]]:
    """Run vector-only search across Chroma collections respecting AMENDMENTS_MODE."""
    mode = resolve_amendments_mode(amendments_mode)
    cfg = _get_config(chroma_dir, bm25_path, sections_path, amendments_path, model_name)
    embedder = _get_embedder(cfg["embed_model"])
    q_vec = embedder.encode(
        format_query_text(query, cfg["embed_model"]),
        normalize_embeddings=True,
        show_progress_bar=False,
    ).tolist()

    sec_coll, amd_coll = _get_chroma_collections(cfg["chroma_dir"])
    bm25_payload = _get_bm25_payload(cfg["bm25_path"])
    active_ids = set(bm25_payload["ids"])
    maps = _get_record_maps(cfg["sections_path"], cfg["amendments_path"])

    sec_where = None if include_superseded else {"status": {"$ne": "possibly_superseded"}}
    sec_res = sec_coll.query(
        query_embeddings=[q_vec],
        n_results=min(top_k, max(sec_coll.count(), 1)),
        where=sec_where,
        include=["documents", "metadatas", "distances"],
    )

    collections_to_merge: list[tuple[str, dict[str, Any]]] = [("section", sec_res)]
    if mode == "ranked":
        amd_res = amd_coll.query(
            query_embeddings=[q_vec],
            n_results=min(top_k, max(amd_coll.count(), 1)),
            where={"kind": {"$ne": "applicability"}},
            include=["documents", "metadatas", "distances"],
        )
        collections_to_merge.append(("amendment", amd_res))

    merged: list[dict[str, Any]] = []
    for coll_type, res in collections_to_merge:
        ids = res.get("ids", [[]])[0]
        docs = res.get("documents", [[]])[0]
        metas = res.get("metadatas", [[]])[0]
        dists = res.get("distances", [[]])[0]
        for rid, doc, meta, dist in zip(ids, docs, metas, dists):
            if not include_superseded and meta.get("status") == "possibly_superseded":
                continue
            if meta.get("kind") == "applicability":
                continue
            if mode == "attach_only" and coll_type == "amendment":
                continue
            sim = 1.0 - float(dist)
            rec = (
                maps["sections_by_id"].get(rid)
                if coll_type == "section"
                else maps["amendments_by_id"].get(rid)
            ) or {}
            merged.append(
                {
                    "id": rid,
                    "type": coll_type,
                    "text": doc,
                    "score": sim,
                    "rank_vector": None,
                    "rank_bm25": None,
                    "attached": False,
                    "related_ids": _build_related_ids(rec, active_ids)
                    if coll_type == "section"
                    else [],
                    "status": meta.get("status", ""),
                    "kind": meta.get("kind", coll_type),
                    "human_verified": bool(meta.get("human_verified", False)),
                    "source_url": meta.get("source_url", ""),
                }
            )

    merged.sort(key=lambda x: x["score"], reverse=True)
    top_items = merged[:top_k]
    for rank, item in enumerate(top_items, start=1):
        item["rank_vector"] = rank
    return top_items


def bm25_search(
    query: str,
    top_k: int = 20,
    include_superseded: bool = False,
    *,
    amendments_mode: str | None = None,
    bm25_path: Path | str | None = None,
    sections_path: Path | str | None = None,
    amendments_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Run BM25 lexical search over indexed records respecting AMENDMENTS_MODE."""
    mode = resolve_amendments_mode(amendments_mode)
    cfg = _get_config(
        bm25_path=bm25_path,
        sections_path=sections_path,
        amendments_path=amendments_path,
    )
    payload = _get_bm25_payload(cfg["bm25_path"])
    bm25 = payload["bm25"]
    records = payload["records"]
    docs = payload["documents"]
    types = payload["types"]
    active_ids = set(payload["ids"])

    tokens = tokenize_for_bm25(query)
    if not tokens:
        return []
    scores = bm25.get_scores(tokens)

    scored: list[tuple[float, int]] = []
    for idx, (score, rec, rtype) in enumerate(zip(scores, records, types)):
        if score <= 0:
            continue
        if rec.get("kind") == "applicability":
            continue
        if mode == "attach_only" and rtype == "amendment":
            continue
        if not include_superseded and rec.get("status") == "possibly_superseded":
            continue
        scored.append((float(score), idx))

    scored.sort(key=lambda x: x[0], reverse=True)
    results: list[dict[str, Any]] = []
    for rank, (score, idx) in enumerate(scored[:top_k], start=1):
        rec = records[idx]
        rtype = types[idx]
        results.append(
            {
                "id": rec["id"],
                "type": rtype,
                "text": docs[idx],
                "score": score,
                "rank_vector": None,
                "rank_bm25": rank,
                "attached": False,
                "related_ids": _build_related_ids(rec, active_ids)
                if rtype == "section"
                else [],
                "status": rec.get("status", "amendment" if rtype == "amendment" else ""),
                "kind": rec.get("kind", rtype),
                "human_verified": bool(rec.get("human_verified", False)),
                "source_url": rec.get("source_url", ""),
            }
        )
    return results


def search(
    query: str,
    top_k: int | None = None,
    include_superseded: bool = False,
    *,
    rrf_k: int = 60,
    amendments_mode: str | None = None,
    chroma_dir: Path | str | None = None,
    bm25_path: Path | str | None = None,
    sections_path: Path | str | None = None,
    amendments_path: Path | str | None = None,
    model_name: str | None = None,
) -> list[dict[str, Any]]:
    """Run hybrid search (vector + BM25 merged with RRF k=60) and attach amendments."""
    mode = resolve_amendments_mode(amendments_mode)
    resolved_top_k = resolve_rerank_top_n(top_k)
    cfg = _get_config(chroma_dir, bm25_path, sections_path, amendments_path, model_name)
    fetch_k = max(resolved_top_k, 20)

    vec_hits = vector_search(
        query,
        top_k=fetch_k,
        include_superseded=include_superseded,
        amendments_mode=mode,
        chroma_dir=cfg["chroma_dir"],
        bm25_path=cfg["bm25_path"],
        sections_path=cfg["sections_path"],
        amendments_path=cfg["amendments_path"],
        model_name=cfg["embed_model"],
    )
    bm25_hits = bm25_search(
        query,
        top_k=fetch_k,
        include_superseded=include_superseded,
        amendments_mode=mode,
        bm25_path=cfg["bm25_path"],
        sections_path=cfg["sections_path"],
        amendments_path=cfg["amendments_path"],
    )

    by_id: dict[str, dict[str, Any]] = {}
    for rank, item in enumerate(vec_hits, start=1):
        entry = dict(item)
        entry["rank_vector"] = rank
        entry["rank_bm25"] = None
        entry["score"] = 1.0 / (rrf_k + rank)
        by_id[item["id"]] = entry

    for rank, item in enumerate(bm25_hits, start=1):
        rrf_contrib = 1.0 / (rrf_k + rank)
        if item["id"] in by_id:
            by_id[item["id"]]["rank_bm25"] = rank
            by_id[item["id"]]["score"] += rrf_contrib
        else:
            entry = dict(item)
            entry["rank_vector"] = None
            entry["rank_bm25"] = rank
            entry["score"] = rrf_contrib
            by_id[item["id"]] = entry

    ranked = sorted(by_id.values(), key=lambda x: x["score"], reverse=True)[:resolved_top_k]

    maps = _get_record_maps(cfg["sections_path"], cfg["amendments_path"])
    bm25_payload = _get_bm25_payload(cfg["bm25_path"])
    active_ids = set(bm25_payload["ids"])
    return _attach_amendments(
        ranked, maps["sections_by_id"], maps["amendments_by_id"], active_ids
    )
