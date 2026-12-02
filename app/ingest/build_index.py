"""Build repeatable ChromaDB (sections + amendments) and BM25 indexes."""

from __future__ import annotations

import argparse
import ctypes
import gc
import json
import os
import pickle
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SECTIONS_COLLECTION = "sections"
AMENDMENTS_COLLECTION = "amendments"
EXCLUDED_V1_STATUSES = {"possibly_superseded"}
EXCLUDED_V1_SECTION_IDS = {f"tn-tenancy-2017-s{n}" for n in range(30, 40)}
EXCLUDED_V1_AMENDMENT_IDS = {"tn-tenancy-2018-a39-s18"}


def get_free_ram_gb() -> float:
    """Return currently available physical RAM in gigabytes (Windows)."""

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = MEMORYSTATUSEX(dwLength=ctypes.sizeof(MEMORYSTATUSEX))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    return stat.ullAvailPhys / (1024**3)


def resolve_model_cache_dir(cache_dir: Path | str | None = None) -> Path:
    """Resolve local project model cache directory on D: and point HF env vars to it."""
    load_dotenv()
    raw = cache_dir or os.getenv("MODEL_CACHE_DIR", "models_cache")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HOME"] = str(path)
    os.environ["SENTENCE_TRANSFORMERS_HOME"] = str(path)
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    return path


def is_v1_retrievable_section(record: dict[str, Any]) -> bool:
    """Return True if a section is in V1 retrieval scope (excludes ss. 30-39)."""
    return record.get("status") not in EXCLUDED_V1_STATUSES


def is_v1_retrievable_amendment(record: dict[str, Any]) -> bool:
    """Return True if an amendment record is in V1 retrieval scope."""
    if record.get("id") in EXCLUDED_V1_AMENDMENT_IDS:
        return False
    if record.get("kind") == "applicability":
        return True
    affects = record.get("affects") or []
    if not affects:
        return False
    if all(target in EXCLUDED_V1_SECTION_IDS for target in affects):
        return False
    return True


def amendment_exclusion_reason(record: dict[str, Any]) -> str | None:
    """Return human-readable reason why an amendment is excluded from V1, or None."""
    if record.get("id") in EXCLUDED_V1_AMENDMENT_IDS:
        return "2018 replacement Chapters VI and VII (excluded from V1 court/tribunal procedure scope)"
    if record.get("kind") == "applicability":
        return None
    affects = record.get("affects") or []
    if not affects:
        return "short title only (no commencement, extent, repeal, or savings clause)"
    if all(target in EXCLUDED_V1_SECTION_IDS for target in affects):
        return f"only affects V1-excluded procedure section(s): {affects}"
    return None


