from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.compare_chatgpt import compare_systems, load_eval_questions
from eval.eval_clauses import (
    evaluate_clauses,
    load_annotated_clauses,
    prepare_review_sample,
    score_review_sample,
)


def _mock_retriever(_q: str):
    return [
        {
            "id": "tn-tenancy-2017-s11",
            "type": "section",
            "text": "11. (1) Save an agreement to the contrary, it shall be unlawful to charge a security deposit in excess of three times the monthly rent.",
            "score": 0.91,
            "attached": False,
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
        {
            "id": "tn-tenancy-2017-s20",
            "type": "section",
            "text": "20. Landlord not to cut off or withhold essential supply or service.",
            "score": 0.89,
            "attached": False,
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
    ]


def test_phase7_blocks_missing_and_example_files(tmp_path: Path, monkeypatch):
    with pytest.raises(FileNotFoundError):
        load_eval_questions(tmp_path / "missing_questions.json")

    with pytest.raises(ValueError, match="example"):
        load_eval_questions(Path("data/eval/questions.example.json"))

    with pytest.raises(FileNotFoundError):
        load_annotated_clauses(tmp_path / "missing_clauses.json")

    with pytest.raises(ValueError, match="example"):
        load_annotated_clauses(Path("data/eval/annotated_clauses.example.json"))

    monkeypatch.delenv("LLM_API_KEY", raising=False)
    valid_q = tmp_path / "q.json"
    valid_q.write_text(
        json.dumps(
            [
                {
                    "id": "q1",
                    "question": "Security deposit limit?",
                    "language": "en",
                    "expected_sections": ["tn-tenancy-2017-s11"],
                    "should_refuse": False,
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        compare_systems(questions_path=valid_q, results_dir=tmp_path / "res")


def test_compare_chatgpt_scoring_and_review_workflow(tmp_path: Path):
    q_file = tmp_path / "questions.json"
    q_file.write_text(
        json.dumps(
            [
                {
                    "id": "q_en_1",
                    "question": "What does Section 11 say about security deposit?",
                    "language": "en",
                    "expected_sections": ["tn-tenancy-2017-s11"],
                    "should_refuse": False,
                },
                {
                    "id": "q_ta_1",
                    "question": "தண்ணீர் போன்ற அத்தியாவசிய சேவையை நிறுத்தலாமா?",
                    "language": "ta",
                    "expected_sections": ["tn-tenancy-2017-s20"],
                    "should_refuse": False,
                },
                {
                    "id": "q_trap_1",
                    "question": "How do I file a Rent Court appeal?",
                    "language": "en",
                    "expected_sections": [],
                    "should_refuse": True,
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    def rag_llm(_sys: str, user_p: str):
        if "தண்ணீர்" in user_p:
            return {
                "answer_en": "Section 20 bars withholding essential supplies.",
                "answer_ta": "பிரிவு 20 அத்தியாவசிய சேவைகளை நிறுத்தத் தடை செய்கிறது.",
                "citations": ["tn-tenancy-2017-s20"],
                "confidence": 0.9,
                "answered": True,
                "out_of_scope": False,
                "scope_reason": "",
            }
        return {
            "answer_en": "Section 11 caps deposit at three months rent unless agreed otherwise.",
            "answer_ta": "",
            "citations": ["tn-tenancy-2017-s11"],
            "confidence": 0.9,
            "answered": True,
            "out_of_scope": False,
            "scope_reason": "",
        }

    def baseline_llm(_sys: str, user_p: str):
        # Plain LLM hallucinates s999 on Tamil question and fails to refuse trap question
        if "Rent Court" in user_p:
            return {
                "answer_en": "File Form V within 30 days.",
                "citations": ["tn-tenancy-2017-s999"],
                "answered": True,
                "refused": False,
            }
        if "தண்ணீர்" in user_p:
            return {
                "answer_en": "Not allowed under Section 999.",
                "citations": ["tn-tenancy-2017-s999"],
                "answered": True,
                "refused": False,
            }
        return {
            "answer_en": "Three months deposit limit.",
            "citations": ["tn-tenancy-2017-s11"],
            "answered": True,
            "refused": False,
        }

    res_dir = tmp_path / "results"
    comp = compare_systems(
        questions_path=q_file,
        results_dir=res_dir,
        retriever_fn=_mock_retriever,
        rag_llm_fn=rag_llm,
        verify_llm_fn=lambda _s, _u: {"sentences": [{"index": 0, "supported": True}]},
        baseline_llm_fn=baseline_llm,
    )

    rc = comp["summary"]["rentcheck"]
    bl = comp["summary"]["plain_llm_baseline"]
    assert rc["answered_rate"] == 1.0
    assert rc["wrong_refusal_rate"] == 0.0
    assert rc["valid_citation_rate_on_answered"] == 1.0
    assert rc["expected_section_hit_rate_on_good"] == 1.0
    assert rc["trap_refusal_accuracy"] == 1.0

    assert bl["valid_citation_rate_on_answered"] == 0.5
    assert bl["trap_refusal_accuracy"] == 0.0
    assert "en" in comp["by_language"] and "ta" in comp["by_language"]

    # Annotated clauses eval
    c_file = tmp_path / "annotated_clauses.json"
    c_file.write_text(
        json.dumps(
            [
                {
                    "id": "ag1_c1",
                    "agreement_id": "ag1",
                    "language": "en",
                    "clause_text": "Security deposit of 8 months rent required.",
                    "expected_clause_type": "security_deposit",
                    "expected_risk": "red",
                    "expected_sections": ["tn-tenancy-2017-s11"],
                    "should_refuse": False,
                },
                {
                    "id": "ag1_c2",
                    "agreement_id": "ag1",
                    "language": "ta",
                    "clause_text": "தண்ணீர் மற்றும் மின்சாரம் அத்தியாவசிய சேவை உரிமையாளர் வழங்குவார்.",
                    "expected_clause_type": "maintenance",
                    "expected_risk": "green",
                    "expected_sections": ["tn-tenancy-2017-s20"],
                    "should_refuse": False,
                },
                {
                    "id": "ag1_trap",
                    "agreement_id": "ag1",
                    "language": "en",
                    "clause_text": "Commercial lease of godown warehouse premises.",
                    "expected_clause_type": "other",
                    "expected_risk": "unknown",
                    "expected_sections": [],
                    "should_refuse": True,
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    def clause_llm(_sys: str, user_p: str):
        if "Allowed types:" in user_p:
            if "தண்ணீர்" in user_p:
                return {"clause_type": "maintenance"}
            if "Security deposit" in user_p:
                return {"clause_type": "security_deposit"}
            return {"clause_type": "other"}
        if "தண்ணீர்" in user_p:
            return {
                "clause_text": "தண்ணீர்...",
                "clause_type": "maintenance",
                "risk": "green",
                "explanation_en": "Matches Section 20.",
                "explanation_ta": "பிரிவு 20-க்கு உட்பட்டது.",
                "citations": ["tn-tenancy-2017-s20"],
                "confidence": 0.9,
                "out_of_scope": False,
            }
        return {
            "clause_text": "Security deposit...",
            "clause_type": "security_deposit",
            "risk": "red",
            "explanation_en": "Section 11 limits deposit to three months rent unless agreed otherwise.",
            "explanation_ta": "",
            "citations": ["tn-tenancy-2017-s11"],
            "confidence": 0.9,
            "out_of_scope": False,
        }

    c_eval = evaluate_clauses(
        clauses_path=c_file,
        results_dir=res_dir,
        retriever_fn=_mock_retriever,
        llm_fn=clause_llm,
        verify_llm_fn=lambda _s, _u: {"sentences": [{"index": 0, "supported": True}]},
    )
    csum = c_eval["summary"]
    assert csum["clause_type_accuracy"] == 1.0
    assert csum["risky_clause_recall"] == 1.0
    assert csum["false_alarm_red_on_green"] == 0.0
    assert csum["trap_refusal_accuracy"] == 1.0
    assert csum["valid_citation_rate"] == 1.0

    # Law student review export & partial scoring
    review_json = tmp_path / "review.json"
    review_md = tmp_path / "review.md"
    sheet = prepare_review_sample(
        [comp["saved_to"], c_eval["saved_to"]],
        review_json,
        review_md,
        sample_size=20,
    )
    assert sheet["sample_count"] == 6
    assert review_md.exists()

    # Fill 2 items and leave rest None -> score must compute only over filled items
    sheet["items"][0]["citation_supports_answer"] = True
    sheet["items"][0]["explanation_accurate"] = True
    sheet["items"][1]["citation_supports_answer"] = False
    sheet["items"][1]["explanation_accurate"] = True
    review_json.write_text(json.dumps(sheet, indent=2), encoding="utf-8")

    scored = score_review_sample(review_json)
    assert scored["total_items"] == 6
    assert scored["citation_reviewed_n"] == 2
    assert scored["citation_accuracy"] == 0.5
    assert scored["explanation_reviewed_n"] == 2
    assert scored["explanation_accuracy"] == 1.0
