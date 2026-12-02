"""Rule-based V1 scope guard for retrieval (no LLM calls)."""

from __future__ import annotations

import re

# Editable list of (regex_pattern, reason_message) rules for out-of-scope V1 queries.
# V1 covers residential tenancy rights/terms under the TN Tenancy Act 2017, NOT
# court/tribunal procedure, filing lawsuits, appeals, or court fees (ss. 30-39).
OUT_OF_SCOPE_RULES: list[tuple[str, str]] = [
    (
        r"\brent\s+courts?\b",
        "Questions about Rent Court filing or procedure are outside V1 scope (tenancy rights only).",
    ),
    (
        r"\brent\s+tribunals?\b",
        "Questions about Rent Tribunal procedure or appeals are outside V1 scope (tenancy rights only).",
    ),
    (
        r"\bcourt[- ]?fees?\b",
        "Questions about court fees are outside V1 scope (tenancy rights only).",
    ),
    (
        r"\bappeals?\b|\bappellate\b",
        "Questions about appeals and appellate procedure are outside V1 scope (tenancy rights only).",
    ),
    (
        r"\b(?:file|filing|institute|lodge)\s+(?:a\s+)?(?:case|suit|petition|application|execution)\b",
        "Questions about court or tribunal case-filing procedure are outside V1 scope.",
    ),
    (
        r"\b(?:court|tribunal)\s+procedure\b|\bcivil\s+court\b|\bexecution\s+of\s+(?:the\s+)?order\b",
        "Questions about court or tribunal procedure are outside V1 scope.",
    ),
    (
        r"\brent\s+authority\s+(?:procedure|powers?|appeals?)\b",
        "Questions about Rent Authority procedural rules are outside V1 scope.",
    ),
    (
        r"வாடகை\s*நீதிமன்றம்|தீர்ப்பாயம்|மேல்முறையீடு|நீதிமன்றக்?\s*கட்டணம்",
        "Questions about Rent Court, Tribunal, appeals, or court fees are outside V1 scope.",
    ),
]

_COMPILED_RULES = [(re.compile(pat, re.IGNORECASE), msg) for pat, msg in OUT_OF_SCOPE_RULES]


def is_out_of_scope(query: str) -> str:
    """Return a non-empty reason string if query is out of V1 scope, else ''."""
    if not query or not query.strip():
        return ""
    for pattern, reason in _COMPILED_RULES:
        if pattern.search(query):
            return reason
    return ""