def load_jsonl(path: Path | str) -> list[dict[str, Any]]:
    """Load records from a JSONL file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"JSONL file not found: {p}")
    records: list[dict[str, Any]] = []
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def load_sections(sections_path: Path | str) -> list[dict[str, Any]]:
    """Load section records from sections.jsonl."""
    return load_jsonl(sections_path)


def format_document_text(record: dict[str, Any]) -> str:
    """Build index text per record: marginal_note + title + text (or raw_text for amendments)."""
    if "raw_text" in record:
        marginal = (record.get("marginal_note") or "").strip()
        title = f"{record.get('amending_act', '')} (s. {record.get('amending_section', '')})".strip()
        parts = [p for p in (marginal, title, record["raw_text"].strip()) if p]
        return "\n".join(parts)

    marginal = (record.get("marginal_note") or "").strip()
    title = (record.get("title") or "").strip()
    body = record["text"].strip()
    parts = [p for p in (marginal, title, body) if p]
    return "\n".join(parts)


def format_passage_text(text: str, model_name: str) -> str:
    """Apply required passage prefix for E5 models."""
    if "e5" in model_name.lower():
        return f"passage: {text}"
    return text


def format_query_text(query: str, model_name: str) -> str:
    """Apply required query prefix for E5 models."""
    if "e5" in model_name.lower():
        return f"query: {query}"
    return query


def tokenize_for_bm25(text: str) -> list[str]:
    """Lowercase regex tokenizer that preserves hyphenated section IDs like '4-a'."""
    return re.findall(r"[a-z0-9\u0B80-\u0BFF]+(?:-[a-z0-9]+)*", text.lower())


def to_chroma_metadata(record: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Convert a section or amendment record into ChromaDB-compatible flat metadata."""
    is_amendment = "raw_text" in record
    return {
        "id": str(record["id"]),
        "status": str(record.get("status", "amendment" if is_amendment else "original_text")),
        "human_verified": bool(record.get("human_verified", False)),
        "kind": str(record.get("kind", "amendment" if is_amendment else "section")),
        "affects": json.dumps(record.get("affects", []), ensure_ascii=False),
        "amended_by": json.dumps(record.get("amended_by", []), ensure_ascii=False),
        "section": str(record.get("section", record.get("amending_section", ""))),
        "act": str(record.get("act", record.get("amending_act", ""))),
        "source_url": str(record.get("source_url", "")),
        "title": str(record.get("title", record.get("marginal_note", ""))),
        "marginal_note": str(record.get("marginal_note", "")),
        "refs": json.dumps(record.get("refs", []), ensure_ascii=False),
    }


