import json
import re
from pathlib import Path

import fitz

from app.ingest.build_index import (
    format_document_text,
    format_passage_text,
    format_query_text,
    is_v1_retrievable_amendment,
    is_v1_retrievable_section,
    to_chroma_metadata,
    tokenize_for_bm25,
)
from app.ingest.chunk import (
    parse_amendments,
    parse_arrangement_of_sections,
    run_chunking,
)
from app.ingest.extract import extract_pdf_pages, normalize_ligatures


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ACT_PDF = PROJECT_ROOT / "data" / "raw" / "2017TN42.pdf"
SOURCE_NOTES = PROJECT_ROOT / "data" / "raw" / "SOURCE_NOTES.txt"
SECTIONS_JSONL = PROJECT_ROOT / "data" / "processed" / "sections.jsonl"
AMENDMENTS_JSONL = PROJECT_ROOT / "data" / "processed" / "amendments.jsonl"

REQUIRED_SECTION_FIELDS = {
    "id",
    "act",
    "section",
    "title",
    "marginal_note",
    "text",
    "jurisdiction",
    "version",
    "source_url",
    "plain_summary",
    "refs",
    "amended_by",
    "status",
    "needs_manual_review",
}

REQUIRED_AMENDMENT_FIELDS = {
    "id",
    "amending_act",
    "affects",
    "operation",
    "raw_text",
}


def test_act_pdf_and_notes_exist():
    assert ACT_PDF.exists(), "Act PDF must exist in data/raw/2017TN42.pdf"
    assert ACT_PDF.stat().st_size > 100_000
    assert SOURCE_NOTES.exists(), "SOURCE_NOTES.txt must exist in data/raw/"
    notes_text = SOURCE_NOTES.read_text(encoding="utf-8")
    assert "2026-12-02" in notes_text
    assert "42 of 2017" in notes_text


def test_principal_act_sample_sections_split_cleanly():
    """Phase 0 feasibility check: confirm Sections 1-11 in pages 4-7 split cleanly."""
    doc = fitz.open(ACT_PDF)
    assert len(doc) == 38
    sample_text = "\n".join(doc[i].get_text() for i in range(3, 7))
    pattern = re.compile(r"(?m)^(\d+)\.(?:\s|$)")
    found_numbers = [int(m.group(1)) for m in pattern.finditer(sample_text)]
    for expected in range(1, 12):
        assert expected in found_numbers, f"Missing section {expected} in sample pages"


def test_extract_separates_marginal_notes():
    pages = extract_pdf_pages(ACT_PDF)
    assert len(pages) == 38
    # Page 4 (index 3) is an even Gazette page: marginal notes are on the left
    p4 = pages[3]
    assert "Definitions." in p4.left_margin_text
    assert "Definitions." not in p4.body_text
    assert "Short title," in p4.left_margin_text


