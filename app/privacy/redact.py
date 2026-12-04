"""PII redaction before sending user agreement or question text to an LLM API."""

from __future__ import annotations

import re
from dataclasses import dataclass


EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)

# 12-digit ID numbers (e.g., Aadhaar: 1234 5678 9012, 1234-5678-9012, or 123456789012)
# Avoid matching comma-separated rupee amounts (e.g. Rs. 1,00,000) or longer numbers.
ID_12_RE = re.compile(
    r"(?<!\d)(?<!,)\d{4}(?:[\s-]\d{4}){2}(?!\d)|(?<!\d)\d{12}(?!\d)"
)

# Indian mobile (+91 / 0 / bare 10-digit starting 6-9) and STD landline numbers
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"
    r"|(?<!\d)0\d{2,4}[\s-]\d{6,8}(?!\d)"
)


@dataclass
class RedactionResult:
    redacted_text: str
    counts: dict[str, int]


def redact_pii(text: str) -> RedactionResult:
    """Replace emails, 12-digit IDs, and phone numbers with placeholders."""
    if not text:
        return RedactionResult(redacted_text="", counts={"email": 0, "id_12": 0, "phone": 0})

    out, n_email = EMAIL_RE.subn("[EMAIL]", text)
    # Run 12-digit ID before 10-digit phone so 12-digit numbers aren't partially eaten
    out, n_id = ID_12_RE.subn("[ID_NUMBER]", out)
    out, n_phone = PHONE_RE.subn("[PHONE]", out)

    return RedactionResult(
        redacted_text=out,
        counts={"email": n_email, "id_12": n_id, "phone": n_phone},
    )


def redact_text(text: str) -> str:
    """Convenience wrapper returning only the redacted string."""
    return redact_pii(text).redacted_text
