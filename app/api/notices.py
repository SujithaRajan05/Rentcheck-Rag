"""Fixed statutory notice templates (LLM only fills/polishes user-provided facts)."""

from __future__ import annotations

from typing import Any

from app.analysis.llm import LLMCallable, call_llm_json
from app.analysis.verify import DISCLAIMER_EN, DISCLAIMER_TA
from app.privacy.redact import redact_text


FIXED_NOTICE_TEMPLATES: dict[str, dict[str, Any]] = {
    "repair_request": {
        "subject": "Written Request for Necessary Repairs (Section 15)",
        "citations": ["tn-tenancy-2017-s15", "tn-tenancy-2018-a39-s13", "tn-tenancy-2022-a19-s4"],
        "body": (
            "Date: {date}\n"
            "To: {landlord_name}\n"
            "Premises: {premises_address}\n\n"
            "Subject: Request to carry out required repairs\n\n"
            "Dear {landlord_name},\n\n"
            "I am the tenant residing at {premises_address} under our tenancy agreement dated {agreement_date}. "
            "The following repair issue requires your attention as per our tenancy agreement and Section 15 of the "
            "Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017:\n"
            "- Issue details: {issue_details}\n\n"
            "Kindly arrange for the required repairs within {requested_days} days of this written notice.\n\n"
            "Sincerely,\n{tenant_name}"
        ),
    },
    "deposit_refund": {
        "subject": "Request for Refund of Security Deposit on Handing Over Possession (Section 11)",
        "citations": ["tn-tenancy-2017-s11", "tn-tenancy-2018-a39-s9"],
        "body": (
            "Date: {date}\n"
            "To: {landlord_name}\n"
            "Premises: {premises_address}\n\n"
            "Subject: Refund of security deposit\n\n"
            "Dear {landlord_name},\n\n"
            "I am vacating and handing over vacant possession of {premises_address} on {vacate_date}. "
            "Please refund the security deposit amount of {deposit_amount}, after making due deduction of any "
            "verified liability, as referenced under Section 11 of the Tamil Nadu Regulation of Rights and "
            "Responsibilities of Landlords and Tenants Act, 2017 (as amended by Tamil Nadu Act 39 of 2018).\n\n"
            "Details / notes: {notes}\n\n"
            "Sincerely,\n{tenant_name}"
        ),
    },
    "vacate_notice": {
        "subject": "Written Notice of Giving Up Possession (Section 29)",
        "citations": ["tn-tenancy-2017-s29"],
        "body": (
            "Date: {date}\n"
            "To: {landlord_name}\n"
            "Premises: {premises_address}\n\n"
            "Subject: Notice of intention to vacate premises\n\n"
            "Dear {landlord_name},\n\n"
            "Please treat this as written notice that I intend to give up possession of the premises at "
            "{premises_address} on {vacate_date}, in accordance with our tenancy agreement and Section 29 of the "
            "Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017.\n\n"
            "Additional notes: {notes}\n\n"
            "Sincerely,\n{tenant_name}"
        ),
    },
    "rent_receipt_request": {
        "subject": "Request for Written Receipt for Rent Paid (Section 13)",
        "citations": ["tn-tenancy-2017-s13", "tn-tenancy-2018-a39-s11"],
        "body": (
            "Date: {date}\n"
            "To: {landlord_name}\n"
            "Premises: {premises_address}\n\n"
            "Subject: Request for written rent receipt\n\n"
            "Dear {landlord_name},\n\n"
            "I have paid rent of {rent_amount} for the period {rent_period} via {payment_mode}. "
            "Under Section 13 of the Tamil Nadu Regulation of Rights and Responsibilities of Landlords and "
            "Tenants Act, 2017 (as amended by Act 39 of 2018), kindly provide a written signed receipt "
            "acknowledging this payment.\n\n"
            "Sincerely,\n{tenant_name}"
        ),
    },
    "essential_service_restoration": {
        "subject": "Request to Restore Essential Supply or Service (Section 20)",
        "citations": ["tn-tenancy-2017-s20", "tn-tenancy-2018-a39-s14"],
        "body": (
            "Date: {date}\n"
            "To: {landlord_name}\n"
            "Premises: {premises_address}\n\n"
            "Subject: Restoration of essential supply or service\n\n"
            "Dear {landlord_name},\n\n"
            "The following essential supply or service to {premises_address} has been interrupted or withheld: "
            "{service_details}. Under Section 20 of the Tamil Nadu Regulation of Rights and Responsibilities of "
            "Landlords and Tenants Act, 2017, essential services may not be cut off or withheld without just and "
            "sufficient cause. Kindly restore the service immediately.\n\n"
            "Sincerely,\n{tenant_name}"
        ),
    },
}


class _SafeFactDict(dict):
    def __missing__(self, key: str) -> str:
        return f"[{key}]"


def draft_notice_from_template(
    template_type: str,
    facts: dict[str, str],
    *,
    language: str = "en",
    polish: bool = False,
    llm_fn: LLMCallable | None = None,
) -> dict[str, Any]:
    """Render a fixed notice template using redacted user facts (optional LLM polish)."""
    if template_type not in FIXED_NOTICE_TEMPLATES:
        raise ValueError(f"Unknown notice template_type: {template_type!r}")

    spec = FIXED_NOTICE_TEMPLATES[template_type]
    clean_facts = _SafeFactDict(
        {str(k): redact_text(str(v)) for k, v in (facts or {}).items()}
    )
    draft_en = spec["body"].format_map(clean_facts)
    draft_ta = ""

    if polish or language in ("ta", "both"):
        try:
            resp = call_llm_json(
                "Polish the fixed legal notice template below using ONLY the provided facts. "
                "Do not invent legal sections, dates, or amounts. Return JSON only.",
                (
                    f"LANGUAGE: {language}\n"
                    "Return ONLY JSON: {\"draft_en\": \"...\", \"draft_ta\": \"...\"}\n\n"
                    f"TEMPLATE DRAFT:\n{draft_en}"
                ),
                llm_fn=llm_fn,
            )
            if resp.get("draft_en"):
                draft_en = str(resp["draft_en"]).strip()
            if resp.get("draft_ta"):
                draft_ta = str(resp["draft_ta"]).strip()
        except Exception:
            pass

    return {
        "template_type": template_type,
        "subject": spec["subject"],
        "draft_en": draft_en,
        "draft_ta": draft_ta,
        "citations": list(spec["citations"]),
        "disclaimer": DISCLAIMER_EN,
        "disclaimer_ta": DISCLAIMER_TA,
    }
