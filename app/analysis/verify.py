"""Safety and citation verification layer (SPEC.md Section 9 + Phase 1c rules)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from app.analysis.llm import LLMCallable, call_llm_json
from app.ingest.build_index import PROJECT_ROOT, load_jsonl
from app.retrieval.scope import is_out_of_scope


DISCLAIMER_EN = (
    "Disclaimer: RentCheck provides general legal information based on statutory text, "
    "not legal advice. Consult a qualified lawyer or your District Legal Services Authority "
    "for advice on your situation."
)
DISCLAIMER_TA = (
    "பொறுப்புத் துறப்பு: RentCheck சட்ட உரையின் அடிப்படையில் பொதுவான சட்டத் தகவலை மட்டுமே "
    "வழங்குகிறது; இது சட்ட ஆலோசனை அல்ல. உங்கள் சூழ்நிலைக்குத் தகுதியான வழக்கறிஞர் அல்லது "
    "மாவட்ட சட்டப் பணிகள் ஆணையத்தை அணுகவும்."
)

LEGAL_AID_NEXT_STEP = (
    "Please consult a qualified lawyer or contact your District Legal Services Authority (DLSA) / "
    "Tamil Nadu State Legal Services Authority (TNSLSA) at toll-free helpline 15100 (NALSA) or "
    "1800-4252-441 (TNSLSA, https://www.tnlegalservices.tn.gov.in)."
)
LEGAL_AID_NEXT_STEP_TA = (
    "தயவுசெய்து தகுதியான வழக்கறிஞர் அல்லது மாவட்ட சட்டப் பணிகள் ஆணையம் (DLSA) / "
    "தமிழ்நாடு மாநில சட்டப் பணிகள் ஆணையத்தை (TNSLSA) இலவச உதவி எண் 15100 (NALSA) அல்லது "
    "1800-4252-441 (TNSLSA, https://www.tnlegalservices.tn.gov.in) மூலம் அணுகவும்."
)

# Editable out-of-scope domain rules (criminal, property title, commercial/industrial leases, other laws)
OUT_OF_SCOPE_DOMAIN_RULES: list[tuple[str, str]] = [
    (
        r"\b(?:fir|police\s+complaint|arrest|bail|theft|assault|criminal\s+case|indian\s+penal\s+code|bharatiya\s+nyaya)\b"
        r"|குற்ற\s*வழக்கு|காவல்\s*நிலையம்|எஃப்ஐஆர்|பிணை",
        "Criminal matters are outside RentCheck V1 scope (Tamil Nadu residential tenancy only).",
    ),
    (
        r"\b(?:title\s+deed|sale\s+deed|ownership\s+dispute|partition\s+suit|ancestral\s+property|mortgage\s+deed|property\s+title)\b"
        r"|சொத்து\s*உரிமை|விற்பனை\s*பத்திரம்|பாகப்பிரிவினை|அடமானப்?\s*பத்திரம்",
        "Property title, sale, mortgage, or ownership disputes are outside RentCheck V1 scope.",
    ),
    (
        r"\b(?:commercial\s+lease|commercial\s+premises|industrial\s+use|factory\s+lease|warehouse|godown|shop\s+lease|agricultural\s+land)\b"
        r"|வணிக\s*வாடகை|கடை\s*வாடகை|தொழிற்சாலை|விவசாய\s*நிலம்",
        "Commercial, industrial, or agricultural leases are outside RentCheck V1 scope (residential agreements only).",
    ),
    (
        r"\b(?:maharashtra|karnataka|kerala|delhi|mumbai|bengaluru|bangalore|labour\s+law|consumer\s+court|employment\s+contract)\b"
        r"|தொழிலாளர்\s*சட்டம்|நுகர்வோர்\s*நீதிமன்றம்",
        "Laws outside Tamil Nadu residential tenancy (other states, labour law, or consumer law) are outside V1 scope.",
    ),
]
_COMPILED_DOMAIN_RULES = [
    (re.compile(pat, re.IGNORECASE), msg) for pat, msg in OUT_OF_SCOPE_DOMAIN_RULES
]

_VERIFY_PROMPT_PATH = PROJECT_ROOT / "app" / "prompts" / "verify.txt"


def check_scope(text: str) -> str:
    """Return a non-empty refusal reason if text is outside V1 residential tenancy scope."""
    proc_reason = is_out_of_scope(text)
    if proc_reason:
        return proc_reason
    for pattern, reason in _COMPILED_DOMAIN_RULES:
        if pattern.search(text or ""):
            return reason
    return ""


def load_verified_status_map(
    sections_path: Path | str | None = None,
    amendments_path: Path | str | None = None,
) -> dict[str, bool]:
    """Load id -> human_verified boolean map from sections.jsonl and amendments.jsonl."""
    load_dotenv()
    sec_p = Path(
        sections_path or os.getenv("SECTIONS_PATH", "data/processed/sections.jsonl")
    )
    amd_p = Path(
        amendments_path or os.getenv("AMENDMENTS_PATH", "data/processed/amendments.jsonl")
    )
    if not sec_p.is_absolute():
        sec_p = PROJECT_ROOT / sec_p
    if not amd_p.is_absolute():
        amd_p = PROJECT_ROOT / amd_p

    status_map: dict[str, bool] = {}
    for p in (sec_p, amd_p):
        if p.exists():
            for rec in load_jsonl(p):
                status_map[rec["id"]] = bool(rec.get("human_verified", False))
    return status_map


def split_sentences(text: str) -> list[str]:
    """Split explanation prose into non-empty sentences."""
    if not text or not text.strip():
        return []
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def build_refusal_message(reason: str) -> str:
    """Build a safe refusal message that explains why and gives legal-aid next steps."""
    clean_reason = reason.strip().rstrip(".")
    return f"I cannot answer this reliably from the retrieved Tamil Nadu tenancy law: {clean_reason}. {LEGAL_AID_NEXT_STEP}"


def build_refusal_message_ta(reason: str) -> str:
    """Build a safe Tamil refusal message with legal-aid next steps."""
    clean_reason = reason.strip().rstrip(".")
    return (
        "கிடைக்கப்பெற்ற தமிழ்நாடு குடியிருப்பு வாடகைச் சட்ட உரையின் அடிப்படையில் "
        f"இதற்கு உறுதியான பதிலளிக்க முடியவில்லை ({clean_reason}). {LEGAL_AID_NEXT_STEP_TA}"
    )


def _run_support_check(
    text: str,
    citations: list[str],
    retrieved_map: dict[str, dict[str, Any]],
    *,
    verify_llm_fn: LLMCallable | None = None,
) -> tuple[str, list[str]]:
    """Run LLM support check sentence by sentence; remove unsupported sentences."""
    sentences = split_sentences(text)
    if not sentences or not citations:
        return "", sentences

    cited_blocks = []
    for cid in citations:
        item = retrieved_map.get(cid, {})
        cited_blocks.append(f"[{cid}]\n{item.get('text', '')}")
    cited_sources = "\n\n".join(cited_blocks)
    numbered = "\n".join(f"[{idx}] {sent}" for idx, sent in enumerate(sentences))

    template = _VERIFY_PROMPT_PATH.read_text(encoding="utf-8")
    user_prompt = (
        template.replace("{cited_sources}", cited_sources)
        .replace("{sentences}", numbered)
    )
    system_prompt = "You are a strict citation-support verifier. Return JSON only."

    resp = call_llm_json(system_prompt, user_prompt, llm_fn=verify_llm_fn)
    verdicts = {
        int(entry["index"]): bool(entry.get("supported", False))
        for entry in resp.get("sentences", [])
        if "index" in entry
    }

    kept: list[str] = []
    removed: list[str] = []
    for idx, sent in enumerate(sentences):
        if verdicts.get(idx, False):
            kept.append(sent)
        else:
            removed.append(sent)

    return " ".join(kept), removed


def verify_result(
    candidate: dict[str, Any],
    retrieved_items: list[dict[str, Any]],
    *,
    query_or_clause: str,
    language: str = "en",
    score_threshold: float | None = None,
    verified_map: dict[str, bool] | None = None,
    verify_llm_fn: LLMCallable | None = None,
    run_llm_support_check: bool = True,
) -> dict[str, Any]:
    """Run SPEC Section 9 safety checks in strict order on a clause or Q&A result.

    Order:
    1. Citation check (plain code): every id in citations must exist in retrieved_items
       (sections or amendments). If not, block.
    2. Red needs proof: red requires >=1 valid citation AND all cited records must have
       human_verified == True; otherwise downgrade to yellow + "check with a lawyer".
    3. Score threshold: if best retrieval score < threshold, return unknown and refuse.
    4. Support check (LLM): verify each sentence against cited texts; remove unsupported.
    5. Scope check: refuse non-residential-tenancy or out-of-scope procedure queries.
    """
    load_dotenv()
    threshold = (
        float(score_threshold)
        if score_threshold is not None
        else float(os.getenv("SCORE_THRESHOLD", "0.25"))
    )

    out = dict(candidate)
    is_clause = "clause_text" in out
    text_key = "explanation_en" if is_clause else "answer_en"
    ta_key = "explanation_ta" if is_clause else "answer_ta"
    want_ta = language in ("ta", "both")
    out.setdefault("citations", [])
    out.setdefault(text_key, "")
    out.setdefault(ta_key, "")
    out.setdefault("disclaimer", DISCLAIMER_EN)
    out.setdefault("disclaimer_ta", DISCLAIMER_TA)
    out.setdefault("refused", False)
    out.setdefault("blocked", False)
    out.setdefault("refusal_reason", "")
    out.setdefault("removed_unsupported_sentences", [])
    if is_clause:
        out.setdefault("risk", "unknown")

    def _apply_refusal(reason: str, *, blocked: bool = False) -> dict[str, Any]:
        if blocked:
            out["blocked"] = True
        out["refused"] = True
        out["refusal_reason"] = reason
        out["citations"] = []
        if is_clause:
            out["risk"] = "unknown"
        else:
            out["answered"] = False
        out[text_key] = build_refusal_message(reason)
        if want_ta:
            out[ta_key] = build_refusal_message_ta(reason)
        return out

    retrieved_map = {item["id"]: item for item in retrieved_items}
    raw_citations = [str(c).strip() for c in out.get("citations", []) if str(c).strip()]

    # --- 1. Citation check (plain code) ---
    invalid_citations = [cid for cid in raw_citations if cid not in retrieved_map]
    if invalid_citations:
        reason = f"Citation check blocked unretrieved citation id(s): {invalid_citations}"
        return _apply_refusal(reason, blocked=True)

    valid_citations = list(dict.fromkeys(raw_citations))
    out["citations"] = valid_citations

    # --- 2. Red needs proof + human_verified == true gate ---
    hv_map = verified_map if verified_map is not None else load_verified_status_map()
    red_downgraded = False
    if is_clause and out.get("risk") == "red":
        all_human_verified = bool(valid_citations) and all(
            hv_map.get(cid, bool(retrieved_map[cid].get("human_verified", False)))
            for cid in valid_citations
        )
        if not valid_citations or not all_human_verified:
            out["risk"] = "yellow"
            red_downgraded = True

    # --- 3. Score threshold ---
    primary_scores = [
        float(item.get("score", 0.0))
        for item in retrieved_items
        if not item.get("attached")
    ]
    best_score = max(primary_scores) if primary_scores else 0.0
    if not retrieved_items or best_score < threshold:
        reason = (
            f"Best retrieval score ({best_score:.3f}) is below safety threshold ({threshold:.3f})"
        )
        return _apply_refusal(reason)

    # --- 4. Support check (LLM) ---
    if not valid_citations:
        if red_downgraded and is_clause:
            # SPEC Section 9 rule 2: red with no citations -> yellow + "check with a lawyer"
            pass
        else:
            return _apply_refusal("No supporting law citation was provided")
    elif run_llm_support_check:
        has_en = bool(str(out.get(text_key, "")).strip())
        has_ta = bool(str(out.get(ta_key, "")).strip())
        if has_en:
            kept_en, removed_en = _run_support_check(
                out[text_key],
                valid_citations,
                retrieved_map,
                verify_llm_fn=verify_llm_fn,
            )
            out["removed_unsupported_sentences"].extend(removed_en)
            out[text_key] = kept_en
        if has_ta:
            kept_ta, removed_ta = _run_support_check(
                out[ta_key],
                valid_citations,
                retrieved_map,
                verify_llm_fn=verify_llm_fn,
            )
            out["removed_unsupported_sentences"].extend(removed_ta)
            out[ta_key] = kept_ta

        if (has_en or has_ta) and not str(out.get(text_key, "")).strip() and not str(out.get(ta_key, "")).strip():
            return _apply_refusal(
                "No sentence in the generated explanation was supported by the cited law text"
            )

    # --- 5. Scope check ---
    scope_reason = check_scope(query_or_clause)
    if not scope_reason and out.get("out_of_scope"):
        scope_reason = str(out.get("scope_reason") or "Query/clause is outside V1 residential tenancy scope.")
    if scope_reason:
        return _apply_refusal(scope_reason)

    # Append mandatory lawyer note after support check so the verifier cannot strip it
    if red_downgraded:
        if "check with a lawyer" not in str(out.get(text_key, "")).lower():
            out[text_key] = (str(out.get(text_key, "")).strip() + " Note: check with a lawyer.").strip()
        if str(out.get(ta_key, "")).strip() and "வழக்கறிஞரிடம்" not in out[ta_key]:
            out[ta_key] = (out[ta_key].strip() + " குறிப்பு: வழக்கறிஞரிடம் சரிபார்க்கவும்.").strip()

    return out
