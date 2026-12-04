"""Split rent agreement text into individual clauses."""

from __future__ import annotations

import re
from typing import Any

from app.analysis.llm import LLMCallable, call_llm_json


# Numbered clauses like "1.", "12.", "(1)", "1)", "Clause 1:", "Article 2."
_NUMBERED_START_RE = re.compile(
    r"^\s*(?:(?:Clause|Article|Section|Para)\s+\d+[\.:)]?|\(?\d{1,2}\)|\d{1,2}\.(?!\d)|\d{1,2}\))\s+\S",
    re.IGNORECASE,
)

# Standalone or colon-terminated section headings like "SECURITY DEPOSIT:" or "LOCK-IN PERIOD"
_HEADING_START_RE = re.compile(
    r"^\s*(?:RENT|MONTHLY\s+RENT|SECURITY\s+DEPOSIT|ADVANCE|LOCK[- ]?IN(?:\s+PERIOD)?|"
    r"NOTICE(?:\s+PERIOD)?|TERMINATION|EVICTION|RENT\s+INCREASE|ESCALATION|"
    r"REPAIRS?(?:\s+AND\s+MAINTENANCE)?|MAINTENANCE|SUB[- ]?LETTING|ENTRY|INSPECTION|"
    r"UTILITIES|ESSENTIAL\s+SERVICES|USE\s+OF\s+PREMISES|DURATION|TERM\s+OF\s+TENANCY)"
    r"\s*(?::|-|—|$)",
    re.IGNORECASE,
)

_BOILERPLATE_END_RE = re.compile(
    r"^\s*(?:IN\s+WITNESS\s+WHEREOF|WITNESSES?:|WITNESS\s+\d+\s*:|LANDLORD\s+SIGNATURE|TENANT\s+SIGNATURE|END\s+OF\s+AGREEMENT)\b",
    re.IGNORECASE,
)

_PREAMBLE_SKIP_RE = re.compile(
    r"^(?:#|SYNTHETIC|RENTAL?\s+AGREEMENT|LEASE\s+AGREEMENT|THIS\s+(?:RENTAL?\s+)?AGREEMENT|"
    r"(?:LANDLORD|TENANT)\s+DETAILS|NAME\s*:|ADDRESS\s*:)",
    re.IGNORECASE,
)


def _strip_markdown_prefix(line: str) -> str:
    """Remove leading Markdown headings/bold markers so numbered clauses and headings match."""
    cleaned = re.sub(r"^\s*#{1,6}\s*", "", line)
    cleaned = cleaned.replace("**", "").replace("__", "").strip()
    return cleaned


def _split_by_rules(text: str) -> list[str]:
    """Split structured agreement text by clause numbering or headings."""
    lines = [ln.rstrip() for ln in text.splitlines()]
    clauses: list[list[str]] = []
    current: list[str] = []

    for raw in lines:
        ln = raw.strip()
        if not ln:
            continue
        clean_ln = _strip_markdown_prefix(ln)
        if not clean_ln:
            continue
        if _BOILERPLATE_END_RE.match(clean_ln):
            if current:
                clauses.append(current)
                current = []
            break
        if _NUMBERED_START_RE.match(clean_ln) or _HEADING_START_RE.match(clean_ln):
            if current:
                clauses.append(current)
            current = [clean_ln]
        elif current:
            current.append(clean_ln)
        else:
            # Preamble lines before clause 1: skip title/party headers, keep substantive prose
            if not _PREAMBLE_SKIP_RE.match(ln) and not _PREAMBLE_SKIP_RE.match(clean_ln):
                current = [clean_ln]

    if current:
        clauses.append(current)

    return [" ".join(grp).strip() for grp in clauses if len(" ".join(grp).strip()) >= 15]


def split_clauses(
    text: str,
    *,
    llm_fn: LLMCallable | None = None,
    use_llm_fallback: bool = True,
) -> list[str]:
    """Split an agreement into clauses using numbering/headings, with LLM fallback for messy text."""
    clean = (text or "").strip()
    if not clean:
        return []

    ruled = _split_by_rules(clean)
    if len(ruled) >= 2:
        return ruled

    # If rule splitting returned <= 1 chunk for messy/unnumbered prose, fall back to LLM
    if use_llm_fallback and len(clean) > 250:
        try:
            resp = call_llm_json(
                "Split the following residential rent agreement into individual clauses. Return JSON only.",
                (
                    "Return ONLY JSON: {\"clauses\": [\"clause 1\", \"clause 2\", ...]}.\n"
                    "Keep original wording (already redacted). Do not invent text.\n\n"
                    f"AGREEMENT:\n{clean}"
                ),
                llm_fn=llm_fn,
            )
            llm_clauses = [
                str(c).strip()
                for c in resp.get("clauses", [])
                if str(c).strip() and len(str(c).strip()) >= 10
            ]
            if llm_clauses:
                return llm_clauses
        except Exception:
            pass

    if ruled:
        return ruled

    # Last-resort paragraph split
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n+", clean)]
    return [p for p in paras if len(p) >= 15]
