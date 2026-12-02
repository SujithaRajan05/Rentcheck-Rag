import json
import subprocess
import sys
from pathlib import Path

from app.ingest.build_index import (
    AMENDMENTS_COLLECTION,
    SECTIONS_COLLECTION,
    build_bm25_index,
    is_v1_retrievable_amendment,
    is_v1_retrievable_section,
    load_jsonl,
)
from app.retrieval.hybrid import (
    bm25_search,
    get_applicability_records,
    release_embedder,
    search,
    vector_search,
)
from app.retrieval.rerank import release_reranker, rerank
from app.retrieval.scope import is_out_of_scope
from eval import run_eval


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SECTIONS_JSONL = PROJECT_ROOT / "data" / "processed" / "sections.jsonl"
AMENDMENTS_JSONL = PROJECT_ROOT / "data" / "processed" / "amendments.jsonl"


def test_superseded_sections_never_appear_by_default():
    superseded_ids = {f"tn-tenancy-2017-s{n}" for n in range(30, 40)}
    for query in ("Rent Court procedure", "appeal to Rent Tribunal", "jurisdiction of Rent Court"):
        bm25_hits = bm25_search(query, top_k=20)
        assert not (superseded_ids & {h["id"] for h in bm25_hits})

        vec_hits = vector_search(query, top_k=20)
        assert not (superseded_ids & {h["id"] for h in vec_hits})

        hyb_hits = search(query, top_k=20)
        assert not (superseded_ids & {h["id"] for h in hyb_hits})


def test_amended_section_returns_linked_amendments_without_shrinking_top_k():
    # Query targeting Section 11 (Security deposit, amended by tn-tenancy-2018-a39-s9)
    results = search("security deposit refund within one month", top_k=5)
    primary = [r for r in results if not r["attached"]]
    assert len(primary) == 5, "Attached amendments must not reduce ranked top_k count"

    ids_all = {r["id"] for r in results}
    assert "tn-tenancy-2017-s11" in {r["id"] for r in primary}
    assert "tn-tenancy-2018-a39-s9" in ids_all

    # Reranking top 20 -> top 5 also preserves 5 primary slots + linked amendments
    candidates = search("can the landlord enter my house", top_k=20)
    release_embedder()
    reranked = rerank("can the landlord enter my house", candidates, top_k=5)
    release_reranker()
    rr_primary = [r for r in reranked if not r["attached"]]
    assert len(rr_primary) == 5
    assert "tn-tenancy-2017-s17" in {r["id"] for r in rr_primary}
    assert "tn-tenancy-2022-a19-s5" in {r["id"] for r in reranked}


def test_bm25_finds_section_11_and_4a():
    hits_11 = bm25_search("section 11", top_k=5)
    assert any(h["id"] == "tn-tenancy-2017-s11" for h in hits_11)

    hits_4a = bm25_search("4-A", top_k=5)
    assert any(h["id"] == "tn-tenancy-2018-a39-s4A" for h in hits_4a)


def test_applicability_records_excluded_from_default_search_and_gated():
    app_ids = {
        "tn-tenancy-2019-a22-s1",
        "tn-tenancy-2019-a22-s5",
        "tn-tenancy-2020-a3-s1",
        "tn-tenancy-2020-a3-s3",
        "tn-tenancy-2022-a19-s1",
    }

    for q in ("security deposit refund", "when did the Act start", "older tenancies before commencement"):
        hyb_ids = {r["id"] for r in search(q, top_k=20)}
        assert app_ids.isdisjoint(hyb_ids), f"Applicability record leaked into default search for {q!r}"

    # Direct call returns all 5 applicability records
    all_app = get_applicability_records()
    assert {r["id"] for r in all_app} == app_ids

    # Query-gated call returns them ONLY for commencement/older-tenancy queries
    assert {r["id"] for r in get_applicability_records("when did the Act start?")} == app_ids
    assert {r["id"] for r in get_applicability_records("does it apply to older tenancies?")} == app_ids
    assert get_applicability_records("security deposit refund") == []
    release_embedder()


def test_amendments_mode_attach_only_vs_ranked(monkeypatch):
    # In ranked mode, BM25 finds 4-A directly as a ranked amendment
    ranked_bm25 = bm25_search("4-A", top_k=5, amendments_mode="ranked")
    assert any(h["id"] == "tn-tenancy-2018-a39-s4A" and h["type"] == "amendment" for h in ranked_bm25)

    # In attach_only mode (via env var), neither BM25 nor vector nor primary search returns amendments
    monkeypatch.setenv("AMENDMENTS_MODE", "attach_only")
    attach_bm25 = bm25_search("security deposit", top_k=10)
    assert all(h["type"] == "section" for h in attach_bm25)

    attach_vec = vector_search("security deposit refund", top_k=10)
    assert all(h["type"] == "section" for h in attach_vec)

    attach_hyb = search("security deposit refund", top_k=5)
    primary = [r for r in attach_hyb if not r["attached"]]
    attached = [r for r in attach_hyb if r["attached"]]
    assert len(primary) == 5
    assert all(r["type"] == "section" for r in primary)
    assert "tn-tenancy-2017-s11" in {r["id"] for r in primary}
    assert any(a["id"] == "tn-tenancy-2018-a39-s9" for a in attached)
    release_embedder()


