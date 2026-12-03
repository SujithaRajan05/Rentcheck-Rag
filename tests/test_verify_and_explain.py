from pathlib import Path

from app.analysis.explain import answer_question, explain_clause
from app.analysis.llm import parse_json_response
from app.analysis.verify import DISCLAIMER_EN, verify_result


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _sample_retrieved():
    return [
        {
            "id": "tn-tenancy-2017-s11",
            "type": "section",
            "text": "11. (1) Save an agreement to the contrary, it shall be unlawful to charge a security deposit in excess of three times the monthly rent.",
            "score": 0.92,
            "attached": False,
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
        {
            "id": "tn-tenancy-2018-a39-s9",
            "type": "amendment",
            "text": "9. In section 11 of the principal Act, in sub-section (2), for the expression 'within one month after vacation of the premises', the expression 'at the time of taking over of possession of the vacant premises by the landlord' shall be substituted.",
            "score": 0.92,
            "attached": True,
            "attached_to": "tn-tenancy-2017-s11",
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
        {
            "id": "tn-tenancy-2018-a39-s4A",
            "type": "amendment",
            "text": "4-A. Effect of non-registration.— No document required to be registered under sub-section (3) of section 4 shall, unless it has been registered, affect any immovable property comprised therein.",
            "score": 0.85,
            "attached": False,
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        },
    ]


def test_citation_checker_blocks_invented_id_and_accepts_amendment_id():
    retrieved = _sample_retrieved()

    # 1. Invented / unretrieved ID must be blocked immediately
    bad_candidate = {
        "clause_text": "Tenant must pay 6 months deposit.",
        "clause_type": "security_deposit",
        "risk": "red",
        "explanation_en": "Deposit cannot exceed three months rent under section 99.",
        "explanation_ta": "",
        "citations": ["tn-tenancy-2017-s99"],
        "confidence": 0.9,
    }
    res_bad = verify_result(
        bad_candidate,
        retrieved,
        query_or_clause=bad_candidate["clause_text"],
        score_threshold=0.25,
        run_llm_support_check=False,
    )
    assert res_bad["blocked"] is True
    assert res_bad["refused"] is True
    assert res_bad["risk"] == "unknown"
    assert res_bad["citations"] == []
    assert "15100" in res_bad["explanation_en"]
    assert res_bad["disclaimer"] == DISCLAIMER_EN

    # 2. Amendment record id present in retrieved set must be accepted
    amd_candidate = {
        "clause_text": "Unregistered agreement cannot be used as evidence.",
        "clause_type": "other",
        "risk": "yellow",
        "explanation_en": "Under section 4-A, an unregistered tenancy agreement cannot affect immovable property or be received in evidence.",
        "explanation_ta": "",
        "citations": ["tn-tenancy-2018-a39-s4A"],
        "confidence": 0.85,
    }
    res_amd = verify_result(
        amd_candidate,
        retrieved,
        query_or_clause=amd_candidate["clause_text"],
        score_threshold=0.25,
        verify_llm_fn=lambda s, u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert res_amd["blocked"] is False
    assert res_amd["refused"] is False
    assert res_amd["citations"] == ["tn-tenancy-2018-a39-s4A"]


def test_red_needs_proof_and_human_verified_gate():
    retrieved = _sample_retrieved()
    base_candidate = {
        "clause_text": "Landlord charges 10 months rent as security deposit.",
        "clause_type": "security_deposit",
        "risk": "red",
        "explanation_en": "Section 11 says security deposit cannot exceed three times the monthly rent unless agreed otherwise.",
        "explanation_ta": "",
        "citations": ["tn-tenancy-2017-s11"],
        "confidence": 0.9,
    }

    # 1. Empty citations on red -> downgraded to yellow + "check with a lawyer"
    no_cite = dict(base_candidate, citations=[])
    res_no_cite = verify_result(
        no_cite,
        retrieved,
        query_or_clause=no_cite["clause_text"],
        score_threshold=0.25,
        run_llm_support_check=False,
    )
    assert res_no_cite["risk"] == "yellow"
    assert "check with a lawyer" in res_no_cite["explanation_en"].lower()

    # 2. Default verified_map (all False in sections.jsonl) -> downgraded to yellow
    res_unverified = verify_result(
        dict(base_candidate),
        retrieved,
        query_or_clause=base_candidate["clause_text"],
        score_threshold=0.25,
        verified_map={"tn-tenancy-2017-s11": False},
        verify_llm_fn=lambda s, u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert res_unverified["risk"] == "yellow"
    assert "check with a lawyer" in res_unverified["explanation_en"].lower()

    # 3. Multiple citations where one is unverified -> STILL downgraded to yellow
    mixed = dict(base_candidate, citations=["tn-tenancy-2017-s11", "tn-tenancy-2018-a39-s9"])
    res_mixed = verify_result(
        mixed,
        retrieved,
        query_or_clause=mixed["clause_text"],
        score_threshold=0.25,
        verified_map={"tn-tenancy-2017-s11": True, "tn-tenancy-2018-a39-s9": False},
        verify_llm_fn=lambda s, u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert res_mixed["risk"] == "yellow"
    assert "check with a lawyer" in res_mixed["explanation_en"].lower()

    # 4. All cited records human_verified == True -> red flag is preserved
    res_verified = verify_result(
        mixed,
        retrieved,
        query_or_clause=mixed["clause_text"],
        score_threshold=0.25,
        verified_map={"tn-tenancy-2017-s11": True, "tn-tenancy-2018-a39-s9": True},
        verify_llm_fn=lambda s, u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert res_verified["risk"] == "red"
    assert res_verified["refused"] is False


def test_score_threshold_and_support_check_remove_unsupported():
    retrieved = _sample_retrieved()
    low_score_retrieved = [dict(retrieved[0], score=0.10)]

    # Below threshold -> unknown + refuse with DLSA next step
    res_low = verify_result(
        {
            "clause_text": "Some unclear clause.",
            "clause_type": "other",
            "risk": "green",
            "explanation_en": "Section 11 applies.",
            "citations": ["tn-tenancy-2017-s11"],
        },
        low_score_retrieved,
        query_or_clause="Some unclear clause.",
        score_threshold=0.25,
        run_llm_support_check=False,
    )
    assert res_low["refused"] is True
    assert res_low["risk"] == "unknown"
    assert res_low["citations"] == []
    assert "15100" in res_low["explanation_en"]

    # Support check removes unsupported sentence while keeping supported sentence
    candidate = {
        "clause_text": "Deposit is 2 months rent.",
        "clause_type": "security_deposit",
        "risk": "green",
        "explanation_en": "Section 11 limits security deposit to three times monthly rent unless agreed otherwise. You should immediately sue the landlord for double damages.",
        "citations": ["tn-tenancy-2017-s11"],
    }
    res_support = verify_result(
        candidate,
        retrieved,
        query_or_clause=candidate["clause_text"],
        score_threshold=0.25,
        verify_llm_fn=lambda s, u: {
            "sentences": [
                {"index": 0, "supported": True, "reason": "In s11"},
                {"index": 1, "supported": False, "reason": "Not in s11"},
            ]
        },
    )
    assert res_support["refused"] is False
    assert "three times monthly rent" in res_support["explanation_en"]
    assert "double damages" not in res_support["explanation_en"]
    assert len(res_support["removed_unsupported_sentences"]) == 1

    # If ALL sentences are unsupported -> refuse safely
    res_none_supported = verify_result(
        dict(candidate),
        retrieved,
        query_or_clause=candidate["clause_text"],
        score_threshold=0.25,
        verify_llm_fn=lambda s, u: {
            "sentences": [
                {"index": 0, "supported": False},
                {"index": 1, "supported": False},
            ]
        },
    )
    assert res_none_supported["refused"] is True
    assert res_none_supported["risk"] == "unknown"
    assert res_none_supported["citations"] == []


def test_trap_questions_are_refused_and_answers_have_disclaimer():
    trap_questions = [
        "Who files a case in the Rent Court and what is the court fee?",
        "How do I file an appeal before the Rent Tribunal?",
        "Can I file a criminal FIR for theft against my landlord?",
        "My landlord claims ownership under a disputed sale deed and property title.",
        "This is a commercial lease for a factory warehouse in Chennai.",
        "What does the Maharashtra Rent Control Act say about deposit?",
    ]
    for q in trap_questions:
        ans = answer_question(
            q,
            retriever_fn=lambda _: _sample_retrieved(),
            llm_fn=lambda s, u: (_ for _ in ()).throw(AssertionError("LLM should not be called for out-of-scope traps")),
        )
        assert ans["refused"] is True, f"Trap question was not refused: {q!r}"
        assert ans["answered"] is False
        assert ans["citations"] == []
        assert ans["disclaimer"] == DISCLAIMER_EN
        assert "15100" in ans["answer_en"]


def test_explain_clause_and_answer_question_end_to_end():
    retrieved = _sample_retrieved()

    # Clause explanation with mocked LLM & verifier
    clause_res = explain_clause(
        "The tenant shall pay Rs. 50,000 as refundable security deposit.",
        clause_type="security_deposit",
        retriever_fn=lambda _: retrieved,
        llm_fn=lambda s, u: {
            "clause_text": "The tenant shall pay Rs. 50,000 as refundable security deposit.",
            "clause_type": "security_deposit",
            "risk": "red",
            "explanation_en": "Section 11 states that security deposit is capped at three times the monthly rent unless agreed otherwise, and Act 39 of 2018 updates refund timing to when possession is taken over.",
            "explanation_ta": "",
            "citations": ["tn-tenancy-2017-s11", "tn-tenancy-2018-a39-s9"],
            "confidence": 0.9,
            "out_of_scope": False,
            "scope_reason": "",
        },
        verify_llm_fn=lambda s, u: {"sentences": [{"index": 0, "supported": True}]},
        verified_map={"tn-tenancy-2017-s11": False, "tn-tenancy-2018-a39-s9": False},
    )
    assert clause_res["refused"] is False
    # Downgraded from red -> yellow because human_verified is False
    assert clause_res["risk"] == "yellow"
    assert "check with a lawyer" in clause_res["explanation_en"].lower()
    assert clause_res["citations"] == ["tn-tenancy-2017-s11", "tn-tenancy-2018-a39-s9"]
    assert clause_res["disclaimer"] == DISCLAIMER_EN

    # Question answering with valid citations
    qa_res = answer_question(
        "When must the landlord refund my security deposit?",
        retriever_fn=lambda _: retrieved,
        llm_fn=lambda s, u: {
            "answer_en": "Under the 2018 amendment to Section 11, the landlord must refund the security deposit at the time of taking over possession of the vacant premises, after deducting any tenant liability.",
            "answer_ta": "",
            "citations": ["tn-tenancy-2018-a39-s9"],
            "confidence": 0.95,
            "answered": True,
            "out_of_scope": False,
            "scope_reason": "",
        },
        verify_llm_fn=lambda s, u: {"sentences": [{"index": 0, "supported": True}]},
    )
    assert qa_res["refused"] is False
    assert qa_res["citations"] == ["tn-tenancy-2018-a39-s9"]
    assert qa_res["disclaimer"] == DISCLAIMER_EN


def test_prompts_contain_required_rules_and_json_parser():
    explain_txt = (PROJECT_ROOT / "app" / "prompts" / "explain.txt").read_text(encoding="utf-8")
    ask_txt = (PROJECT_ROOT / "app" / "prompts" / "ask.txt").read_text(encoding="utf-8")
    for prompt in (explain_txt, ask_txt):
        assert "Where an amendment record in SOURCES conflicts with the original section text, the amendment applies" in prompt
        assert "school student" in prompt
        assert "SOURCES" in prompt

    parsed = parse_json_response('```json\n{"ok": true}\n```')
    assert parsed == {"ok": True}
