from pathlib import Path
import textwrap

import fitz
from fastapi.testclient import TestClient

from app.analysis.clauses import split_clauses
from app.analysis.label import CLAUSE_TYPES, label_clause
from app.analysis.verify import DISCLAIMER_EN, DISCLAIMER_TA
from app.api.main import create_app
from app.ingest.extract import extract_text_from_bytes
from app.privacy.redact import redact_pii


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures" / "agreements"


def _fake_retriever(query: str):
    return [
        {
            "id": "tn-tenancy-2017-s11",
            "type": "section",
            "text": "11. (1) Save an agreement to the contrary, it shall be unlawful to charge a security deposit in excess of three times the monthly rent.",
            "score": 0.90,
            "attached": False,
            "human_verified": False,
            "source_url": "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf",
        }
    ]


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    y = 50
    for raw_line in text.splitlines():
        wrapped_lines = textwrap.wrap(raw_line, width=85) or [""]
        for line in wrapped_lines:
            page.insert_text((50, y), line, fontsize=10)
            y += 14
            if y > 780:
                page = doc.new_page()
                y = 50
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_redact_pii_removes_phone_email_and_12_digit_id_preserves_money():
    sample = (
        "Tenant phone +91 98765 43210, alt 044-25342441, email suji.test@example.com, "
        "ID 1234 5678 9012 and 987654321012. Monthly rent is Rs. 18,000 and deposit is Rs. 1,50,000."
    )
    res = redact_pii(sample)
    assert "98765" not in res.redacted_text
    assert "25342441" not in res.redacted_text
    assert "suji.test@example.com" not in res.redacted_text
    assert "1234 5678 9012" not in res.redacted_text
    assert "987654321012" not in res.redacted_text
    assert "[PHONE]" in res.redacted_text
    assert "[EMAIL]" in res.redacted_text
    assert "[ID_NUMBER]" in res.redacted_text
    assert "Rs. 18,000" in res.redacted_text
    assert "Rs. 1,50,000" in res.redacted_text
    assert res.counts == {"email": 1, "id_12": 2, "phone": 2}


def test_clause_splitter_rules_and_llm_fallback():
    numbered = (
        "1. Monthly rent is Rs. 10,000.\n"
        "2. Security deposit is Rs. 30,000.\n"
        "3. Notice period is one month."
    )
    parts = split_clauses(numbered, use_llm_fallback=False)
    assert len(parts) == 3

    messy = (
        "The tenant agrees to pay rent every month on the fifth day without fail and the landlord "
        "holds a large advance deposit for the entire stay while prohibiting any subletting or "
        "modifications without written consent and requiring sixty days prior notice before vacating "
        "the residential premises in Chennai."
    )
    parts_llm = split_clauses(
        messy,
        llm_fn=lambda s, u: {
            "clauses": [
                "Tenant agrees to pay rent every month on the fifth day.",
                "Landlord holds an advance deposit and prohibits subletting without written consent.",
            ]
        },
    )
    assert len(parts_llm) == 2


def test_label_clause_rules_and_fallback():
    assert label_clause("Tenant paid security deposit of Rs. 50,000.") == "security_deposit"
    assert label_clause("Strict 12-month lock-in period applies.") == "lock_in"
    assert label_clause("Annual rent increase of 10% applies.") == "rent_increase"
    assert label_clause("Tenant shall not sublet the premises.") == "subletting"
    assert label_clause("Landlord may apply for eviction upon default.") == "eviction"
    assert label_clause("Give one month prior written notice to vacate.") == "notice_period"
    assert label_clause("Major structural repairs and plumbing are by landlord.") == "repairs"
    assert label_clause("Society charges and water charges are extra.") == "maintenance"
    assert label_clause("Monthly rent shall be Rs. 15,000.") == "rent_amount"
    assert label_clause("Pets are welcome in the building.") == "other"

    assert (
        label_clause(
            "No loud music after 10 PM.",
            use_llm_fallback=True,
            llm_fn=lambda s, u: {"clause_type": "maintenance"},
        )
        in CLAUSE_TYPES
    )