def build_bm25_index(
    section_records: list[dict[str, Any]],
    amendment_records: list[dict[str, Any]],
    bm25_path: Path | str,
) -> dict[str, Any]:
    """Build and persist a deterministic BM25Okapi index over active sections & amendments."""
    from rank_bm25 import BM25Okapi

    combined = sorted(section_records, key=lambda r: r["id"]) + sorted(
        amendment_records, key=lambda r: r["id"]
    )
    docs = [format_document_text(rec) for rec in combined]
    tokenized_corpus = [tokenize_for_bm25(doc) for doc in docs]
    bm25 = BM25Okapi(tokenized_corpus)

    payload = {
        "bm25": bm25,
        "ids": [rec["id"] for rec in combined],
        "types": ["amendment" if "raw_text" in rec else "section" for rec in combined],
        "documents": docs,
        "records": combined,
    }
    out_path = Path(bm25_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        pickle.dump(payload, f)
    return payload


def build_chroma_index(
    section_records: list[dict[str, Any]],
    amendment_records: list[dict[str, Any]],
    chroma_dir: Path | str,
    model_name: str,
    cache_dir: Path | str | None = None,
) -> tuple[int, int]:
    """Embed active sections and amendments and save to two ChromaDB collections."""
    import chromadb
    import torch
    from sentence_transformers import SentenceTransformer

    free_gb = get_free_ram_gb()
    if free_gb < 3.5:
        raise RuntimeError(
            f"Free RAM ({free_gb:.2f} GB) is below 3.5 GB threshold; aborting model load."
        )

    resolved_cache = resolve_model_cache_dir(cache_dir)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    try:
        embedder = SentenceTransformer(
            model_name,
            device=device,
            cache_folder=str(resolved_cache),
            local_files_only=True,
        )
    except Exception:
        embedder = SentenceTransformer(
            model_name,
            device=device,
            cache_folder=str(resolved_cache),
        )

    try:
        ordered_sections = sorted(section_records, key=lambda r: r["id"])
        ordered_amendments = sorted(amendment_records, key=lambda r: r["id"])

        sec_docs = [format_document_text(rec) for rec in ordered_sections]
        sec_embs = embedder.encode(
            [format_passage_text(d, model_name) for d in sec_docs],
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()

        amd_docs = [format_document_text(rec) for rec in ordered_amendments]
        amd_embs = embedder.encode(
            [format_passage_text(d, model_name) for d in amd_docs],
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()
    finally:
        del embedder
        gc.collect()

    chroma_path = Path(chroma_dir)
    chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_path))

    for coll_name, recs, docs, embs in (
        (SECTIONS_COLLECTION, ordered_sections, sec_docs, sec_embs),
        (AMENDMENTS_COLLECTION, ordered_amendments, amd_docs, amd_embs),
    ):
        try:
            client.delete_collection(coll_name)
        except Exception:
            pass
        coll = client.create_collection(
            name=coll_name,
            metadata={
                "hnsw:space": "cosine",
                "model": model_name,
                "query_prefix": "query: " if "e5" in model_name.lower() else "",
                "passage_prefix": "passage: " if "e5" in model_name.lower() else "",
            },
        )
        if recs:
            coll.add(
                ids=[rec["id"] for rec in recs],
                documents=docs,
                embeddings=embs,
                metadatas=[to_chroma_metadata(rec) for rec in recs],
            )

    return len(ordered_sections), len(ordered_amendments)


def build_indexes(
    sections_path: Path | str = Path("data/processed/sections.jsonl"),
    amendments_path: Path | str = Path("data/processed/amendments.jsonl"),
    chroma_dir: Path | str = Path("indexes/chroma"),
    bm25_path: Path | str = Path("indexes/bm25.pkl"),
    model_name: str | None = None,
    cache_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Build repeatable ChromaDB ('sections', 'amendments') and BM25 indexes."""
    load_dotenv()
    resolved_model = (
        model_name
        or os.getenv("EMBED_MODEL")
        or os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
    )

    all_sections = load_jsonl(sections_path)
    all_amendments = load_jsonl(amendments_path)

    active_sections = [r for r in all_sections if is_v1_retrievable_section(r)]
    excluded_sections = [r["id"] for r in all_sections if not is_v1_retrievable_section(r)]

    active_amendments = [r for r in all_amendments if is_v1_retrievable_amendment(r)]
    excluded_amendments = [
        r["id"] for r in all_amendments if not is_v1_retrievable_amendment(r)
    ]

    build_bm25_index(active_sections, active_amendments, bm25_path)
    sec_count, amd_count = build_chroma_index(
        active_sections,
        active_amendments,
        chroma_dir,
        resolved_model,
        cache_dir=cache_dir,
    )

    applicability_count = sum(
        1 for r in active_amendments if r.get("kind") == "applicability"
    )
    return {
        "sections_indexed": sec_count,
        "amendments_indexed": amd_count,
        "applicability_indexed": applicability_count,
        "excluded_sections": excluded_sections,
        "excluded_amendments": excluded_amendments,
        "model": resolved_model,
        "chroma_dir": str(chroma_dir),
        "bm25_path": str(bm25_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ChromaDB and BM25 indexes.")
    parser.add_argument("--sections", default="data/processed/sections.jsonl")
    parser.add_argument("--amendments", default="data/processed/amendments.jsonl")
    parser.add_argument("--chroma-dir", default="indexes/chroma")
    parser.add_argument("--bm25-path", default="indexes/bm25.pkl")
    parser.add_argument("--model", default=None)
    parser.add_argument("--cache-dir", default=None)
    args = parser.parse_args()

    res = build_indexes(
        sections_path=args.sections,
        amendments_path=args.amendments,
        chroma_dir=args.chroma_dir,
        bm25_path=args.bm25_path,
        model_name=args.model,
        cache_dir=args.cache_dir,
    )
    print(f"Sections indexed: {res['sections_indexed']}")
    print(
        f"Amendments indexed: {res['amendments_indexed']} "
        f"(including applicability: {res['applicability_indexed']})"
    )
    print(
        f"Excluded sections ({len(res['excluded_sections'])}): "
        f"{res['excluded_sections']}"
    )
    print(
        f"Excluded amendments ({len(res['excluded_amendments'])}): "
        f"{res['excluded_amendments']}"
    )


if __name__ == "__main__":
    main()
