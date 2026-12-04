"""Fixed statutory notice templates (LLM only fills/polishes user-provided facts)."""

from __future__ import annotations

from typing import Any

from app.analysis.llm import LLMCallable, call_llm_json
from app.analysis.verify import DISCLAIMER_EN, DISCLAIMER_TA
from app.privacy.redact import redact_text


FIXED_NOTICE_TEMPLATES: dict[str, dict[str, Any]] = {
    "repair_request": {
        "subject": "Written Request for Necessary Repairs (Section 15)",
        "subject_ta": "அத்தியாவசிய பழுதுபார்ப்புக்கான எழுத்துப்பூர்வ கோரிக்கை (பிரிவு 15)",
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
        "body_ta": (
            "தேதி: {date}\n"
            "பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)\n"
            "இடம்: {premises_address}\n\n"
            "பொருள்: தேவையான பழுதுபார்ப்பு பணிகளை மேற்கொள்ளக் கோருதல் (பிரிவு 15)\n\n"
            "மதிப்பிற்குரிய {landlord_name},\n\n"
            "{agreement_date} தேதியிட்ட வாடகை ஒப்பந்தத்தின் கீழ் {premises_address} முகவரியில் குடியிருக்கும் "
            "குத்தகைதாரர் நான். நமது வாடகை ஒப்பந்தம் மற்றும் தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் "
            "மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017-ன் பிரிவு 15-ன்படி கீழ்க்காணும் பழுதுபார்ப்புப் பணியை "
            "மேற்கொள்ளக் கேட்டுக்கொள்கிறேன்:\n"
            "- பழுது விவரம்: {issue_details}\n\n"
            "இந்த எழுத்துப்பூர்வ அறிவிப்பு கிடைத்த {requested_days} நாட்களுக்குள் தேவையான பழுதுபார்ப்புப் பணிகளை "
            "செய்து தருமாறு கேட்டுக்கொள்கிறேன்.\n\n"
            "இப்படிக்கு,\n{tenant_name}"
        ),
    },
    "deposit_refund": {
        "subject": "Request for Refund of Security Deposit on Handing Over Possession (Section 11)",
        "subject_ta": "வீட்டை ஒப்படைக்கும் போது பாதுகாப்பு வைப்புத் தொகையைத் திரும்பக் கோருதல் (பிரிவு 11)",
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
        "body_ta": (
            "தேதி: {date}\n"
            "பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)\n"
            "இடம்: {premises_address}\n\n"
            "பொருள்: பாதுகாப்பு வைப்புத் தொகையைத் திரும்பத் தரக் கோருதல் (பிரிவு 11)\n\n"
            "மதிப்பிற்குரிய {landlord_name},\n\n"
            "{premises_address} முகவரியில் உள்ள குடியிருப்பை {vacate_date} அன்று காலி செய்து கைவசம் ஒப்படைக்கிறேன். "
            "தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017 "
            "(தமிழ்நாடு சட்டம் 39 / 2018 மூலம் திருத்தப்பட்டவாறு) பிரிவு 11-ன் கீழ், சரிபார்க்கப்பட்ட நிலுவைத் "
            "தொகை ஏதேனும் இருப்பின் அதைக் கழித்த பிறகு, பாதுகாப்பு வைப்புத் தொகையான {deposit_amount}-ஐத் "
            "திரும்ப வழங்கக் கேட்டுக்கொள்கிறேன்.\n\n"
            "குறிப்புகள்: {notes}\n\n"
            "இப்படிக்கு,\n{tenant_name}"
        ),
    },
    "vacate_notice": {
        "subject": "Written Notice of Giving Up Possession (Section 29)",
        "subject_ta": "குடியிருப்பைக் காலி செய்வதற்கான எழுத்துப்பூர்வ அறிவிப்பு (பிரிவு 29)",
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
        "body_ta": (
            "தேதி: {date}\n"
            "பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)\n"
            "இடம்: {premises_address}\n\n"
            "பொருள்: குடியிருப்பைக் காலி செய்து ஒப்படைப்பதற்கான அறிவிப்பு (பிரிவு 29)\n\n"
            "மதிப்பிற்குரிய {landlord_name},\n\n"
            "நமது வாடகை ஒப்பந்தம் மற்றும் தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் "
            "ஒழுங்குமுறைச் சட்டம், 2017-ன் பிரிவு 29-ன்படி, {premises_address} முகவரியில் உள்ள குடியிருப்பை "
            "{vacate_date} அன்று காலி செய்து கைவசம் ஒப்படைக்க உள்ளேன் என்பதை இந்த எழுத்துப்பூர்வ அறிவிப்பு "
            "மூலம் தெரிவிக்கிறேன்.\n\n"
            "கூடுதல் குறிப்புகள்: {notes}\n\n"
            "இப்படிக்கு,\n{tenant_name}"
        ),
    },
    "rent_receipt_request": {
        "subject": "Request for Written Receipt for Rent Paid (Section 13)",
        "subject_ta": "செலுத்திய வாடகைக்கான எழுத்துப்பூர்வ ரசீது கோரிக்கை (பிரிவு 13)",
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
        "body_ta": (
            "தேதி: {date}\n"
            "பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)\n"
            "இடம்: {premises_address}\n\n"
            "பொருள்: வாடகை செலுத்தியதற்கான எழுத்துப்பூர்வ ரசீது வழங்கக் கோருதல் (பிரிவு 13)\n\n"
            "மதிப்பிற்குரிய {landlord_name},\n\n"
            "{rent_period} காலத்திற்குரிய வாடகைத் தொகையான {rent_amount}-ஐ {payment_mode} வழியாகச் செலுத்தியுள்ளேன். "
            "தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017 "
            "(சட்டம் 39 / 2018 மூலம் திருத்தப்பட்டவாறு) பிரிவு 13-ன் கீழ், இத்தொகை பெற்றதற்கான கையொப்பமிட்ட "
            "எழுத்துப்பூர்வ ரசீதை வழங்குமாறு கேட்டுக்கொள்கிறேன்.\n\n"
            "இப்படிக்கு,\n{tenant_name}"
        ),
    },
    "essential_service_restoration": {
        "subject": "Request to Restore Essential Supply or Service (Section 20)",
        "subject_ta": "அத்தியாவசிய விநியோகம் அல்லது சேவையை மீட்டமைக்கக் கோருதல் (பிரிவு 20)",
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
        "body_ta": (
            "தேதி: {date}\n"
            "பெறுநர்: {landlord_name} (வீட்டு உரிமையாளர்)\n"
            "இடம்: {premises_address}\n\n"
            "பொருள்: அத்தியாவசிய விநியோகம் அல்லது சேவையை உடனடியாக மீட்டமைக்கக் கோருதல் (பிரிவு 20)\n\n"
            "மதிப்பிற்குரிய {landlord_name},\n\n"
            "{premises_address} முகவரியில் உள்ள குடியிருப்பிற்கான கீழ்க்காணும் அத்தியாவசிய விநியோகம் அல்லது சேவை "
            "நிறுத்தப்பட்டுள்ளது: {service_details}. தமிழ்நாடு நிலக்கிழார் மற்றும் குத்தகைதாரர் உரிமைகள் மற்றும் "
            "பொறுப்புகள் ஒழுங்குமுறைச் சட்டம், 2017-ன் பிரிவு 20-ன் கீழ், நியாயமான மற்றும் போதுமான காரணமின்றி "
            "அத்தியாவசிய சேவைகள் துண்டிக்கப்படவோ நிறுத்தப்படவோ கூடாது. எனவே இச்சேவையை உடனடியாக மீட்டமைக்குமாறு "
            "கேட்டுக்கொள்கிறேன்.\n\n"
            "இப்படிக்கு,\n{tenant_name}"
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
    """Render a fixed notice template (EN and deterministic TA) using redacted user facts."""
    if template_type not in FIXED_NOTICE_TEMPLATES:
        raise ValueError(f"Unknown notice template_type: {template_type!r}")

    spec = FIXED_NOTICE_TEMPLATES[template_type]
    clean_facts = _SafeFactDict(
        {str(k): redact_text(str(v)) for k, v in (facts or {}).items()}
    )
    draft_en = spec["body"].format_map(clean_facts)
    subject_ta = spec.get("subject_ta", "") if language in ("ta", "both") else ""
    draft_ta = (
        spec["body_ta"].format_map(clean_facts)
        if language in ("ta", "both") and spec.get("body_ta")
        else ""
    )

    if polish:
        try:
            resp = call_llm_json(
                "Polish the fixed legal notice template below using ONLY the provided facts. "
                "Do not invent legal sections, dates, or amounts. Return JSON only.",
                (
                    f"LANGUAGE: {language}\n"
                    "Return ONLY JSON: {\"draft_en\": \"...\", \"draft_ta\": \"...\"}\n\n"
                    f"ENGLISH TEMPLATE DRAFT:\n{draft_en}\n\n"
                    f"TAMIL TEMPLATE DRAFT:\n{draft_ta}"
                ),
                llm_fn=llm_fn,
            )
            if resp.get("draft_en"):
                draft_en = str(resp["draft_en"]).strip()
            if resp.get("draft_ta") and language in ("ta", "both"):
                draft_ta = str(resp["draft_ta"]).strip()
        except Exception:
            pass

    return {
        "template_type": template_type,
        "subject": spec["subject"],
        "subject_ta": subject_ta,
        "draft_en": draft_en,
        "draft_ta": draft_ta,
        "citations": list(spec["citations"]),
        "disclaimer": DISCLAIMER_EN,
        "disclaimer_ta": DISCLAIMER_TA,
    }
