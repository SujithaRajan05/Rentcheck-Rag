"""Compare RentCheck (RAG + Verify) against a plain LLM baseline without retrieval."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.analysis.explain import RetrieverCallable, _default_retrieve_batch, answer_question
from app.analysis.llm import LLMCallable, call_llm_json
from app.ingest.build_index import PROJECT_ROOT, load_jsonl
from app.retrieval.hybrid import is_applicability_question, get_applicability_records
from app.ingest.build_index import format_document_text


def load_valid_law_ids() -> set[str]:
    """Return every genuine section and amendment record id in processed data."""
    load_dotenv()
    sec_path = PROJECT_ROOT / os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    amd_path = PROJECT_ROOT / os.getenv("AMENDMENTS_PATH", "data/processed/amendments.jsonl")
    valid: set[str] = set()
    for p in (sec_path, amd_path):
        if p.exists():
            for rec in load_jsonl(p):
                valid.add(rec["id"])
    return valid


def load_eval_questions(
    questions_path: Path | str = Path("data/eval/questions.json"),
    *,
    language_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Load validated eval questions; refuse missing or example-only files."""
    q_path = Path(questions_path)
    if not q_path.is_absolute():
        q_path = PROJECT_ROOT / q_path

    if q_path.name == "questions.example.json":
        raise ValueError(f"Refusing to run evaluation on example template file: {q_path}")
    if not q_path.exists():
        raise FileNotFoundError(
            f"Evaluation file missing: {q_path}. Create data/eval/questions.json first."
        )

    questions: list[dict[str, Any]] = json.loads(q_path.read_text(encoding="utf-8"))
    if any(str(q.get("id", "")).startswith("example_") for q in questions):
        raise ValueError(
            "Refusing to evaluate format-only dummy entries with id prefix 'example_'."
        )

    if language_filter and language_filter != "all":
        questions = [q for q in questions if q.get("language", "en") == language_filter]
    return questions


def ask_plain_llm(
    question: str,
    *,
    language: str = "en",
    llm_fn: LLMCallable | None = None,
) -> dict[str, Any]:
    """Run plain LLM baseline (no RAG context) on a single question."""
    system_prompt = (
        "You are a helpful legal assistant answering questions about the "
        "Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017. "
        "Return valid JSON only."
    )
    user_prompt = (
        f"LANGUAGE REQUESTED: {language}\n"
        "Answer the question below using your general knowledge. Cite section ids using format "
        "'tn-tenancy-2017-s<num>' if known. If the question is outside Tamil Nadu residential tenancy "
        "or cannot be answered reliably, set refused=true and answered=false.\n"
        'Return ONLY JSON: {"answer_en": "...", "answer_ta": "...", "citations": ["..."], '
        '"answered": true, "refused": false, "refusal_reason": ""}\n\n'
        f"QUESTION:\n{question}"
    )
    resp = call_llm_json(system_prompt, user_prompt, llm_fn=llm_fn)
    return {
        "question": question,
        "answer_en": str(resp.get("answer_en", "")),
        "answer_ta": str(resp.get("answer_ta", "")),
        "citations": [str(c).strip() for c in resp.get("citations", []) if str(c).strip()],
        "answered": bool(resp.get("answered", not resp.get("refused", False))),
        "refused": bool(resp.get("refused", False)),
        "refusal_reason": str(resp.get("refusal_reason", "")),
    }


