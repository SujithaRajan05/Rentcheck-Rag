"""Assign one of the SPEC Section 6 clause types using keyword rules + optional LLM fallback."""

from __future__ import annotations

import re

from app.analysis.llm import LLMCallable, call_llm_json


CLAUSE_TYPES: tuple[str, ...] = (
    "rent_amount",
    "security_deposit",
    "lock_in",
    "notice_period",
    "eviction",
    "rent_increase",
    "repairs",
    "maintenance",
    "subletting",
    "other",
)

# Ordered specifically so multi-concept phrases match the most specific clause type first
# (e.g. "security deposit equal to 10 months rent" -> security_deposit, not rent_amount).
_KEYWORD_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "security_deposit",
        re.compile(
            r"\b(?:security\s+deposit|refundable\s+deposit|advance\s+deposit|caution\s+deposit|deposit\s+refund)\b"
            r"|பாதுகாப்பு\s*வைப்பு|வைப்புத்\s*தொகை|முன்பணம்",
            re.IGNORECASE,
        ),
    ),
    (
        "lock_in",
        re.compile(
            r"\b(?:lock[- ]?in|minimum\s+(?:stay|tenancy|period)|cannot\s+vacate\s+before)\b"
            r"|உறுதிப்படுத்தப்பட்ட\s*(?:குடியிருப்பு\s*)?காலம்|குறைந்தபட்ச\s*காலம்",
            re.IGNORECASE,
        ),
    ),
    (
        "rent_increase",
        re.compile(
            r"\b(?:rent\s+increase|increase\s+(?:in|of)\s+(?:the\s+)?rent|escalation|enhance(?:ment)?\s+of\s+rent|revision\s+of\s+rent|annual\s+increment)\b"
            r"|வாடகை\s*உயர்வு|வாடகை\s*அதிகரிப்பு",
            re.IGNORECASE,
        ),
    ),
    (
        "subletting",
        re.compile(
            r"\b(?:sub[- ]?let(?:ting)?|sub[- ]?tenan(?:t|cy)|assign(?:ing)?\s+(?:the\s+)?(?:lease|tenancy|premises)|part\s+with\s+possession)\b"
            r"|உள்வாடகை|துணைக்?\s*குத்தகை",
            re.IGNORECASE,
        ),
    ),
    (
        "eviction",
        re.compile(
            r"\b(?:evict(?:ion)?|repossess(?:ion)?|recovery\s+of\s+possession|forfeit|summary\s+ejectment|vacate\s+immediately\s+upon\s+default)\b"
            r"|வெளியேற்ற|காலி\s*செய்ய",
            re.IGNORECASE,
        ),
    ),
    (
        "notice_period",
        re.compile(
            r"\b(?:notice\s+period|prior\s+(?:written\s+)?notice|months?\s+notice|days?\s+notice|terminat(?:e|ion)\s+by\s+giving|give\s+up\s+possession)\b"
            r"|அறிவிப்புக்?\s*காலம்|முன்னறிவிப்பு",
            re.IGNORECASE,
        ),
    ),
    (
        "repairs",
        re.compile(
            r"\b(?:repairs?|structural\s+(?:defect|damage)|whitewashing|painting|plumbing|leakage|wear\s+and\s+tear|uninhabitable)\b"
            r"|பழுதுபார்ப்பு|பழுது\s*நீக்க",
            re.IGNORECASE,
        ),
    ),
    (
        "maintenance",
        re.compile(
            r"\b(?:maintenance|society\s+charges?|common\s+(?:area|facilities)|electricity|water\s+charges?|utility\s+bills?|essential\s+services?)\b"
            r"|பராமரிப்பு|தண்ணீர்|மின்சாரம்|அத்தியாவசிய\s*சேவை",
            re.IGNORECASE,
        ),
    ),
    (
        "rent_amount",
        re.compile(
            r"\b(?:monthly\s+rent|rent\s+payable|pay\s+(?:a\s+)?rent\s+of|rent\s+shall\s+be|due\s+on\s+or\s+before)\b"
            r"|மாதாந்திர\s*வாடகை|வாடகைத்?\s*தொகை",
            re.IGNORECASE,
        ),
    ),
]


def label_clause(
    clause_text: str,
    *,
    llm_fn: LLMCallable | None = None,
    use_llm_fallback: bool = False,
) -> str:
    """Assign a SPEC clause_type using ordered keyword rules, with optional LLM fallback."""
    text = (clause_text or "").strip()
    if not text:
        return "other"

    for ctype, pattern in _KEYWORD_RULES:
        if pattern.search(text):
            return ctype

    if use_llm_fallback:
        try:
            resp = call_llm_json(
                "Classify the rent agreement clause into exactly one allowed clause_type. Return JSON only.",
                (
                    f"Allowed types: {', '.join(CLAUSE_TYPES)}\n"
                    "Return ONLY JSON: {\"clause_type\": \"<one_of_allowed_types>\"}\n\n"
                    f"CLAUSE:\n{text}"
                ),
                llm_fn=llm_fn,
            )
            candidate = str(resp.get("clause_type", "other")).strip().lower()
            if candidate in CLAUSE_TYPES:
                return candidate
        except Exception:
            pass

    return "other"
