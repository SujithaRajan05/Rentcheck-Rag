"""Build ChromaDB vector index and BM25 lexical index from sections.jsonl."""

from __future__ import annotations

import argparse
import json
import os
import pickle
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


COLLECTION_NAME = "tn_tenancy_2017"
EXCLUDED_V1_STATUSES = {"possibly_superseded"}
EXCLUDED_V1_SECTION_IDS = {f"tn-tenancy-2017-s{n}" for n in range(30, 40)}
EXCLUDED_V1_AMENDMENT_IDS = {"tn-tenancy-2018-a39-s18"}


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
    # Exclude amendments that only target excluded V1 sections (e.g. s31 in 2022-a19-s9)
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


def load_sections(sections_path: Path | str) -> list[dict[str, Any]]:
    """Load section records from a JSONL file."""
    path = Path(sections_path)
    if not path.exists():
        raise FileNotFoundError(f"sections.jsonl not found: {path}")
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def format_document_text(record: dict[str, Any]) -> str:
    """Build the verbatim text string used for embedding and BM25 indexing."""
    parts = [f"Section {record['section']}: {record['title']}"]
    if record.get("marginal_note") and record["marginal_note"] != record["title"]:
        parts.append(f"({record['marginal_note']})")
    parts.append(record["text"])
    return "\n".join(parts)


def tokenize_for_bm25(text: str) -> list[str]:
    """Simple multilingual word/number tokenizer for BM25."""
    return re.findall(r"[\w\u0B80-\u0BFF]+", text.lower())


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


def to_chroma_metadata(record: dict[str, Any]) -> dict[str, str | int | float | bool]:
    """Convert a section record into ChromaDB-compatible flat metadata."""
    return {
        "id": str(record["id"]),
        "act": str(record["act"]),
        "section": str(record["section"]),
        "chapter": str(record.get("chapter", "")),
        "title": str(record["title"]),
        "marginal_note": str(record.get("marginal_note", "")),
        "jurisdiction": str(record["jurisdiction"]),
        "version": str(record["version"]),
        "source_url": str(record["source_url"]),
        "plain_summary": str(record["plain_summary"] or ""),
        "refs": json.dumps(record.get("refs", []), ensure_ascii=False),
        "amended_by": json.dumps(record.get("amended_by", []), ensure_ascii=False),
        "status": str(record.get("status", "original_text")),
        "needs_manual_review": bool(record.get("needs_manual_review", False)),
        "human_verified": bool(record.get("human_verified", False)),
    }


def build_bm25_index(
    records: list[dict[str, Any]], bm25_path: Path | str
) -> dict[str, Any]:
    """Build and persist a BM25Okapi index over section documents."""
    from rank_bm25 import BM25Okapi

    docs = [format_document_text(rec) for rec in records]
    tokenized_corpus = [tokenize_for_bm25(doc) for doc in docs]
    bm25 = BM25Okapi(tokenized_corpus)

    payload = {
        "bm25": bm25,
        "ids": [rec["id"] for rec in records],
        "documents": docs,
        "records": records,
    }
    out_path = Path(bm25_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        pickle.dump(payload, f)
    return payload


def build_chroma_index(
    records: list[dict[str, Any]],
    chroma_dir: Path | str,
    model_name: str,
) -> int:
    """Embed section documents with sentence-transformers and save to ChromaDB."""
    import chromadb
    from sentence_transformers import SentenceTransformer

    embedder = SentenceTransformer(model_name)
    docs = [format_document_text(rec) for rec in records]
    embed_inputs = [format_passage_text(d, model_name) for d in docs]

    embeddings = embedder.encode(
        embed_inputs, normalize_embeddings=True, show_progress_bar=True
    ).tolist()

    chroma_path = Path(chroma_dir)
    chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_path))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass
    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={
            "hnsw:space": "cosine",
            "model": model_name,
            "query_prefix": "query: " if "e5" in model_name.lower() else "",
            "passage_prefix": "passage: " if "e5" in model_name.lower() else "",
        },
    )

    collection.add(
        ids=[rec["id"] for rec in records],
        documents=docs,
        embeddings=embeddings,
        metadatas=[to_chroma_metadata(rec) for rec in records],
    )
    return len(records)


def build_indexes(
    sections_path: Path | str = Path("data/processed/sections.jsonl"),
    chroma_dir: Path | str = Path("indexes/chroma"),
    bm25_path: Path | str = Path("indexes/bm25.pkl"),
    model_name: str | None = None,
) -> dict[str, Any]:
    """Build both ChromaDB and BM25 indexes from sections.jsonl."""
    load_dotenv()
    resolved_model = (
        model_name
        or os.getenv("EMBED_MODEL")
        or os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
    )
    records = load_sections(sections_path)
    build_bm25_index(records, bm25_path)
    count = build_chroma_index(records, chroma_dir, resolved_model)
    return {"count": count, "model": resolved_model, "chroma_dir": str(chroma_dir), "bm25_path": str(bm25_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ChromaDB and BM25 indexes.")
    parser.add_argument("--sections", default="data/processed/sections.jsonl")
    parser.add_argument("--chroma-dir", default="indexes/chroma")
    parser.add_argument("--bm25-path", default="indexes/bm25.pkl")
    parser.add_argument("--model", default=None)
    args = parser.parse_args()

    result = build_indexes(
        sections_path=args.sections,
        chroma_dir=args.chroma_dir,
        bm25_path=args.bm25_path,
        model_name=args.model,
    )
    print(
        f"Indexed {result['count']} sections into {result['chroma_dir']} "
        f"and {result['bm25_path']} using {result['model']}."
    )


if __name__ == "__main__":
    main()
