"""Evaluate retrieval variants (vector, hybrid, hybrid + rerank) on data/eval/questions.json."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.ingest.build_index import PROJECT_ROOT, load_jsonl
from app.retrieval.hybrid import release_embedder, search, vector_search
from app.retrieval.rerank import release_reranker, rerank
from app.retrieval.scope import is_out_of_scope


def _git_commit_hash() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def _compute_metrics(
    items: list[dict[str, Any]], predictions: dict[str, list[str]]
) -> dict[str, Any]:
    if not items:
        return {"n": 0, "recall@5": 0.0, "mrr@5": 0.0}

    hits = 0
    mrr_sum = 0.0
    for item in items:
        expected = set(item["expected_sections"])
        top5_ids = predictions[item["id"]][:5]
        hit_rank = None
        for rank, rid in enumerate(top5_ids, start=1):
            if rid in expected:
                hit_rank = rank
                break
        if hit_rank is not None:
            hits += 1
            mrr_sum += 1.0 / hit_rank

    n = len(items)
    return {
        "n": n,
        "recall@5": round(hits / n, 4),
        "mrr@5": round(mrr_sum / n, 4),
    }


def evaluate(
    questions_path: Path | str = Path("data/eval/questions.json"),
    results_dir: Path | str = Path("eval/results"),
    top_k_hybrid: int = 20,
    top_k_final: int = 5,
) -> dict[str, Any]:
    """Run retrieval evaluation on questions.json. Stops if file is missing."""
    load_dotenv()
    q_path = Path(questions_path)
    if not q_path.is_absolute():
        q_path = PROJECT_ROOT / q_path

    if not q_path.exists():
        raise FileNotFoundError(
            f"Evaluation file missing: {q_path}. Cannot run evaluation without questions.json."
        )

    questions: list[dict[str, Any]] = json.loads(q_path.read_text(encoding="utf-8"))
    total_n = len(questions)
    insufficient = total_n < 30

    in_scope = [q for q in questions if not q.get("should_refuse", False)]
    refuse_items = [q for q in questions if q.get("should_refuse", False)]

    # 1. Run vector and hybrid sequentially before unloading embedder
    vec_preds: dict[str, list[str]] = {}
    hyb_preds: dict[str, list[str]] = {}
    hyb_candidates: dict[str, list[dict[str, Any]]] = {}

    for item in in_scope:
        qid = item["id"]
        qtext = item["question"]
        vec_res = vector_search(qtext, top_k=top_k_final)
        vec_preds[qid] = [r["id"] for r in vec_res if not r.get("attached")][:top_k_final]

        hyb_res = search(qtext, top_k=top_k_hybrid)
        hyb_candidates[qid] = hyb_res
        hyb_preds[qid] = [r["id"] for r in hyb_res if not r.get("attached")][:top_k_final]

    release_embedder()

    # 2. Run cross-encoder reranker sequentially to keep RAM usage low
    rerank_preds: dict[str, list[str]] = {}
    for item in in_scope:
        qid = item["id"]
        rr_res = rerank(item["question"], hyb_candidates[qid], top_k=top_k_final)
        rerank_preds[qid] = [r["id"] for r in rr_res if not r.get("attached")][:top_k_final]

    release_reranker()

    # 3. Scope refusal check on should_refuse items
    flagged_refusals = 0
    missed_refusals: list[dict[str, Any]] = []
    for item in refuse_items:
        reason = is_out_of_scope(item["question"])
        if reason:
            flagged_refusals += 1
        else:
            missed_refusals.append({"id": item["id"], "question": item["question"]})

    variants = {
        "vector": _compute_metrics(in_scope, vec_preds),
        "hybrid": _compute_metrics(in_scope, hyb_preds),
        "hybrid_rerank": _compute_metrics(in_scope, rerank_preds),
    }

    langs = sorted({q.get("language", "en") for q in in_scope})
    by_language: dict[str, Any] = {}
    if len(langs) > 1:
        for lang in langs:
            subset = [q for q in in_scope if q.get("language") == lang]
            by_language[lang] = {
                "vector": _compute_metrics(subset, vec_preds),
                "hybrid": _compute_metrics(subset, hyb_preds),
                "hybrid_rerank": _compute_metrics(subset, rerank_preds),
            }

    missed_rerank: list[dict[str, Any]] = []
    for item in in_scope:
        qid = item["id"]
        expected = set(item["expected_sections"])
        top5 = rerank_preds[qid][:top_k_final]
        if not any(rid in expected for rid in top5):
            missed_rerank.append(
                {
                    "id": qid,
                    "language": item.get("language"),
                    "question": item["question"],
                    "expected_sections": item["expected_sections"],
                    "top5_returned": top5,
                }
            )

    sec_path = PROJECT_ROOT / os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    amd_path = PROJECT_ROOT / os.getenv("AMENDMENTS_PATH", "data/processed/amendments.jsonl")
    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "total_questions": total_n,
        "insufficient_sample": insufficient,
        "sample_label": f"insufficient sample (N={total_n})" if insufficient else f"N={total_n}",
        "config": {
            "embed_model": os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-base"),
            "rerank_model": os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base"),
            "top_k_hybrid": top_k_hybrid,
            "top_k_final": top_k_final,
            "rrf_k": 60,
            "sections_total": len(load_jsonl(sec_path)) if sec_path.exists() else 0,
            "amendments_total": len(load_jsonl(amd_path)) if amd_path.exists() else 0,
            "git_commit": _git_commit_hash(),
        },
        "variants": variants,
        "by_language": by_language,
        "should_refuse": {
            "total": len(refuse_items),
            "flagged": flagged_refusals,
            "missed": missed_refusals,
        },
        "missed_hybrid_rerank": missed_rerank,
    }

    out_dir = Path(results_dir)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    out_file = out_dir / f"{stamp}.json"
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    payload["saved_to"] = str(out_file)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run retrieval evaluation.")
    parser.add_argument("--questions", default="data/eval/questions.json")
    parser.add_argument("--results-dir", default="eval/results")
    args = parser.parse_args()

    try:
        res = evaluate(args.questions, args.results_dir)
    except FileNotFoundError as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(1)

    label = res["sample_label"]
    print(f"Evaluation sample: {label}")
    if res["insufficient_sample"]:
        print(f"WARNING: {label} (< 30 items); metrics below are NOT final results.")

    print("\n| Variant | N | Recall@5 | MRR@5 | Note |")
    print("|---|---:|---:|---:|---|")
    for name, metrics in res["variants"].items():
        note = label if res["insufficient_sample"] else "ok"
        print(
            f"| {name} | {metrics['n']} | {metrics['recall@5']:.4f} | "
            f"{metrics['mrr@5']:.4f} | {note} |"
        )

    sr = res["should_refuse"]
    print(f"\nshould_refuse flagged by is_out_of_scope: {sr['flagged']}/{sr['total']}")
    if sr["missed"]:
        print("Unflagged should_refuse items:")
        for m in sr["missed"]:
            print(f"  - {m['id']}: {m['question']}")

    print(f"\nMissed by hybrid + rerank ({len(res['missed_hybrid_rerank'])}):")
    for m in res["missed_hybrid_rerank"]:
        print(
            f"  - {m['id']}: expected={m['expected_sections']} | "
            f"returned={m['top5_returned']} | q={m['question']}"
        )
    print(f"\nSaved evaluation report to {res['saved_to']}")


if __name__ == "__main__":
    main()