def test_index_build_is_repeatable(tmp_path: Path):
    all_secs = [r for r in load_jsonl(SECTIONS_JSONL) if is_v1_retrievable_section(r)]
    all_amds = [r for r in load_jsonl(AMENDMENTS_JSONL) if is_v1_retrievable_amendment(r)]

    p1 = build_bm25_index(all_secs, all_amds, tmp_path / "bm25_a.pkl")
    p2 = build_bm25_index(all_secs, all_amds, tmp_path / "bm25_b.pkl")
    assert p1["ids"] == p2["ids"]
    assert len(p1["ids"]) == len(all_secs) + len(all_amds)
    assert p1["documents"] == p2["documents"]

    # Also verify persisted Chroma collections & BM25 match expected V1 counts
    import chromadb

    client = chromadb.PersistentClient(path=str(PROJECT_ROOT / "indexes" / "chroma"))
    sec_coll = client.get_collection(SECTIONS_COLLECTION)
    amd_coll = client.get_collection(AMENDMENTS_COLLECTION)
    assert sec_coll.count() == 37
    assert amd_coll.count() == 35


def test_scope_guard_flags_court_procedure_not_deposit():
    assert is_out_of_scope("who files a case in the Rent Court")
    assert is_out_of_scope("what is the court fee for appeal to Rent Tribunal")
    assert is_out_of_scope("security deposit refund") == ""
    assert is_out_of_scope("can the landlord enter my house") == ""


def test_run_eval_insufficient_sample_and_missing_file(tmp_path: Path, monkeypatch):
    # 1. Missing questions.json must exit non-zero
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "eval.run_eval",
            "--questions",
            str(tmp_path / "does_not_exist.json"),
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "STOP" in proc.stderr

    # 2. N < 30 must label metrics "insufficient sample (N=...)"
    q_file = tmp_path / "small_questions.json"
    q_file.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "security deposit refund",
                    "language": "en",
                    "expected_sections": ["tn-tenancy-2017-s11"],
                    "should_refuse": False,
                },
                {
                    "id": "q2",
                    "question": "who files a case in the Rent Court",
                    "language": "en",
                    "expected_sections": [],
                    "should_refuse": True,
                },
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        run_eval,
        "bm25_search",
        lambda q, top_k=5, amendments_mode=None: [{"id": "tn-tenancy-2017-s11", "attached": False}],
    )
    monkeypatch.setattr(
        run_eval,
        "vector_search",
        lambda q, top_k=5, amendments_mode=None: [{"id": "tn-tenancy-2017-s11", "attached": False}],
    )
    monkeypatch.setattr(
        run_eval,
        "search",
        lambda q, top_k=20, amendments_mode=None: [{"id": "tn-tenancy-2017-s11", "attached": False, "text": "x"}],
    )
    monkeypatch.setattr(
        run_eval,
        "rerank",
        lambda q, cands, top_k=5: [{"id": "tn-tenancy-2017-s11", "attached": False}],
    )
    monkeypatch.setattr(run_eval, "release_embedder", lambda: None)
    monkeypatch.setattr(run_eval, "release_reranker", lambda: None)

    out = run_eval.evaluate(
        questions_path=q_file, results_dir=tmp_path / "results"
    )
    assert out["insufficient_sample"] is True
    assert out["sample_label"] == "insufficient sample (N=2)"
    assert out["should_refuse"]["flagged"] == 1
    assert set(out["modes"].keys()) == {"ranked", "attach_only"}
    for mode_res in out["modes"].values():
        assert set(mode_res["variants"].keys()) == {
            "random",
            "bm25",
            "vector",
            "hybrid",
            "hybrid_rerank",
        }
        assert mode_res["variants"]["random"]["draws"] == 200

    # 3. Example template file must be rejected
    import pytest

    with pytest.raises(ValueError):
        run_eval.evaluate(
            questions_path=PROJECT_ROOT / "data" / "eval" / "questions.example.json",
            results_dir=tmp_path / "results",
        )


def test_eval_attached_amendment_slot_rule():
    # Attached amendments must NOT push rank 5 out of top 5, and an expected amendment ID
    # counts ONLY if it is ranked in top 5 or attached to a section ranked in top 5.
    mock_results = [
        {"id": "tn-tenancy-2017-s11", "attached": False},  # rank 1
        {"id": "tn-tenancy-2017-s2", "attached": False},   # rank 2
        {"id": "tn-tenancy-2017-s4", "attached": False},   # rank 3
        {"id": "tn-tenancy-2017-s8", "attached": False},   # rank 4
        {"id": "tn-tenancy-2017-s9", "attached": False},   # rank 5
        {"id": "tn-tenancy-2017-s15", "attached": False},  # rank 6 (outside @5)
        {"id": "tn-tenancy-2018-a39-s9", "attached": True, "attached_to": "tn-tenancy-2017-s11"},
        {"id": "tn-tenancy-2022-a19-s4", "attached": True, "attached_to": "tn-tenancy-2017-s15"},
    ]
    slots = run_eval.extract_top_k_slots(mock_results, top_k=5)
    assert len(slots) == 5
    # Rank 5 (s9) is NOT pushed out by attached s9/s15 amendments
    assert "tn-tenancy-2017-s9" in slots[4]

    # Amendment attached to rank-1 section counts at rank 1 (MRR@5 = 1.0)
    hit_attached_top5 = run_eval.compute_slot_metrics(
        [{"id": "q_amd_hit", "expected_sections": ["tn-tenancy-2018-a39-s9"]}],
        {"q_amd_hit": slots},
    )
    assert hit_attached_top5["recall@5"] == 1.0
    assert hit_attached_top5["mrr@5"] == 1.0

    # Amendment attached ONLY to rank-6 section does NOT count in @5
    miss_attached_rank6 = run_eval.compute_slot_metrics(
        [{"id": "q_amd_miss", "expected_sections": ["tn-tenancy-2022-a19-s4"]}],
        {"q_amd_miss": slots},
    )
    assert miss_attached_rank6["recall@5"] == 0.0
    assert miss_attached_rank6["mrr@5"] == 0.0
