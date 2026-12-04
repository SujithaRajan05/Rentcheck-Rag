"""Evaluate retrieval variants and baselines on data/eval/questions.json."""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.ingest.build_index import PROJECT_ROOT, load_jsonl
from app.retrieval.hybrid import (
    bm25_search,
    get_active_primary_ids,
    release_embedder,
    resolve_rerank_top_n,
    search,
    vector_search,
)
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


def extract_top_k_slots(
    results: list[dict[str, Any]], top_k: int = 5
) -> list[set[str]]:
    """Build per-rank ID sets for top_k primary results without letting attached
    amendments consume rank positions.

    Rule: ranks 1..top_k are strictly the top_k non-attached ('attached' == False)
    results. Any amendment attached to a ranked section at rank r inherits rank r
    inside that slot's ID set; amendments attached to rank > top_k are excluded.
    """
    primary = [r for r in results if not r.get("attached")][:top_k]
    attached_by_parent: dict[str, set[str]] = defaultdict(set)
    for r in results:
        if r.get("attached") and r.get("attached_to"):
            attached_by_parent[r["attached_to"]].add(r["id"])

    slots: list[set[str]] = []
    for item in primary:
        slot_ids = {item["id"]} | attached_by_parent.get(item["id"], set())
        slots.append(slot_ids)
    return slots


def compute_slot_metrics(
    items: list[dict[str, Any]], predictions: dict[str, list[set[str]]]
) -> dict[str, Any]:
    """Compute recall@5 and MRR@5 using slot-based ID sets (rank 1..5)."""
    if not items:
        return {"n": 0, "recall@5": 0.0, "mrr@5": 0.0}

    hits = 0
    mrr_sum = 0.0
    for item in items:
        expected = set(item["expected_sections"])
        slots = predictions[item["id"]][:5]
        hit_rank = None
        for rank, slot_ids in enumerate(slots, start=1):
            if expected & slot_ids:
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


def compute_random_baseline(
    items: list[dict[str, Any]],
    candidate_pool: list[str],
    *,
    draws: int = 200,
    seed: int = 42,
    top_k: int = 5,
    attached_by_section: dict[str, set[str]] | None = None,
) -> dict[str, Any]:
    """Compute average recall@5 and MRR@5 over 200 seeded random draws."""
    if not items or not candidate_pool:
        return {"n": len(items), "recall@5": 0.0, "mrr@5": 0.0, "draws": draws, "seed": seed}

    rng = random.Random(seed)
    k = min(top_k, len(candidate_pool))
    att_map = attached_by_section or {}
    recall_sum = 0.0
    mrr_sum = 0.0

    for _ in range(draws):
        preds: dict[str, list[set[str]]] = {}
        for item in items:
            picked = rng.sample(candidate_pool, k)
            preds[item["id"]] = [{pid} | att_map.get(pid, set()) for pid in picked]
        m = compute_slot_metrics(items, preds)
        recall_sum += m["recall@5"]
        mrr_sum += m["mrr@5"]

    return {
        "n": len(items),
        "recall@5": round(recall_sum / draws, 4),
        "mrr@5": round(mrr_sum / draws, 4),
        "draws": draws,
        "seed": seed,
    }


def _evaluate_mode(
    in_scope: list[dict[str, Any]],
    mode: str,
    rerank_top_n: int,
    top_k_final: int,
    attached_by_section: dict[str, set[str]],
) -> dict[str, Any]:
    bm25_preds: dict[str, list[set[str]]] = {}
    vec_preds: dict[str, list[set[str]]] = {}
    hyb_preds: dict[str, list[set[str]]] = {}
    hyb_candidates: dict[str, list[dict[str, Any]]] = {}

    for item in in_scope:
        qid = item["id"]
        qtext = item["question"]

        b_res = bm25_search(qtext, top_k=top_k_final, amendments_mode=mode)
        bm25_preds[qid] = extract_top_k_slots(b_res, top_k=top_k_final)

        v_res = vector_search(qtext, top_k=top_k_final, amendments_mode=mode)
        vec_preds[qid] = extract_top_k_slots(v_res, top_k=top_k_final)

        h_res = search(qtext, top_k=rerank_top_n, amendments_mode=mode)
        hyb_candidates[qid] = h_res
        hyb_preds[qid] = extract_top_k_slots(h_res, top_k=top_k_final)

    return {
        "bm25": bm25_preds,
        "vector": vec_preds,
        "hybrid": hyb_preds,
        "hyb_candidates": hyb_candidates,
        "pool": get_active_primary_ids(amendments_mode=mode),
    }