def test_sections_match_arrangement_and_schema():
    sections, amendments, arrangement = run_chunking(
        ACT_PDF, SECTIONS_JSONL, AMENDMENTS_JSONL
    )
    assert len(arrangement) == 47
    assert len(sections) == len(arrangement)
    assert [s["section"] for s in sections] == [a.section for a in arrangement]

    ids = [s["id"] for s in sections]
    assert len(ids) == len(set(ids)), "Section IDs must be unique"

    for rec in sections:
        missing = REQUIRED_SECTION_FIELDS - set(rec.keys())
        assert not missing, f"Section {rec['id']} missing fields: {missing}"
        assert rec["text"].strip(), f"Section {rec['id']} has empty text"
        assert rec["title"].strip(), f"Section {rec['id']} has empty title"
        assert rec["plain_summary"] is None, "plain_summary must remain null"
        assert rec["jurisdiction"] == "Tamil Nadu, urban areas"
        assert "2026-12-02" in rec["version"]
        assert rec["marginal_note"].strip(), f"Section {rec['id']} missing marginal_note"

    # Cross-reference checks
    sec2 = next(s for s in sections if s["section"] == "2")
    assert "tn-tenancy-2017-s38" in sec2["refs"]
    assert "tn-tenancy-2017-s8" in sec2["refs"]
    sec39 = next(s for s in sections if s["section"] == "39")
    assert "tn-tenancy-2017-s15" in sec39["refs"]

    # Check Section 35 does NOT mistakenly cite IPC/CrPC sections as TN Tenancy sections
    sec35 = next(s for s in sections if s["section"] == "35")
    assert "tn-tenancy-2017-s193" not in sec35["refs"]
    assert "tn-tenancy-2017-s195" not in sec35["refs"]

    # Verify bottom-of-page lines (e.g. y0 > 760) are not clipped
    sec4 = next(s for s in sections if s["section"] == "4")
    assert "Rent Authority, in the form specified in the First Schedule:" in sec4["text"]
    sec16 = next(s for s in sections if s["section"] == "16")
    assert "permit such\ndamage;" in sec16["text"]
    sec20 = next(s for s in sections if s["section"] == "20")
    assert "of loss or damage as may be prescribed." in sec20["text"]
    sec35 = next(s for s in sections if s["section"] == "35")
    assert "for hearing." in sec35["text"]

    # Amendments & status checks
    assert len(amendments) == 38
    amd_ids = [a["id"] for a in amendments]
    assert len(amd_ids) == len(set(amd_ids)), "Amendment IDs must be unique"
    amd_id_set = set(amd_ids)

    for amd in amendments:
        missing_a = REQUIRED_AMENDMENT_FIELDS - set(amd.keys())
        assert not missing_a, f"Amendment {amd['id']} missing fields: {missing_a}"
        assert amd["raw_text"].strip(), f"Amendment {amd['id']} has empty raw_text"
        assert isinstance(amd["affects"], list)
        assert amd["operation"] in (None, "insert", "substitute", "omit", "amend")

    # Inserted section 4-A must exist as its own record
    s4a = next(a for a in amendments if a["id"] == "tn-tenancy-2018-a39-s4A")
    assert s4a["operation"] == "insert"
    assert "4-A" in s4a["affects"]
    assert s4a["raw_text"].startswith("4-A. Effect of non-registration.")

    acts_found = {a["amending_act"] for a in amendments}
    assert acts_found == {
        "Tamil Nadu Act 39 of 2018",
        "Tamil Nadu Act 22 of 2019",
        "Tamil Nadu Act 3 of 2020",
        "Tamil Nadu Act 19 of 2022",
    }

    # Every amended_by id must exist in amendments.jsonl and status must match rules
    superseded_nums = {str(n) for n in range(30, 40)}
    for rec in sections:
        for aid in rec["amended_by"]:
            assert aid in amd_id_set, f"{rec['id']} references missing amendment {aid}"
        if rec["section"] in superseded_nums:
            assert rec["status"] == "possibly_superseded"
        elif rec["amended_by"]:
            assert rec["status"] == "original_text_amended"
        else:
            assert rec["status"] == "original_text"

    # Chapters VI and VII substitution/renumbering must flag sections 30-39 for manual review
    flagged = {s["section"] for s in sections if s["needs_manual_review"]}
    for sec_num in [str(n) for n in range(30, 40)] + ["2", "4", "15", "21", "22"]:
        assert sec_num in flagged, f"Expected section {sec_num} flagged for manual review"


