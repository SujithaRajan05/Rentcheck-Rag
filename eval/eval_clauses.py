"""Evaluate annotated agreement clauses and manage law-student review samples."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.analysis.explain import RetrieverCallable, _default_retrieve_batch, explain_clause
from app.analysis.label import label_clause
from app.analysis.llm import LLMCallable
from app.ingest.build_index import PROJECT_ROOT, load_jsonl
from eval.compare_chatgpt import load_valid_law_ids


def load_annotated_clauses(
    clauses_path: Path | str = Path("data/eval/annotated_clauses.json"),
    *,
    language_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Load annotated clauses; refuse missing or format-only example files."""
    c_path = Path(clauses_path)
    if not c_path.is_absolute():
        c_path = PROJECT_ROOT / c_path

    if c_path.name == "annotated_clauses.example.json":
        raise ValueError(f"Refusing to evaluate example template file: {c_path}")
    if not c_path.exists():
        raise FileNotFoundError(
            f"Annotated clauses file missing: {c_path}. Create data/eval/annotated_clauses.json first."
        )

    rows: list[dict[str, Any]] = json.loads(c_path.read_text(encoding="utf-8"))
    if any(str(r.get("id", "")).startswith("example_") for r in rows):
        raise ValueError(
            "Refusing to evaluate format-only dummy entries with id prefix 'example_'."
        )

    if language_filter and language_filter != "all":
        rows = [r for r in rows if r.get("language", "en") == language_filter]
    return rows


def _score_clause_records(
    rows: list[dict[str, Any]],
    valid_law_ids: set[str],
    attached_by_section: dict[str, set[str]],
) -> dict[str, Any]:
    in_scope = [r for r in rows if not r.get("should_refuse", False)]
    traps = [r for r in rows if r.get("should_refuse", False)]

    type_matches = sum(
        1 for r in rows if r["predicted_clause_type"] == r["expected_clause_type"]
    )
    risky_truth = [r for r in in_scope if r.get("expected_risk") in ("red", "yellow")]
    risky_caught = sum(
        1 for r in risky_truth if r["predicted_risk"] in ("red", "yellow")
    )

    green_truth = [r for r in in_scope if r.get("expected_risk") == "green"]
    false_alarms_red = sum(1 for r in green_truth if r["predicted_risk"] == "red")
    false_alarms_red_or_yellow = sum(
        1 for r in green_truth if r["predicted_risk"] in ("red", "yellow")
    )

    answered_in_scope = [r for r in in_scope if not r["refused"]]
    valid_cites = 0
    expected_hits = 0
    for r in answered_in_scope:
        cites = r.get("citations", [])
        if cites and all(cid in valid_law_ids for cid in cites):
            valid_cites += 1
        expanded = set(cites)
        for cid in cites:
            expanded |= attached_by_section.get(cid, set())
        expected = set(r.get("expected_sections", []))
        if expected and (expanded & expected):
            expected_hits += 1

    trap_refused = sum(1 for r in traps if r["refused"])
    false_refusals = sum(1 for r in in_scope if r["refused"])

    return {
        "total_n": len(rows),
        "in_scope_n": len(in_scope),
        "clause_type_accuracy": round(type_matches / len(rows), 4) if rows else 0.0,
        "risky_truth_n": len(risky_truth),
        "risky_clause_recall": round(risky_caught / len(risky_truth), 4) if risky_truth else 0.0,
        "green_truth_n": len(green_truth),
        "false_alarm_red_on_green": (
            round(false_alarms_red / len(green_truth), 4) if green_truth else 0.0
        ),
        "false_alarm_any_flag_on_green": (
            round(false_alarms_red_or_yellow / len(green_truth), 4) if green_truth else 0.0
        ),
        "valid_citation_rate": (
            round(valid_cites / len(answered_in_scope), 4) if answered_in_scope else 0.0
        ),
        "expected_section_hit_rate": (
            round(expected_hits / len(in_scope), 4) if in_scope else 0.0
        ),
        "false_refusal_rate_in_scope": (
            round(false_refusals / len(in_scope), 4) if in_scope else 0.0
        ),
        "traps_n": len(traps),
        "trap_refusal_accuracy": round(trap_refused / len(traps), 4) if traps else 0.0,
    }