def compute_tamil_english_gap(by_language: dict[str, Any]) -> dict[str, Any]:
    """Compute exact (ta - en) retrieval metric gap when both English and Tamil subsets exist."""
    if "en" not in by_language or "ta" not in by_language:
        return {}

    gap: dict[str, Any] = {}
    en_vars = by_language["en"]
    ta_vars = by_language["ta"]
    for variant in ("random", "bm25", "vector", "hybrid", "hybrid_rerank"):
        if variant not in en_vars or variant not in ta_vars:
            continue
        en_m = en_vars[variant]
        ta_m = ta_vars[variant]
        gap[variant] = {
            "en_n": en_m["n"],
            "ta_n": ta_m["n"],
            "en_recall@5": en_m["recall@5"],
            "ta_recall@5": ta_m["recall@5"],
            "recall@5_gap_ta_minus_en": round(ta_m["recall@5"] - en_m["recall@5"], 4),
            "en_mrr@5": en_m["mrr@5"],
            "ta_mrr@5": ta_m["mrr@5"],
            "mrr@5_gap_ta_minus_en": round(ta_m["mrr@5"] - en_m["mrr@5"], 4),
        }
    return gap


def evaluate(
    questions_path: Path | str = Path("data/eval/questions.json"),
    results_dir: Path | str = Path("eval/results"),
    rerank_top_n: int | None = None,
    top_k_final: int = 5,
    amendments_modes: tuple[str, ...] = ("ranked", "attach_only"),
    random_draws: int = 200,
    random_seed: int = 42,
    language_filter: str | None = None,
) -> dict[str, Any]:
    """Run retrieval evaluation on questions.json. Stops if missing or example-only."""
    load_dotenv()
    q_path = Path(questions_path)
    if not q_path.is_absolute():
        q_path = PROJECT_ROOT / q_path

    if q_path.name == "questions.example.json":
        raise ValueError(
            f"Refusing to run evaluation on example template file: {q_path}"
        )
    if not q_path.exists():
        raise FileNotFoundError(
            f"Evaluation file missing: {q_path}. Cannot run evaluation without questions.json."
        )

    questions: list[dict[str, Any]] = json.loads(q_path.read_text(encoding="utf-8"))
    if any(str(q.get("id", "")).startswith("example_") for q in questions):
        raise ValueError(
            "Refusing to evaluate format-only dummy entries with id prefix 'example_'."
        )

    if language_filter and language_filter != "all":
        questions = [q for q in questions if q.get("language", "en") == language_filter]

    total_n = len(questions)
    insufficient = total_n < 30
    resolved_top_n = resolve_rerank_top_n(rerank_top_n)

    in_scope = [q for q in questions if not q.get("should_refuse", False)]
    refuse_items = [q for q in questions if q.get("should_refuse", False)]

    sec_path = PROJECT_ROOT / os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    amd_path = PROJECT_ROOT / os.getenv("AMENDMENTS_PATH", "data/processed/amendments.jsonl")
    sections = load_jsonl(sec_path) if sec_path.exists() else []
    attached_by_section = {
        s["id"]: set(s.get("amended_by", []))
        for s in sections
        if s.get("status") == "original_text_amended"
    }

    # Phase 1: run bm25, vector, and hybrid across all requested modes with embedder loaded
    stage_data: dict[str, dict[str, Any]] = {}
    for mode in amendments_modes:
        stage_data[mode] = _evaluate_mode(
            in_scope, mode, resolved_top_n, top_k_final, attached_by_section
        )
    release_embedder()

    # Phase 2: load reranker sequentially and score hybrid candidates for each mode
    modes_report: dict[str, Any] = {}
    langs = sorted({q.get("language", "en") for q in in_scope})

    for mode in amendments_modes:
        data = stage_data[mode]
        rerank_preds: dict[str, list[set[str]]] = {}
        for item in in_scope:
            qid = item["id"]
            rr_res = rerank(
                item["question"], data["hyb_candidates"][qid], top_k=top_k_final
            )
            rerank_preds[qid] = extract_top_k_slots(rr_res, top_k=top_k_final)

        variants = {
            "random": compute_random_baseline(
                in_scope,
                data["pool"],
                draws=random_draws,
                seed=random_seed,
                top_k=top_k_final,
                attached_by_section=attached_by_section,
            ),
            "bm25": compute_slot_metrics(in_scope, data["bm25"]),
            "vector": compute_slot_metrics(in_scope, data["vector"]),
            "hybrid": compute_slot_metrics(in_scope, data["hybrid"]),
            "hybrid_rerank": compute_slot_metrics(in_scope, rerank_preds),
        }

        by_language: dict[str, Any] = {}
        if len(langs) > 1:
            for lang in langs:
                subset = [q for q in in_scope if q.get("language") == lang]
                by_language[lang] = {
                    "random": compute_random_baseline(
                        subset,
                        data["pool"],
                        draws=random_draws,
                        seed=random_seed,
                        top_k=top_k_final,
                        attached_by_section=attached_by_section,
                    ),
                    "bm25": compute_slot_metrics(subset, data["bm25"]),
                    "vector": compute_slot_metrics(subset, data["vector"]),
                    "hybrid": compute_slot_metrics(subset, data["hybrid"]),
                    "hybrid_rerank": compute_slot_metrics(subset, rerank_preds),
                }

        missed_rerank: list[dict[str, Any]] = []
        for item in in_scope:
            qid = item["id"]
            expected = set(item["expected_sections"])
            slots = rerank_preds[qid][:top_k_final]
            if not any(expected & slot for slot in slots):
                missed_rerank.append(
                    {
                        "id": qid,
                        "language": item.get("language"),
                        "question": item["question"],
                        "expected_sections": item["expected_sections"],
                        "top5_returned": [sorted(s) for s in slots],
                    }
                )

        gap_report = compute_tamil_english_gap(by_language)
        modes_report[mode] = {
            "variants": variants,
            "by_language": by_language,
            "tamil_vs_english_gap": gap_report,
            "missed_hybrid_rerank": missed_rerank,
        }

    release_reranker()

    flagged_refusals = 0
    missed_refusals: list[dict[str, Any]] = []
    refusal_by_lang: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "flagged": 0})
    for item in refuse_items:
        item_lang = item.get("language", "en")
        refusal_by_lang[item_lang]["total"] += 1
        reason = is_out_of_scope(item["question"])
        if reason:
            flagged_refusals += 1
            refusal_by_lang[item_lang]["flagged"] += 1
        else:
            missed_refusals.append(
                {"id": item["id"], "language": item_lang, "question": item["question"]}
            )

    primary_mode = amendments_modes[0]
    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "language_filter": language_filter or "all",
        "total_questions": total_n,
        "insufficient_sample": insufficient,
        "sample_label": f"insufficient sample (N={total_n})" if insufficient else f"N={total_n}",
        "config": {
            "embed_model": os.getenv("EMBED_MODEL", "intfloat/multilingual-e5-base"),
            "rerank_model": os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base"),
            "rerank_top_n": resolved_top_n,
            "top_k_final": top_k_final,
            "rrf_k": 60,
            "amendments_modes": list(amendments_modes),
            "random_draws": random_draws,
            "random_seed": random_seed,
            "sections_total": len(sections),
            "amendments_total": len(load_jsonl(amd_path)) if amd_path.exists() else 0,
            "git_commit": _git_commit_hash(),
        },
        "modes": modes_report,
        "variants": modes_report[primary_mode]["variants"],
        "by_language": modes_report[primary_mode]["by_language"],
        "tamil_vs_english_gap": modes_report[primary_mode]["tamil_vs_english_gap"],
        "should_refuse": {
            "total": len(refuse_items),
            "flagged": flagged_refusals,
            "by_language": dict(refusal_by_lang),
            "missed": missed_refusals,
        },
        "missed_hybrid_rerank": modes_report[primary_mode]["missed_hybrid_rerank"],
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
    parser.add_argument(
        "--amendments-mode",
        choices=["ranked", "attach_only", "both"],
        default="both",
    )
    parser.add_argument(
        "--language",
        choices=["all", "en", "ta"],
        default="all",
        help="Optionally filter evaluation to 'en' or 'ta' questions.",
    )
    args = parser.parse_args()

    modes = (
        ("ranked", "attach_only")
        if args.amendments_mode == "both"
        else (args.amendments_mode,)
    )
    try:
        res = evaluate(
            args.questions,
            args.results_dir,
            amendments_modes=modes,
            language_filter=args.language,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(1)

    label = res["sample_label"]
    print(f"Evaluation sample ({res['language_filter']}): {label}")
    if res["insufficient_sample"]:
        print(f"WARNING: {label} (< 30 items); metrics below are NOT final results.")

    for mode, mode_res in res["modes"].items():
        print(f"\n=== AMENDMENTS_MODE={mode} ===")
        print("| Variant | N | Recall@5 | MRR@5 | Note |")
        print("|---|---:|---:|---:|---|")
        for name, metrics in mode_res["variants"].items():
            note = label if res["insufficient_sample"] else "ok"
            print(
                f"| {name} | {metrics['n']} | {metrics['recall@5']:.4f} | "
                f"{metrics['mrr@5']:.4f} | {note} |"
            )
        if mode_res["by_language"]:
            print(f"\nPer-language breakdown ({mode}):")
            for lang, lang_vars in mode_res["by_language"].items():
                for vname, m in lang_vars.items():
                    print(f"  [{lang}] {vname}: N={m['n']} recall@5={m['recall@5']:.4f} mrr@5={m['mrr@5']:.4f}")
        if mode_res.get("tamil_vs_english_gap"):
            print(f"\nTamil vs English Gap ({mode}, ta - en):")
            print("| Variant | EN Recall@5 | TA Recall@5 | Recall@5 Gap | EN MRR@5 | TA MRR@5 | MRR@5 Gap |")
            print("|---|---:|---:|---:|---:|---:|---:|")
            for vname, g in mode_res["tamil_vs_english_gap"].items():
                print(
                    f"| {vname} | {g['en_recall@5']:.4f} | {g['ta_recall@5']:.4f} | "
                    f"{g['recall@5_gap_ta_minus_en']:+.4f} | {g['en_mrr@5']:.4f} | "
                    f"{g['ta_mrr@5']:.4f} | {g['mrr@5_gap_ta_minus_en']:+.4f} |"
                )
        print(f"\nMissed by hybrid + rerank ({mode}, {len(mode_res['missed_hybrid_rerank'])}):")
        for m in mode_res["missed_hybrid_rerank"]:
            print(
                f"  - {m['id']}: expected={m['expected_sections']} | "
                f"returned={m['top5_returned']} | q={m['question']}"
            )

    sr = res["should_refuse"]
    print(f"\nshould_refuse flagged by is_out_of_scope: {sr['flagged']}/{sr['total']}")
    if sr["missed"]:
        print("Unflagged should_refuse items:")
        for m in sr["missed"]:
            print(f"  - {m['id']}: {m['question']}")
    print(f"\nSaved evaluation report to {res['saved_to']}")


if __name__ == "__main__":
    main()