def test_no_page_artifacts_in_extracted_records():
    sections = [
        json.loads(line)
        for line in SECTIONS_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    amendments = [
        json.loads(line)
        for line in AMENDMENTS_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    for rec in sections:
        txt = rec["text"]
        assert "GOVERNMENT GAZETTE" not in txt
        assert "EXTRAORDINARY" not in txt
        for line in txt.splitlines():
            assert not re.match(r"^\s*CHAPTER\b", line), (
                f"Leaked chapter heading in section {rec['section']}: {line!r}"
            )
            assert not re.match(r"^\s*\d{2,3}\s*$", line), (
                f"Leaked standalone page number in section {rec['section']}: {line!r}"
            )

    for amd in amendments:
        txt = amd["raw_text"]
        assert "GOVERNMENT GAZETTE" not in txt
        assert "EXTRAORDINARY" not in txt
        for line in txt.splitlines():
            assert not re.match(r"^\s*\d{2,3}\s*$", line), (
                f"Leaked standalone page number in amendment {amd['id']}: {line!r}"
            )


def test_amendment_integrity_and_unique_ids():
    """Verify every amended_by id exists in amendments.jsonl, non-empty raw_text, and unique IDs."""
    sections = [
        json.loads(line)
        for line in SECTIONS_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    amendments = [
        json.loads(line)
        for line in AMENDMENTS_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    sec_ids = [s["id"] for s in sections]
    amd_ids = [a["id"] for a in amendments]
    assert len(sec_ids) == len(set(sec_ids)), "Section IDs must be unique"
    assert len(amd_ids) == len(set(amd_ids)), "Amendment IDs must be unique"
    assert set(sec_ids).isdisjoint(set(amd_ids)), "Section and amendment IDs must not collide"

    amd_id_set = set(amd_ids)
    for rec in sections:
        for aid in rec["amended_by"]:
            assert aid in amd_id_set, f"{rec['id']} amended_by missing id: {aid}"

    for amd in amendments:
        assert amd["raw_text"].strip(), f"Amendment {amd['id']} has empty raw_text"


def test_extracted_text_differs_from_raw_pdf_only_by_whitespace_and_ligatures():
    """Verify extracted section and page text matches raw PDF text up to whitespace and ligature normalization."""
    doc = fitz.open(ACT_PDF)
    pages = extract_pdf_pages(ACT_PDF)

    def collapse_ws(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    raw_norm_pages = [
        collapse_ws(normalize_ligatures(doc[i].get_text())) for i in range(len(doc))
    ]

    # 1. Every extracted line on every page must match a raw PDF line (up to whitespace/ligatures)
    for ep in pages:
        raw_page_norm = raw_norm_pages[ep.page_number - 1]
        for line in ep.body_lines + ep.left_margin_lines + ep.right_margin_lines:
            norm_ln = collapse_ws(line.text)
            assert norm_ln in raw_page_norm, (
                f"Page {ep.page_number} extracted line not found in raw PDF after "
                f"ligature/whitespace normalization: {norm_ln!r}"
            )

    # 2. Every line of every section in sections.jsonl must match raw PDF text (up to whitespace/ligatures)
    sections = [
        json.loads(line)
        for line in SECTIONS_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    full_raw_norm = " ".join(raw_norm_pages)
    for rec in sections:
        for ln in rec["text"].splitlines():
            norm_ln = collapse_ws(ln)
            if norm_ln:
                assert norm_ln in full_raw_norm, (
                    f"Section {rec['section']} line altered beyond whitespace/ligatures: {norm_ln!r}"
                )

    # 3. Every line of every amendment in amendments.jsonl must match raw PDF text (up to whitespace/ligatures)
    amendments = [
        json.loads(line)
        for line in AMENDMENTS_JSONL.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for amd in amendments:
        for ln in amd["raw_text"].splitlines():
            norm_ln = collapse_ws(ln)
            if norm_ln:
                assert norm_ln in full_raw_norm, (
                    f"Amendment {amd['id']} line altered beyond whitespace/ligatures: {norm_ln!r}"
                )


def test_build_index_helpers():
    records = [json.loads(line) for line in SECTIONS_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
    sample = records[10]  # Section 11
    doc_text = format_document_text(sample)
    assert "Section 11:" in doc_text
    assert sample["text"] in doc_text

    assert format_query_text("security deposit", "intfloat/multilingual-e5-base") == "query: security deposit"
    assert format_passage_text("text", "intfloat/multilingual-e5-base") == "passage: text"

    # V1 retrieval scope excludes ss. 30-39 and 2018 Chapters VI-VII replacement
    sec30 = next(r for r in records if r["section"] == "30")
    assert is_v1_retrievable_section(sample) is True
    assert is_v1_retrievable_section(sec30) is False
    amendments = [json.loads(line) for line in AMENDMENTS_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
    amd18 = next(a for a in amendments if a["id"] == "tn-tenancy-2018-a39-s18")
    amd4a = next(a for a in amendments if a["id"] == "tn-tenancy-2018-a39-s4A")
    assert is_v1_retrievable_amendment(amd18) is False
    assert is_v1_retrievable_amendment(amd4a) is True

    meta = to_chroma_metadata(sample)
    assert meta["status"] == "original_text_amended"
    for k, v in meta.items():
        assert isinstance(v, (str, int, float, bool)), f"Invalid Chroma metadata type for {k}: {type(v)}"

    tokens = tokenize_for_bm25(doc_text)
    assert "security" in tokens and "deposit" in tokens