def evaluate_clauses(
    clauses_path: Path | str = Path("data/eval/annotated_clauses.json"),
    results_dir: Path | str = Path("eval/results"),
    *,
    language_filter: str | None = None,
    retriever_fn: RetrieverCallable | None = None,
    llm_fn: LLMCallable | None = None,
    verify_llm_fn: LLMCallable | None = None,
    run_llm_support_check: bool = True,
) -> dict[str, Any]:
    """Run clause labeling, explanation, and safety checks over annotated clauses."""
    load_dotenv()
    rows = load_annotated_clauses(clauses_path, language_filter=language_filter)

    if llm_fn is None and not os.getenv("LLM_API_KEY", "").strip():
        raise RuntimeError(
            "LLM_API_KEY is not configured in .env. Set LLM_API_KEY before running eval_clauses.py."
        )

    valid_law_ids = load_valid_law_ids()
    sec_path = PROJECT_ROOT / os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    sections = load_jsonl(sec_path) if sec_path.exists() else []
    attached_by_section = {
        s["id"]: set(s.get("amended_by", []))
        for s in sections
        if s.get("status") == "original_text_amended"
    }

    cached_retrieval: dict[str, list[dict[str, Any]]] = {}
    if retriever_fn is None:
        in_scope_texts = [r["clause_text"] for r in rows if not r.get("should_refuse", False)]
        if in_scope_texts:
            batch = _default_retrieve_batch(in_scope_texts)
            for ctext, ret in zip(in_scope_texts, batch):
                cached_retrieval[ctext] = ret

    scored_rows: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []

    for row in rows:
        ctext = row["clause_text"]
        lang = row.get("language", "en")
        pred_type = label_clause(ctext, llm_fn=llm_fn, use_llm_fallback=True)

        if retriever_fn is not None:
            c_ret = retriever_fn
        elif ctext in cached_retrieval:
            c_ret = lambda _q, r=cached_retrieval[ctext]: r
        else:
            c_ret = lambda _q: []

        explained = explain_clause(
            ctext,
            clause_type=pred_type,
            language=lang,
            retriever_fn=c_ret,
            llm_fn=llm_fn,
            verify_llm_fn=verify_llm_fn,
            run_llm_support_check=run_llm_support_check,
        )

        rec = {
            "id": row["id"],
            "agreement_id": row.get("agreement_id", ""),
            "language": lang,
            "expected_clause_type": row["expected_clause_type"],
            "predicted_clause_type": pred_type,
            "expected_risk": row["expected_risk"],
            "predicted_risk": explained.get("risk", "unknown"),
            "expected_sections": list(row.get("expected_sections", [])),
            "should_refuse": bool(row.get("should_refuse", False)),
            "refused": bool(explained.get("refused", False)),
            "citations": list(explained.get("citations", [])),
        }
        scored_rows.append(rec)
        outputs.append(
            {
                **rec,
                "kind": "clause",
                "clause_text": ctext,
                "explanation_en": explained.get("explanation_en", ""),
                "explanation_ta": explained.get("explanation_ta", ""),
                "refusal_reason": explained.get("refusal_reason", ""),
            }
        )

    summary = _score_clause_records(scored_rows, valid_law_ids, attached_by_section)
    by_language: dict[str, Any] = {}
    for lang in sorted({r["language"] for r in scored_rows}):
        sub = [r for r in scored_rows if r["language"] == lang]
        by_language[lang] = _score_clause_records(sub, valid_law_ids, attached_by_section)

    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "language_filter": language_filter or "all",
        "total_clauses": len(rows),
        "summary": summary,
        "by_language": by_language,
        "items": outputs,
    }

    out_dir = Path(results_dir)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"clauses_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    payload["saved_to"] = str(out_file)
    return payload


