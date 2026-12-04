from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.analysis.explain import (
    answer_question,
    explain_clause,
    format_glossary_ta,
    load_glossary_ta,
)
from app.analysis.label import label_clause
from app.analysis.verify import DISCLAIMER_EN, DISCLAIMER_TA, verify_result
from app.api.main import create_app
from app.api.notices import FIXED_NOTICE_TEMPLATES, draft_notice_from_template
from eval.run_eval import compute_tamil_english_gap, evaluate


def _sample_retrieved_s11():
    return [
        {
            "id": "tn-tenancy-2017-s11",
            "type": "section",
            "text": "11. (1) Save an agreement to the contrary, it shall be unlawful to charge a security deposit in excess of three times the monthly rent.",
            "score": 0.91,
            "attached": False,
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        }
    ]


def test_tamil_glossary_and_prompt_injection():
    glossary = load_glossary_ta()
    terms = glossary.get("terms", {})
    for required in ("security_deposit", "eviction", "notice", "landlord", "tenant"):
        assert required in terms
        assert terms[required]["ta"]

    ta_block = format_glossary_ta("ta")
    assert "பாதுகாப்பு வைப்புத் தொகை" in ta_block
    assert "English only requested" in format_glossary_ta("en")

    captured_prompts: list[str] = []

    def mock_llm(sys_p: str, user_p: str):
        captured_prompts.append(user_p)
        if "QUESTION:" in user_p:
            return {
                "answer_en": "Section 11 caps security deposit at three times monthly rent unless agreed otherwise.",
                "answer_ta": "பிரிவு 11-ன்படி, மாற்று ஒப்பந்தம் இல்லாவிட்டால் பாதுகாப்பு வைப்புத் தொகை மூன்று மாத வாடகையை விட அதிகமாக இருக்கக் கூடாது.",
                "citations": ["tn-tenancy-2017-s11"],
                "confidence": 0.9,
                "answered": True,
                "out_of_scope": False,
                "scope_reason": "",
            }
        return {
            "clause_text": "10 மாத வாடகை பாதுகாப்பு வைப்புத் தொகை.",
            "clause_type": "security_deposit",
            "risk": "red",
            "explanation_en": "Section 11 states deposit shall not exceed three times monthly rent unless agreed otherwise.",
            "explanation_ta": "பிரிவு 11-ன்படி பாதுகாப்பு வைப்புத் தொகை மூன்று மாத வாடகையை விட அதிகமாக இருக்கக் கூடாது.",
            "citations": ["tn-tenancy-2017-s11"],
            "confidence": 0.9,
            "out_of_scope": False,
            "scope_reason": "",
        }

    res_explain = explain_clause(
        "10 மாத வாடகை பாதுகாப்பு வைப்புத் தொகை செலுத்த வேண்டும்.",
        clause_type="security_deposit",
        language="ta",
        retriever_fn=lambda _q: _sample_retrieved_s11(),
        llm_fn=mock_llm,
        verify_llm_fn=lambda _s, _u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert "பாதுகாப்பு வைப்புத் தொகை" in captured_prompts[0]
    assert res_explain["risk"] == "yellow"  # unverified record downgrades red -> yellow
    assert "வழக்கறிஞரிடம் சரிபார்க்கவும்" in res_explain["explanation_ta"]
    assert res_explain["disclaimer_ta"] == DISCLAIMER_TA

    res_ask = answer_question(
        "பாதுகாப்பு வைப்புத் தொகை வரம்பு என்ன?",
        language="both",
        retriever_fn=lambda _q: _sample_retrieved_s11(),
        llm_fn=mock_llm,
        verify_llm_fn=lambda _s, _u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert "பாதுகாப்பு வைப்புத் தொகை" in captured_prompts[1]
    assert res_ask["answered"] is True
    assert "tn-tenancy-2017-s11" in res_ask["citations"]
    assert res_ask["answer_ta"]

    # Tamil out-of-scope query returns Tamil refusal when language="ta"
    refused_ta = answer_question("வணிக வாடகை ஒப்பந்தம் செல்லுமா?", language="ta")
    assert refused_ta["refused"] is True
    assert "15100" in refused_ta["answer_ta"]


def test_verify_runs_support_check_on_tamil_text():
    retrieved = _sample_retrieved_s11()
    candidate = {
        "question": "வைப்புத் தொகை?",
        "answer_en": "",
        "answer_ta": "பிரிவு 11 மூன்று மாத வரம்பைக் குறிப்பிடுகிறது. கட்டாயம் காவல் நிலையத்தில் புகார் அளிக்கவும்.",
        "citations": ["tn-tenancy-2017-s11"],
        "answered": True,
    }
    res = verify_result(
        candidate,
        retrieved,
        query_or_clause="வைப்புத் தொகை?",
        language="ta",
        verify_llm_fn=lambda _s, _u: {
            "sentences": [
                {"index": 0, "supported": True},
                {"index": 1, "supported": False},
            ]
        },
    )
    assert res["refused"] is False
    assert "மூன்று மாத" in res["answer_ta"]
    assert "காவல் நிலையம்" not in res["answer_ta"]
    assert len(res["removed_unsupported_sentences"]) == 1


def test_tamil_clause_labeling():
    assert label_clause("பாதுகாப்பு வைப்புத் தொகை ரூ.50,000 செலுத்த வேண்டும்.") == "security_deposit"
    assert label_clause("மாதாந்திர வாடகை ரூ.15,000 ஆகும்.") == "rent_amount"
    assert label_clause("வீட்டின் பழுதுபார்ப்பு பணிகளை உரிமையாளர் செய்ய வேண்டும்.") == "repairs"
    assert label_clause("தண்ணீர் மற்றும் மின்சாரம் அத்தியாவசிய சேவை.") == "maintenance"
    assert label_clause("உள்வாடகைக்கு விட அனுமதி இல்லை.") == "subletting"


def test_all_five_notice_templates_bilingual_and_redacted():
    common_facts = {
        "date": "2026-12-04",
        "landlord_name": "Sundar",
        "tenant_name": "Kavitha 9876543210",
        "premises_address": "12 Gandhi Road, Chennai (kavitha@example.com, ID 1234 5678 9012)",
        "agreement_date": "2026-01-01",
        "issue_details": "Kitchen ceiling leak",
        "requested_days": "7",
        "vacate_date": "2026-12-31",
        "deposit_amount": "Rs. 45,000",
        "notes": "ID 1234 5678 9012 verified",
        "rent_amount": "Rs. 15,000",
        "rent_period": "November 2026",
        "payment_mode": "UPI",
        "service_details": "Water supply disconnected",
    }

    for ttype in FIXED_NOTICE_TEMPLATES:
        res = draft_notice_from_template(
            ttype, common_facts, language="both", polish=False
        )
        assert res["subject"]
        assert res["subject_ta"]
        assert res["draft_en"]
        assert res["draft_ta"]
        assert res["citations"]
        assert res["disclaimer"] == DISCLAIMER_EN
        assert res["disclaimer_ta"] == DISCLAIMER_TA
        combined = res["draft_en"] + "\n" + res["draft_ta"]
        assert "9876543210" not in combined
        assert "kavitha@example.com" not in combined
        assert "1234 5678 9012" not in combined
        assert "[PHONE]" in combined
        assert "[EMAIL]" in combined
        assert "[ID_NUMBER]" in combined

    app = create_app(use_llm_clause_fallback=False)
    client = TestClient(app)
    resp = client.post(
        "/draft-notice",
        json={
            "template_type": "essential_service_restoration",
            "facts": common_facts,
            "language": "ta",
            "polish": False,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["subject_ta"]
    assert "பிரிவு 20" in body["draft_ta"]


def test_eval_tamil_gap_calculation_and_language_filter(tmp_path: Path):
    sample_by_lang = {
        "en": {
            "random": {"n": 2, "recall@5": 0.25, "mrr@5": 0.12},
            "bm25": {"n": 2, "recall@5": 1.0, "mrr@5": 1.0},
            "vector": {"n": 2, "recall@5": 1.0, "mrr@5": 0.75},
            "hybrid": {"n": 2, "recall@5": 1.0, "mrr@5": 1.0},
            "hybrid_rerank": {"n": 2, "recall@5": 1.0, "mrr@5": 1.0},
        },
        "ta": {
            "random": {"n": 2, "recall@5": 0.25, "mrr@5": 0.12},
            "bm25": {"n": 2, "recall@5": 0.5, "mrr@5": 0.25},
            "vector": {"n": 2, "recall@5": 1.0, "mrr@5": 0.75},
            "hybrid": {"n": 2, "recall@5": 1.0, "mrr@5": 0.75},
            "hybrid_rerank": {"n": 2, "recall@5": 1.0, "mrr@5": 1.0},
        },
    }
    gap = compute_tamil_english_gap(sample_by_lang)
    assert gap["bm25"]["recall@5_gap_ta_minus_en"] == -0.5
    assert gap["hybrid"]["mrr@5_gap_ta_minus_en"] == -0.25
    assert gap["hybrid_rerank"]["recall@5_gap_ta_minus_en"] == 0.0

    # End-to-end smoke run on tiny tmp fixture (never stored in data/eval/questions.json)
    q_file = tmp_path / "bilingual_smoke.json"
    q_file.write_text(
        json.dumps(
            [
                {
                    "id": "smoke_en_1",
                    "question": "Can a landlord withhold essential supply like water or electricity?",
                    "language": "en",
                    "expected_sections": ["tn-tenancy-2017-s20"],
                    "should_refuse": False,
                },
                {
                    "id": "smoke_ta_1",
                    "question": "தண்ணீர் அல்லது மின்சாரம் போன்ற அத்தியாவசிய சேவையை வீட்டு உரிமையாளர் நிறுத்தலாமா?",
                    "language": "ta",
                    "expected_sections": ["tn-tenancy-2017-s20"],
                    "should_refuse": False,
                },
                {
                    "id": "smoke_ta_refuse",
                    "question": "வாடகை நீதிமன்றம் மேல்முறையீடு செய்வது எப்படி?",
                    "language": "ta",
                    "expected_sections": [],
                    "should_refuse": True,
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "results"
    ta_only = evaluate(
        questions_path=q_file,
        results_dir=out_dir,
        amendments_modes=("ranked",),
        language_filter="ta",
        random_draws=10,
    )
    assert ta_only["language_filter"] == "ta"
    assert ta_only["total_questions"] == 2
    assert ta_only["insufficient_sample"] is True
    assert ta_only["should_refuse"]["flagged"] == 1
    assert ta_only["should_refuse"]["by_language"]["ta"] == {"total": 1, "flagged": 1}

    both_langs = evaluate(
        questions_path=q_file,
        results_dir=out_dir,
        amendments_modes=("ranked",),
        language_filter="all",
        random_draws=10,
    )
    assert "en" in both_langs["by_language"]
    assert "ta" in both_langs["by_language"]
    assert "hybrid_rerank" in both_langs["tamil_vs_english_gap"]
    assert Path(both_langs["saved_to"]).exists()