def test_extract_text_from_bytes_in_memory():
    txt = "1. Rent is Rs. 10,000 per month.\n2. Deposit is Rs. 30,000."
    assert "Rent is Rs. 10,000" in extract_text_from_bytes(txt.encode("utf-8"), "sample.txt")

    pdf_bytes = _make_pdf_bytes(txt)
    extracted = extract_text_from_bytes(pdf_bytes, "sample.pdf")
    assert "Rent is Rs. 10,000" in extracted
    assert "Deposit is Rs. 30,000" in extracted


def test_api_analyze_five_anonymised_agreements_and_endpoints():
    seen_prompts: list[str] = []

    def mock_explain_llm(sys_p: str, user_p: str):
        seen_prompts.append(user_p)
        if "QUESTION:" in user_p:
            return {
                "answered": True,
                "answer_en": "Section 11 restricts excessive security deposits under the Act.",
                "answer_ta": "",
                "citations": ["tn-tenancy-2017-s11"],
                "confidence": 0.9,
                "refused": False,
                "refusal_reason": "",
            }
        return {
            "clause_text": "mock",
            "clause_type": "other",
            "risk": "green",
            "explanation_en": "Section 11 sets rules on security deposits under the Act.",
            "explanation_ta": "",
            "citations": ["tn-tenancy-2017-s11"],
            "confidence": 0.9,
            "out_of_scope": False,
            "scope_reason": "",
        }

    def mock_verify_llm(sys_p: str, user_p: str):
        return {"sentences": [{"index": 0, "supported": True, "reason": "grounded"}]}

    app = create_app(
        retriever_fn=_fake_retriever,
        llm_fn=mock_explain_llm,
        verify_llm_fn=mock_verify_llm,
        use_llm_clause_fallback=False,
    )
    client = TestClient(app)

    # 1. /health
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.json()["disclaimer"] == DISCLAIMER_EN

    # 2. /analyze across all 5 synthetic anonymised agreements (.txt and in-memory .pdf)
    agreement_files = sorted(FIXTURES_DIR.glob("agreement_*.txt"))
    assert len(agreement_files) == 5

    for idx, ag_path in enumerate(agreement_files):
        raw_bytes = ag_path.read_bytes()
        resp = client.post(
            "/analyze",
            files={"file": (ag_path.name, raw_bytes, "text/plain")},
            data={"language": "en"},
        )
        assert resp.status_code == 200, f"{ag_path.name} failed: {resp.text}"
        body = resp.json()
        assert body["clause_count"] >= 4
        assert len(body["clauses"]) == body["clause_count"]
        assert body["disclaimer"] == DISCLAIMER_EN
        assert body["disclaimer_ta"] == DISCLAIMER_TA
        for c in body["clauses"]:
            assert c["clause_type"] in CLAUSE_TYPES
            assert c["risk"] in ("green", "yellow", "red", "unknown")
            assert c["disclaimer"] == DISCLAIMER_EN

        # Also test PDF upload path on agreement 1
        if idx == 0:
            pdf_bytes = _make_pdf_bytes(ag_path.read_text(encoding="utf-8"))
            ex_resp = client.post(
                "/extract-text",
                files={"file": ("agreement_01.pdf", pdf_bytes, "application/pdf")},
            )
            assert ex_resp.status_code == 200
            assert "[PHONE]" in ex_resp.json()["redacted_text"]
            assert "[EMAIL]" in ex_resp.json()["redacted_text"]
            assert "[ID_NUMBER]" in ex_resp.json()["redacted_text"]

            pdf_resp = client.post(
                "/analyze",
                files={"file": ("agreement_01.pdf", pdf_bytes, "application/pdf")},
                data={"language": "en"},
            )
            assert pdf_resp.status_code == 200
            assert pdf_resp.json()["clause_count"] >= 4

    # Verify NO raw PII from any agreement ever reached the LLM prompts
    joined_prompts = "\n".join(seen_prompts)
    for leaked in ("9876543210", "tenant1@example.com", "1234 5678 9012", "9988-7766-5544", "456789012345"):
        assert leaked not in joined_prompts, f"PII leaked into LLM prompt: {leaked}"

    # 3. /ask (valid + trap refusal)
    ask_ok = client.post(
        "/ask",
        json={"question": "What is the security deposit limit?", "language": "en"},
    )
    assert ask_ok.status_code == 200
    assert ask_ok.json()["refused"] is False
    assert "tn-tenancy-2017-s11" in ask_ok.json()["citations"]
    assert ask_ok.json()["disclaimer"] == DISCLAIMER_EN

    ask_trap = client.post(
        "/ask",
        json={"question": "How do I file a case in the Rent Court?", "language": "en"},
    )
    assert ask_trap.status_code == 200
    assert ask_trap.json()["refused"] is True
    assert ask_trap.json()["citations"] == []

    # 4. /draft-notice (fixed template + PII redaction)
    notice_resp = client.post(
        "/draft-notice",
        json={
            "template_type": "deposit_refund",
            "facts": {
                "date": "2026-12-03",
                "landlord_name": "Mr. Landlord",
                "premises_address": "Flat 2B, Adyar, Chennai",
                "vacate_date": "2026-12-31",
                "deposit_amount": "Rs. 54,000",
                "notes": "Call 9876543210 or email tenant@example.com",
                "tenant_name": "Tenant",
            },
            "language": "en",
            "polish": False,
        },
    )
    assert notice_resp.status_code == 200
    nb = notice_resp.json()
    assert "tn-tenancy-2017-s11" in nb["citations"]
    assert "9876543210" not in nb["draft_en"]
    assert "tenant@example.com" not in nb["draft_en"]
    assert nb["disclaimer"] == DISCLAIMER_EN