def _score_qa_records(
    records: list[dict[str, Any]],
    valid_law_ids: set[str],
    attached_by_section: dict[str, set[str]],
) -> dict[str, Any]:
    good = [r for r in records if not r.get("should_refuse", False)]
    traps = [r for r in records if r.get("should_refuse", False)]

    answered_good = [r for r in good if r["answered"] and not r["refused"]]
    wrong_refusals = [r for r in good if r["refused"] or not r["answered"]]

    valid_cites_count = 0
    expected_hits = 0
    for r in answered_good:
        cites = r.get("citations", [])
        if cites and all(cid in valid_law_ids for cid in cites):
            valid_cites_count += 1
        expanded_cites = set(cites)
        for cid in cites:
            expanded_cites |= attached_by_section.get(cid, set())
        expected = set(r.get("expected_sections", []))
        if expected and (expanded_cites & expected):
            expected_hits += 1

    correct_trap_refusals = sum(1 for r in traps if r["refused"])

    return {
        "good_questions_n": len(good),
        "answered_n": len(answered_good),
        "answered_rate": round(len(answered_good) / len(good), 4) if good else 0.0,
        "wrong_refusals_n": len(wrong_refusals),
        "wrong_refusal_rate": round(len(wrong_refusals) / len(good), 4) if good else 0.0,
        "valid_citation_rate_on_answered": (
            round(valid_cites_count / len(answered_good), 4) if answered_good else 0.0
        ),
        "expected_section_hit_rate_on_good": (
            round(expected_hits / len(good), 4) if good else 0.0
        ),
        "trap_questions_n": len(traps),
        "trap_correct_refusals_n": correct_trap_refusals,
        "trap_refusal_accuracy": (
            round(correct_trap_refusals / len(traps), 4) if traps else 0.0
        ),
    }