def prepare_review_sample(
    source_json_paths: list[Path | str],
    output_json_path: Path | str,
    output_md_path: Path | str | None = None,
    *,
    sample_size: int = 20,
    seed: int = 42,
) -> dict[str, Any]:
    """Export up to sample_size outputs with blank reviewer fields for law-student review."""
    pool: list[dict[str, Any]] = []
    for raw_p in source_json_paths:
        p = Path(raw_p)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        data = json.loads(p.read_text(encoding="utf-8"))
        for item in data.get("items", []):
            pool.append({"source_file": p.name, **item})

    rng = random.Random(seed)
    picked = rng.sample(pool, min(sample_size, len(pool))) if pool else []

    review_items: list[dict[str, Any]] = []
    md_lines = [
        "# Law Student Review Sheet",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')} | Sample count: {len(picked)}",
        "",
        "Instructions: Mark `true`/`false` in JSON for `citation_supports_answer`, "
        "`explanation_accurate`, and `risk_flag_appropriate` (if clause), plus free-text `reviewer_notes`.",
        "",
    ]

    for idx, item in enumerate(picked, start=1):
        kind = item.get("kind", "qa")
        if kind == "qa":
            rc = item.get("rentcheck", item)
            prompt_text = item.get("question", "")
            answer_en = rc.get("answer_en", "")
            answer_ta = rc.get("answer_ta", "")
            citations = rc.get("citations", [])
            risk = None
        else:
            prompt_text = item.get("clause_text", "")
            answer_en = item.get("explanation_en", "")
            answer_ta = item.get("explanation_ta", "")
            citations = item.get("citations", [])
            risk = item.get("predicted_risk")

        entry = {
            "sample_no": idx,
            "id": item.get("id", f"item_{idx}"),
            "kind": kind,
            "language": item.get("language", "en"),
            "input_text": prompt_text,
            "predicted_risk": risk,
            "output_en": answer_en,
            "output_ta": answer_ta,
            "citations": citations,
            "citation_supports_answer": None,
            "explanation_accurate": None,
            "risk_flag_appropriate": None if kind == "clause" else "n/a",
            "reviewer_notes": "",
        }
        review_items.append(entry)

        md_lines.extend(
            [
                f"## {idx}. `{entry['id']}` ({entry['kind']}, lang={entry['language']})",
                f"- **Input:** {prompt_text}",
                f"- **Predicted Risk:** `{risk}`" if risk is not None else "- **Type:** Q&A",
                f"- **Citations:** `{citations}`",
                f"- **Output (EN):** {answer_en}",
                f"- **Output (TA):** {answer_ta}" if answer_ta else "- **Output (TA):** _(empty)_",
                "- **Reviewer verdicts:** citation_supports_answer=`___` | explanation_accurate=`___` | notes: `___`",
                "",
            ]
        )

    out_json = Path(output_json_path)
    if not out_json.is_absolute():
        out_json = PROJECT_ROOT / out_json
    out_json.parent.mkdir(parents=True, exist_ok=True)
    sheet = {"sample_count": len(review_items), "items": review_items}
    out_json.write_text(json.dumps(sheet, indent=2, ensure_ascii=False), encoding="utf-8")

    if output_md_path:
        out_md = Path(output_md_path)
        if not out_md.is_absolute():
            out_md = PROJECT_ROOT / out_md
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(md_lines), encoding="utf-8")

    return sheet


def score_review_sample(reviewed_json_path: Path | str) -> dict[str, Any]:
    """Summarize completed law-student review verdicts without extrapolating blanks."""
    p = Path(reviewed_json_path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    data = json.loads(p.read_text(encoding="utf-8"))
    items = data.get("items", [])

    cite_checked = [i for i in items if isinstance(i.get("citation_supports_answer"), bool)]
    expl_checked = [i for i in items if isinstance(i.get("explanation_accurate"), bool)]
    risk_checked = [i for i in items if isinstance(i.get("risk_flag_appropriate"), bool)]

    cite_ok = sum(1 for i in cite_checked if i["citation_supports_answer"] is True)
    expl_ok = sum(1 for i in expl_checked if i["explanation_accurate"] is True)
    risk_ok = sum(1 for i in risk_checked if i["risk_flag_appropriate"] is True)

    return {
        "total_items": len(items),
        "citation_reviewed_n": len(cite_checked),
        "citation_accuracy": round(cite_ok / len(cite_checked), 4) if cite_checked else None,
        "explanation_reviewed_n": len(expl_checked),
        "explanation_accuracy": round(expl_ok / len(expl_checked), 4) if expl_checked else None,
        "risk_reviewed_n": len(risk_checked),
        "risk_agreement_rate": round(risk_ok / len(risk_checked), 4) if risk_checked else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate annotated clauses and law-student reviews.")
    parser.add_argument("--clauses", default="data/eval/annotated_clauses.json")
    parser.add_argument("--results-dir", default="eval/results")
    parser.add_argument("--language", choices=["all", "en", "ta"], default="all")
    parser.add_argument(
        "--prepare-review-sample",
        nargs="+",
        metavar="RESULTS_JSON",
        help="Export up to 20 items from eval result JSONs for law-student review.",
    )
    parser.add_argument("--review-json", default="data/eval/law_student_review.json")
    parser.add_argument("--review-md", default="data/eval/law_student_review.md")
    parser.add_argument(
        "--score-review",
        metavar="REVIEWED_JSON",
        help="Summarize completed verdicts from a reviewed JSON sheet.",
    )
    args = parser.parse_args()

    try:
        if args.score_review:
            print(json.dumps(score_review_sample(args.score_review), indent=2))
            return
        if args.prepare_review_sample:
            sheet = prepare_review_sample(
                args.prepare_review_sample,
                args.review_json,
                args.review_md,
            )
            print(f"Prepared {sheet['sample_count']} items in {args.review_json} and {args.review_md}")
            return

        res = evaluate_clauses(
            args.clauses, args.results_dir, language_filter=args.language
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(1)

    print(json.dumps(res["summary"], indent=2))
    print(f"Saved clause eval report to {res['saved_to']}")


if __name__ == "__main__":
    main()