def test_markdown_13_clauses_and_retrieval_only_fallback(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    sample_md = """# RESIDENTIAL RENTAL AGREEMENT

This Rental Agreement is made on 1st December 2026 between the following parties.

**LANDLORD DETAILS**
Name: Mr. Arun Kumar
Address: Coimbatore, Tamil Nadu.

**TENANT DETAILS**
Name: Mr. Ravi Kumar
Address: Coimbatore, Tamil Nadu.

### 1. Property Details
The landlord agrees to rent a residential house located in Coimbatore, Tamil Nadu.

### 2. Monthly Rent
The tenant agrees to pay a monthly rent of Rs. 12,000 on or before the 5th day of every month.

### 3. Security Deposit
The tenant shall pay an advance security deposit of Rs. 60,000 before occupying the property.

### 4. Rent Increase
The landlord reserves the right to increase the monthly rent by 25% at any time without prior notice.

### 5. Agreement Duration
The rental agreement shall remain valid for 11 months from 1st December 2026 to 31st October 2027.

### 6. Notice Period
The tenant must provide three months' written notice before vacating the property.

### 7. Maintenance
The tenant shall be responsible for electricity and water bills. Major structural repairs by landlord.

### 8. Landlord Entry
The landlord may enter the rented property at any time without informing the tenant.

### 9. Subletting
The tenant shall not sublet or transfer possession of the property without written consent.

### 10. Eviction
The landlord reserves the right to remove the tenant immediately without following any legal procedure.

### 11. Property Registration
The parties agree that registration of this rental agreement is not necessary under any circumstances.

### 12. Security Deposit Refund
The landlord agrees to refund the remaining security deposit within 30 days after the tenant vacates.

### 13. Dispute Resolution
Any disputes arising from this agreement shall be handled according to applicable laws in Tamil Nadu.

**LANDLORD SIGNATURE:** __________________
"""
    clauses = split_clauses(sample_md, use_llm_fallback=False)
    assert len(clauses) == 13
    assert clauses[0].startswith("1. Property Details")
    assert clauses[-1].startswith("13. Dispute Resolution")

    app = create_app(retriever_fn=_fake_retriever, llm_fn=None)
    client = TestClient(app)

    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["llm_configured"] is False

    resp = client.post("/analyze-text", json={"text": sample_md, "language": "en"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "retrieval_only"
    assert body["clause_count"] == 13
    assert body["clauses"][1]["risk"] == "unknown"
    assert body["clauses"][1]["sources"][0]["id"] == "tn-tenancy-2017-s11"

    ask_resp = client.post(
        "/ask", json={"question": "What is the security deposit limit?", "language": "en"}
    )
    assert ask_resp.status_code == 200
    assert ask_resp.json()["mode"] == "retrieval_only"
    assert ask_resp.json()["sources"][0]["id"] == "tn-tenancy-2017-s11"