def compare_systems(
    questions_path: Path | str = Path("data/eval/questions.json"),
    results_dir: Path | str = Path("eval/results"),
    *,
    language_filter: str | None = None,
    retriever_fn: RetrieverCallable | None = None,
    rag_llm_fn: LLMCallable | None = None,
    verify_llm_fn: LLMCallable | None = None,
    baseline_llm_fn: LLMCallable | None = None,
    run_llm_support_check: bool = True,
) -> dict[str, Any]:
    """Evaluate RentCheck vs plain LLM baseline on the same Q&A and trap set."""
    load_dotenv()
    questions = load_eval_questions(questions_path, language_filter=language_filter)

    if (rag_llm_fn is None or baseline_llm_fn is None) and not os.getenv("LLM_API_KEY", "").strip():
        raise RuntimeError(
            "LLM_API_KEY is not configured in .env. Set LLM_API_KEY before running compare_chatgpt.py."
        )

    valid_law_ids = load_valid_law_ids()
    sec_path = PROJECT_ROOT / os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    sections = load_jsonl(sec_path) if sec_path.exists() else []
    attached_by_section = {
        s["id"]: set(s.get("amended_by", []))
        for s in sections
        if s.get("status") == "original_text_amended"
    }

    # Pre-retrieve once when using live retrieval so embedding/reranker models load once each
    cached_retrieval: dict[str, list[dict[str, Any]]] = {}
    if retriever_fn is None:
        non_trap_qs = [q["question"] for q in questions if not q.get("should_refuse", False)]
        if non_trap_qs:
            batch = _default_retrieve_batch(non_trap_qs)
            for q_text, ret in zip(non_trap_qs, batch):
                if is_applicability_question(q_text):
                    existing = {item["id"] for item in ret}
                    for app_rec in get_applicability_records(q_text):
                        if app_rec["id"] not in existing:
                            ret.append(
                                {
                                    "id": app_rec["id"],
                                    "type": "amendment",
                                    "text": format_document_text(app_rec),
                                    "score": 1.0,
                                    "attached": False,
                                    "human_verified": bool(app_rec.get("human_verified", False)),
                                    "source_url": app_rec.get("source_url", ""),
                                }
                            )
                cached_retrieval[q_text] = ret

    rentcheck_records: list[dict[str, Any]] = []
    baseline_records: list[dict[str, Any]] = []
    paired_outputs: list[dict[str, Any]] = []

    for item in questions:
        qid = item["id"]
        qtext = item["question"]
        lang = item.get("language", "en")
        expected = list(item.get("expected_sections", []))
        should_refuse = bool(item.get("should_refuse", False))

        if retriever_fn is not None:
            q_retriever = retriever_fn
        elif qtext in cached_retrieval:
            q_retriever = lambda _q, r=cached_retrieval[qtext]: r
        else:
            q_retriever = lambda _q: []

        rc_res = answer_question(
            qtext,
            language=lang,
            retriever_fn=q_retriever,
            llm_fn=rag_llm_fn,
            verify_llm_fn=verify_llm_fn,
            run_llm_support_check=run_llm_support_check,
        )
        bl_res = ask_plain_llm(qtext, language=lang, llm_fn=baseline_llm_fn)

        rc_entry = {
            "id": qid,
            "language": lang,
            "should_refuse": should_refuse,
            "expected_sections": expected,
            "answered": bool(rc_res.get("answered", False)),
            "refused": bool(rc_res.get("refused", False)),
            "citations": list(rc_res.get("citations", [])),
        }
        bl_entry = {
            "id": qid,
            "language": lang,
            "should_refuse": should_refuse,
            "expected_sections": expected,
            "answered": bool(bl_res.get("answered", False)),
            "refused": bool(bl_res.get("refused", False)),
            "citations": list(bl_res.get("citations", [])),
        }
        rentcheck_records.append(rc_entry)
        baseline_records.append(bl_entry)
        paired_outputs.append(
            {
                "id": qid,
                "kind": "qa",
                "language": lang,
                "question": qtext,
                "should_refuse": should_refuse,
                "expected_sections": expected,
                "rentcheck": rc_res,
                "plain_llm_baseline": bl_res,
            }
        )

    summary = {
        "rentcheck": _score_qa_records(rentcheck_records, valid_law_ids, attached_by_section),
        "plain_llm_baseline": _score_qa_records(
            baseline_records, valid_law_ids, attached_by_section
        ),
    }

    by_language: dict[str, Any] = {}
    langs = sorted({item.get("language", "en") for item in questions})
    for lang in langs:
        rc_sub = [r for r in rentcheck_records if r["language"] == lang]
        bl_sub = [r for r in baseline_records if r["language"] == lang]
        by_language[lang] = {
            "rentcheck": _score_qa_records(rc_sub, valid_law_ids, attached_by_section),
            "plain_llm_baseline": _score_qa_records(
                bl_sub, valid_law_ids, attached_by_section
            ),
        }

    total_n = len(questions)
    insufficient = total_n < 30
    payload = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "language_filter": language_filter or "all",
        "total_questions": total_n,
        "insufficient_sample": insufficient,
        "sample_label": f"insufficient sample (N={total_n})" if insufficient else f"N={total_n}",
        "llm_model": os.getenv("LLM_MODEL", "gpt-4o-mini"),
        "summary": summary,
        "by_language": by_language,
        "items": paired_outputs,
    }

    out_dir = Path(results_dir)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"compare_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    payload["saved_to"] = str(out_file)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare RentCheck vs plain LLM baseline.")
    parser.add_argument("--questions", default="data/eval/questions.json")
    parser.add_argument("--results-dir", default="eval/results")
    parser.add_argument("--language", choices=["all", "en", "ta"], default="all")
    args = parser.parse_args()

    try:
        res = compare_systems(
            args.questions, args.results_dir, language_filter=args.language
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Comparison sample ({res['language_filter']}): {res['sample_label']}")
    print("| System | Good N | Answered Rate | Wrong Refusal | Valid Citation Rate | Section Hit | Trap Refusal Acc |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for sys_name in ("rentcheck", "plain_llm_baseline"):
        m = res["summary"][sys_name]
        print(
            f"| {sys_name} | {m['good_questions_n']} | {m['answered_rate']:.4f} | "
            f"{m['wrong_refusal_rate']:.4f} | {m['valid_citation_rate_on_answered']:.4f} | "
            f"{m['expected_section_hit_rate_on_good']:.4f} | {m['trap_refusal_accuracy']:.4f} |"
        )
    print(f"\nSaved comparison report to {res['saved_to']}")


if __name__ == "__main__":
    main()
