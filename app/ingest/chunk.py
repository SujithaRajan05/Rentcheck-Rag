"""Split the Principal Act into section records and parse appended Amendment Acts."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ingest.extract import ExtractedPage, TextLine, extract_pdf_pages


ACT_TITLE = (
    "Tamil Nadu Regulation of Rights and Responsibilities of Landlords and Tenants Act, 2017"
)
JURISDICTION = "Tamil Nadu, urban areas"
SOURCE_URL = (
    "https://prsindia.org/files/bills_acts/acts_states/tamil-nadu/2017/2017TN42.pdf"
)
VERSION_STR = (
    "Act 42 of 2017 (Principal Act text; amendments 39 of 2018, 22 of 2019, 3 of 2020, "
    "19 of 2022 stored separately in amendments.jsonl), downloaded on 2026-12-02"
)

_SECTION_HEAD_RE = re.compile(r"^(\d+)\.(?:\s+(.*)|$)")
_CHAPTER_RE = re.compile(r"^CHAPTER\s+[IVXLC]+\.?$")
_OTHER_ACT_RE = re.compile(
    r"sections?\s+[\d,\s]+(?:and\s+\d+)?\s+of\s+the\s+[A-Z]", re.IGNORECASE
)
_REF_GROUP_RE = re.compile(
    r"\bsections?\s+(\d+(?:\s*,\s*\d+)*(?:\s*(?:,|and|or)\s*\d+)*)"
    r"(?!\s+of\s+the\s+(?:Rights|Waqf|Transfer|Indian|Code|Tamil\s+Nadu|Cantonments))",
    re.IGNORECASE,
)


@dataclass
class ArrangementEntry:
    section: str
    title: str
    chapter: str


def parse_arrangement_of_sections(pages: list[ExtractedPage]) -> list[ArrangementEntry]:
    """Parse the 'Arrangement of sections' list (PDF pages 2-3)."""
    entries: list[ArrangementEntry] = []
    current_chapter = ""
    pending_num: str | None = None
    in_arrangement = False

    for page in pages:
        for line in page.body_lines:
            txt = line.text.strip()
            if not txt:
                continue
            if "Arrangement of sections" in txt:
                in_arrangement = True
                continue
            if not in_arrangement:
                continue
            if txt in ("First Schedule", "Second Schedule", "Third Schedule"):
                return entries
            if txt == "Sections":
                continue

            if _CHAPTER_RE.match(txt):
                current_chapter = txt
                continue
            if current_chapter and _CHAPTER_RE.match(current_chapter) and txt.isupper():
                current_chapter = f"{current_chapter} {txt}"
                continue

            if pending_num is not None:
                entries.append(
                    ArrangementEntry(
                        section=pending_num, title=txt, chapter=current_chapter
                    )
                )
                pending_num = None
                continue

            m = _SECTION_HEAD_RE.match(txt)
            if m:
                sec_num, rest = m.group(1), (m.group(2) or "").strip()
                if rest:
                    entries.append(
                        ArrangementEntry(
                            section=sec_num, title=rest, chapter=current_chapter
                        )
                    )
                else:
                    pending_num = sec_num
            elif entries:
                # Continuation of a wrapped section title
                entries[-1].title = f"{entries[-1].title} {txt}"

    return entries


def _group_margin_clusters(
    lines: list[TextLine], max_y_gap: float = 4.0
) -> list[tuple[float, str]]:
    """Group vertically adjacent margin lines into single margin notes."""
    if not lines:
        return []
    ordered = sorted(lines, key=lambda ln: ln.y0)
    clusters: list[list[TextLine]] = [[ordered[0]]]
    for ln in ordered[1:]:
        if ln.y0 - clusters[-1][-1].y1 <= max_y_gap:
            clusters[-1].append(ln)
        else:
            clusters.append([ln])

    result: list[tuple[float, str]] = []
    for cl in clusters:
        joined = _join_hyphenated_lines([item.text for item in cl])
        result.append((cl[0].y0, joined))
    return result


def _join_hyphenated_lines(lines: list[str]) -> str:
    """Join wrapped lines, resolving end-of-line hyphenation cleanly."""
    out: list[str] = []
    for raw in lines:
        ln = raw.strip()
        if not ln:
            continue
        if out and out[-1].endswith("-") and not out[-1].endswith("—"):
            # Keep compound hyphens when lowercase/uppercase looks hyphenated like "sub-section"?
            # In margin notes e.g. "commence-\nment." we join directly; for body prose lines
            # keep space unless clearly broken word, or preserve carefully.
            out[-1] = out[-1][:-1] + ln
        else:
            out.append(ln)
    return " ".join(out)


def _find_principal_end_page(pages: list[ExtractedPage]) -> int:
    """Return 1-based page number where Schedules begin (end of Principal Act sections)."""
    for page in pages:
        if page.page_number < 4:
            continue
        for ln in page.body_lines:
            if "THE FIRST SCHEDULE" in ln.text:
                return page.page_number
    return 18


def _principal_margin_lines(page: ExtractedPage) -> list[TextLine]:
    """Return the margin column holding section marginal notes on Principal Act pages.

    Even PDF pages (Gazette 302, 304, ...) place section notes in the left margin;
    odd PDF pages (Gazette 303, 305, ...) place section notes in the right margin.
    """
    if page.page_number % 2 == 0:
        return page.left_margin_lines
    return page.right_margin_lines


def split_principal_sections(
    pages: list[ExtractedPage], arrangement: list[ArrangementEntry]
) -> list[dict[str, Any]]:
    """Split Principal Act pages into one record per section and verify against Arrangement."""
    schedule_page = _find_principal_end_page(pages)
    principal_pages = [p for p in pages if 4 <= p.page_number < schedule_page]

    # Collect section starts with exact (page_number, y0)
    raw_sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    preamble_done = False

    for page in principal_pages:
        for ln in page.body_lines:
            txt = ln.text.strip()
            if not txt:
                continue
            m = _SECTION_HEAD_RE.match(txt)
            # Section numbers in the Principal Act sit at ~130.3 x0
            if m and 120.0 <= ln.x0 <= 145.0:
                preamble_done = True
                if current is not None:
                    raw_sections.append(current)
                current = {
                    "section": m.group(1),
                    "start_page": page.page_number,
                    "start_y0": ln.y0,
                    "lines": [txt],
                }
            elif preamble_done and current is not None:
                # Skip standalone CHAPTER headers between sections
                if _CHAPTER_RE.match(txt):
                    continue
                if current["lines"] and _CHAPTER_RE.match(current["lines"][-1]):
                    continue
                # Check if next line is a chapter subheading right before a section
                if txt.isupper() and len(txt) < 60 and txt.endswith(".") and "ACT" not in txt:
                    # e.g. PRELIMINARY., TENANCY., RENT., OBLIGATIONS OF LANDLORD AND TENANT.
                    # Only skip if it looks like a chapter heading (all caps, >= 4 chars)
                    if all(c.isupper() or c in " .,-" for c in txt):
                        continue
                current["lines"].append(txt)

    if current is not None:
        raw_sections.append(current)

    # Validate exact match with Arrangement of sections
    arr_nums = [e.section for e in arrangement]
    ext_nums = [s["section"] for s in raw_sections]
    if arr_nums != ext_nums:
        missing = [n for n in arr_nums if n not in ext_nums]
        extra = [n for n in ext_nums if n not in arr_nums]
        raise ValueError(
            f"Section mismatch between Arrangement ({len(arr_nums)}) and extracted "
            f"({len(ext_nums)}). Missing={missing}, Extra={extra}"
        )

    # Match marginal notes by section vertical interval on the start page
    margin_by_page = {
        p.page_number: _group_margin_clusters(_principal_margin_lines(p), max_y_gap=4.0)
        for p in principal_pages
    }
    starts_by_page: dict[int, list[float]] = defaultdict(list)
    for sec in raw_sections:
        starts_by_page[sec["start_page"]].append(sec["start_y0"])

    arr_by_sec = {e.section: e for e in arrangement}

    # Build records
    records: list[dict[str, Any]] = []
    for sec in raw_sections:
        sec_num = sec["section"]
        arr_entry = arr_by_sec[sec_num]
        page_clusters = margin_by_page.get(sec["start_page"], [])
        page_starts = sorted(starts_by_page[sec["start_page"]])
        idx_on_page = page_starts.index(sec["start_y0"])
        y_low = sec["start_y0"] - 8.0
        y_high = (
            page_starts[idx_on_page + 1] - 8.0
            if idx_on_page + 1 < len(page_starts)
            else 10_000.0
        )
        in_interval = [
            (cy, ctext) for cy, ctext in page_clusters if y_low <= cy < y_high
        ]
        if in_interval:
            # Pick the cluster closest to section start y0
            in_interval.sort(key=lambda item: abs(item[0] - sec["start_y0"]))
            marginal_note = in_interval[0][1]
        else:
            marginal_note = ""

        body_text = "\n".join(sec["lines"]).strip()
        refs = extract_section_refs(body_text, self_section=sec_num, max_section=len(arrangement))

        records.append(
            {
                "id": f"tn-tenancy-2017-s{sec_num}",
                "act": ACT_TITLE,
                "section": sec_num,
                "chapter": arr_entry.chapter,
                "title": arr_entry.title,
                "marginal_note": marginal_note,
                "text": body_text,
                "jurisdiction": JURISDICTION,
                "version": VERSION_STR,
                "source_url": SOURCE_URL,
                "plain_summary": None,
                "refs": refs,
                "defined_terms_used": [],
                "amended_by": [],
                "kind": "section",
                "status": "original_text",
                "needs_manual_review": False,
                "human_verified": False,
                "pdf_start_page": sec["start_page"],
            }
        )

    # Extract Section 2 defined terms and tag sections that use them
    sec2 = next((r for r in records if r["section"] == "2"), None)
    if sec2 is not None:
        defined_terms = extract_defined_terms(sec2["text"])
        for rec in records:
            if rec["section"] == "2":
                continue
            low = rec["text"].lower()
            rec["defined_terms_used"] = [
                term for term in defined_terms if re.search(rf"\b{re.escape(term.lower())}\b", low)
            ]

    return records


def extract_defined_terms(sec2_text: str) -> list[str]:
    """Extract quoted defined terms from Section 2."""
    terms = re.findall(r"[“\"]([^”\"]+)[”\"]\s+(?:means|has\s+the\s+same\s+meaning)", sec2_text)
    seen: list[str] = []
    for t in terms:
        clean = t.strip()
        if clean and clean not in seen:
            seen.append(clean)
    return seen


def extract_section_refs(
    text: str, *, self_section: str | None = None, max_section: int = 47
) -> list[str]:
    """Extract normalized cross-references to sections of this Act."""
    refs: list[str] = []
    # Strip references explicitly belonging to other statutes on the same line/phrase
    cleaned = re.sub(
        r"sections?\s+[\d,\s]+(?:(?:and|or)\s+\d+)?\s*(?:,\s*and\s+for\s+the\s+purpose\s+of\s+section\s+\d+\s*,)?\s*of\s+the\s+[A-Z][A-Za-z\s,]+?\d{4}",
        "",
        text.replace("\n", " "),
    )
    for m in _REF_GROUP_RE.finditer(cleaned):
        nums = re.findall(r"\d+", m.group(1))
        for n in nums:
            val = int(n)
            if 1 <= val <= max_section and str(val) != self_section:
                cid = f"tn-tenancy-2017-s{val}"
                if cid not in refs:
                    refs.append(cid)
    return refs


def _find_amendment_blocks(pages: list[ExtractedPage]) -> list[dict[str, Any]]:
    """Locate page ranges for the 4 appended Amendment Acts."""
    act_headers = [
        ("Tamil Nadu Act 39 of 2018", 2018, "a39", re.compile(r"ACT\s+No\.\s*39\s+of\s+2018", re.I)),
        ("Tamil Nadu Act 22 of 2019", 2019, "a22", re.compile(r"ACT\s+No\.\s*22\s+OF\s+2019", re.I)),
        ("Tamil Nadu Act 3 of 2020", 2020, "a3", re.compile(r"ACT\s+No\.\s*3\s+OF\s+2020", re.I)),
        ("Tamil Nadu Act 19 of 2022", 2022, "a19", re.compile(r"ACT\s+No\.\s*19\s+OF\s+2022", re.I)),
    ]
    starts: list[tuple[int, str, int, str]] = []
    for page in pages:
        if page.page_number < 21:
            continue
        txt = page.body_text
        for act_name, year, code, pat in act_headers:
            if pat.search(txt):
                starts.append((page.page_number, act_name, year, code))
                break

    blocks: list[dict[str, Any]] = []
    for idx, (start_pg, act_name, year, code) in enumerate(starts):
        end_pg = starts[idx + 1][0] - 1 if idx + 1 < len(starts) else pages[-1].page_number
        blocks.append(
            {
                "act_name": act_name,
                "year": year,
                "code": code,
                "pages": [p for p in pages if start_pg <= p.page_number <= end_pg],
            }
        )
    return blocks


def _classify_operation(marginal_note: str, raw_text: str) -> str | None:
    """Return 'insert', 'substitute', 'omit', or 'amend' only when clearly stated."""
    head = raw_text.replace("\n", " ")[:350]
    full_norm = raw_text.replace("\n", " ")
    if re.search(r"^(?:Short\s+title|Repeal\s+and\s+saving)", marginal_note, re.I):
        return None
    if re.search(r"Ordinance.*hereby\s+repealed", head, re.I):
        return None
    if re.search(
        r"^For\s+(?:section|Chapters?|the\s+First\s+Schedule)",
        re.sub(r"^\d+\.\s*", "", head),
        re.I,
    ):
        return "substitute"
    if re.search(
        r"In\s+section\s+\d+\s+of\s+the\s+principal\s+Act,\s+sub-sections?\s*\([^)]+\).*shall\s+be\s+omitted\.\s*$",
        full_norm,
        re.I,
    ):
        return "omit"
    if re.search(
        r"after\s+(?:sub-section|section|clause)\s*\([^)]+\).*shall\s+be\s+inserted",
        head,
        re.I,
    ) and not re.search(r"shall\s+be\s+(?:omitted|substituted)", full_norm, re.I):
        return "insert"
    if re.search(
        r"(?:In\s+section\s+\d+|Amendment\s+of\s+section)",
        f"{marginal_note} {head}",
        re.I,
    ):
        return "amend"
    return None


def _parse_affected_sections(marginal_note: str, raw_text: str) -> tuple[list[str], bool]:
    """Identify affected Principal Act section IDs or new section numbers."""
    head = raw_text.replace("\n", " ")[:300]
    # Wholesale substitution of Chapters VI and VII in Act 39 of 2018
    if re.search(r"For\s+Chapters?\s+VI\s+and\s+VII", head, re.I) or re.search(
        r"Chapters?\s+VI\s+and\s+VII", marginal_note, re.I
    ):
        return [f"tn-tenancy-2017-s{n}" for n in range(30, 40)], True
    if re.search(r"First\s+Schedule", head, re.I) or re.search(
        r"First\s+Schedule", marginal_note, re.I
    ):
        return ["First Schedule"], False
    if re.search(r"may\s+be\s+called\s+the\s+Tamil\s+Nadu", head, re.I) or re.search(
        r"^Short\s+title", marginal_note, re.I
    ):
        return [], False
    if re.search(r"Ordinance.*hereby\s+repealed", head, re.I) or re.search(
        r"^Repeal\s+and\s+saving", marginal_note, re.I
    ):
        return [], False

    m = re.search(
        r"(?:In|For)\s+section\s+(\d+)\s+of\s+(?:the\s+)?(?:principal\s+Act|Tamil\s+Nadu\s+Regulation)",
        head,
        re.I,
    )
    if not m:
        m = re.search(r"(?:Amendment|Substitution)\s+of\s+section\s+(\d+)", marginal_note, re.I)
    if m:
        sec = m.group(1)
        affects = [f"tn-tenancy-2017-s{sec}"]
        unclear = bool(re.search(r"\b4-A\b", raw_text))
        if re.search(r"\b4-A\b", raw_text):
            affects.append("4-A")
        return affects, unclear

    return [], True


def _clean_amendment_margin_lines(lines: list[TextLine]) -> list[TextLine]:
    """Filter statutory cross-reference lines from amendment margin columns."""
    out: list[TextLine] = []
    for ln in lines:
        if re.match(
            r"^(?:Tamil\s+Nadu|Central\s+Act|Act\s+42\s+of\s+2017\.?|42\s+of\s+2017\.?|2017\.|1\s+of\s+2019\.?|5\s+of|2019\.|V\s+of\s+1908\.?|IV\s+of\s+1882\.?|IX\s+of\s+1872\.?|XLV\s+of\s+1860\.?|2\s+of\s+1974\.?)",
            ln.text.strip(),
            re.I,
        ):
            continue
        out.append(ln)
    return out


APPLICABILITY_AMENDMENT_IDS = {
    "tn-tenancy-2019-a22-s1",
    "tn-tenancy-2019-a22-s5",
    "tn-tenancy-2020-a3-s1",
    "tn-tenancy-2020-a3-s3",
    "tn-tenancy-2022-a19-s1",
}


def parse_amendments(pages: list[ExtractedPage]) -> list[dict[str, Any]]:
    """Parse all sections of the 4 appended Amendment Acts into raw records."""
    blocks = _find_amendment_blocks(pages)
    amendments: list[dict[str, Any]] = []

    for blk in blocks:
        act_name = blk["act_name"]
        year = blk["year"]
        code = blk["code"]
        act_pages: list[ExtractedPage] = blk["pages"]

        expected_sec = 1
        items: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None

        for page in act_pages:
            # Combine both margin columns for lookup by y0
            all_margins = _group_margin_clusters(
                _clean_amendment_margin_lines(
                    page.left_margin_lines + page.right_margin_lines
                ),
                max_y_gap=4.0,
            )
            for ln in page.body_lines:
                txt = ln.text.strip()
                if not txt:
                    continue
                m = _SECTION_HEAD_RE.match(txt)
                if m and int(m.group(1)) == expected_sec and ln.x0 < 200.0:
                    if current is not None:
                        items.append(current)
                    # Find nearest margin note at similar y0
                    mnote = ""
                    best_d = 9999.0
                    for cy, ctxt in all_margins:
                        if re.match(r"^(?:Tamil\s+Nadu|Central\s+Act)", ctxt, re.I):
                            continue
                        d = abs(cy - ln.y0)
                        if d < best_d and d <= 35.0:
                            best_d = d
                            mnote = ctxt
                    current = {
                        "amending_section": str(expected_sec),
                        "marginal_note": mnote,
                        "start_page": page.page_number,
                        "lines": [txt],
                    }
                    expected_sec += 1
                elif current is not None:
                    # Stop appending Gazette secretary signature footer at end of Act
                    if txt.startswith("(By order of the Governor)"):
                        break
                    current["lines"].append(txt)

        if current is not None:
            items.append(current)

        for item in items:
            raw_text = "\n".join(item["lines"]).strip()
            affects, unclear = _parse_affected_sections(
                item["marginal_note"], raw_text
            )
            operation = _classify_operation(item["marginal_note"], raw_text)
            amd_id = f"tn-tenancy-{year}-{code}-s{item['amending_section']}"
            amd_kind = (
                "applicability" if amd_id in APPLICABILITY_AMENDMENT_IDS else "amendment"
            )
            amendments.append(
                {
                    "id": amd_id,
                    "amending_act": act_name,
                    "year": year,
                    "amending_section": item["amending_section"],
                    "marginal_note": item["marginal_note"],
                    "affects": affects,
                    "operation": operation,
                    "kind": amd_kind,
                    "effect_unclear": unclear,
                    "human_verified": False,
                    "raw_text": raw_text,
                    "pdf_start_page": item["start_page"],
                    "source_url": SOURCE_URL,
                }
            )

            # Extract newly inserted standalone sections (e.g. 4-A) as own retrievable records
            m_ins = re.search(r"(?m)^(4-A\.\s+Effect of non-registration\..+)$", raw_text, re.S)
            if m_ins:
                ins_text = m_ins.group(1).strip()
                # Strip trailing closing quote/period from the substitution block if present
                ins_text = re.sub(r'[”"]\.\s*$', "", ins_text).strip()
                # Locate PDF page where 4-A appears
                ins_page = item["start_page"]
                for p in act_pages:
                    if "4-A." in p.body_text:
                        ins_page = p.page_number
                        break
                amendments.append(
                    {
                        "id": f"tn-tenancy-{year}-{code}-s4A",
                        "amending_act": act_name,
                        "year": year,
                        "amending_section": "4-A (inserted by s. 3)",
                        "marginal_note": "Effect of non-registration.",
                        "affects": ["4-A", "tn-tenancy-2017-s4"],
                        "operation": "insert",
                        "kind": "amendment",
                        "effect_unclear": False,
                        "human_verified": False,
                        "raw_text": ins_text,
                        "pdf_start_page": ins_page,
                        "source_url": SOURCE_URL,
                    }
                )

    return amendments


def link_amendments_to_sections(
    sections: list[dict[str, Any]], amendments: list[dict[str, Any]]
) -> None:
    """Populate 'amended_by', 'status', and 'needs_manual_review' on section records."""
    by_sec_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for amd in amendments:
        for target in amd["affects"]:
            by_sec_id[target].append(amd)

    superseded_sections = {str(n) for n in range(30, 40)}

    for rec in sections:
        sec_num = rec["section"]
        touching = by_sec_id.get(rec["id"], [])
        rec["amended_by"] = [a["id"] for a in touching]

        if sec_num in superseded_sections:
            rec["status"] = "possibly_superseded"
        elif rec["amended_by"]:
            rec["status"] = "original_text_amended"
        else:
            rec["status"] = "original_text"

        reasons: list[str] = []
        years = {a["year"] for a in touching}
        if len(years) > 1:
            reasons.append(f"touched by multiple amending Acts ({sorted(years)})")
        if any(a["effect_unclear"] for a in touching):
            reasons.append("structural substitution, renumbering, or new section insertion")
        rec["needs_manual_review"] = bool(reasons)
        if reasons:
            rec["manual_review_reason"] = "; ".join(reasons)


def _load_verified_ids(verified_ids_path: Path) -> set[str]:
    """Load manually verified record IDs if verified_ids.txt exists."""
    if not verified_ids_path.exists():
        return set()
    return {
        line.strip()
        for line in verified_ids_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def run_chunking(
    pdf_path: Path | str = Path("data/raw/2017TN42.pdf"),
    sections_out: Path | str = Path("data/processed/sections.jsonl"),
    amendments_out: Path | str = Path("data/processed/amendments.jsonl"),
    verified_ids_path: Path | str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[ArrangementEntry]]:
    """Run full PDF extraction, section splitting, amendment parsing, and JSONL output."""
    pages = extract_pdf_pages(pdf_path)
    arrangement = parse_arrangement_of_sections(pages)
    sections = split_principal_sections(pages, arrangement)
    amendments = parse_amendments(pages)
    link_amendments_to_sections(sections, amendments)

    sections_out = Path(sections_out)
    amendments_out = Path(amendments_out)
    v_path = (
        Path(verified_ids_path)
        if verified_ids_path is not None
        else sections_out.parent / "verified_ids.txt"
    )
    verified_ids = _load_verified_ids(v_path)
    for rec in sections:
        rec["human_verified"] = rec["id"] in verified_ids
    for amd in amendments:
        amd["human_verified"] = amd["id"] in verified_ids
    sections_out.parent.mkdir(parents=True, exist_ok=True)
    amendments_out.parent.mkdir(parents=True, exist_ok=True)

    with sections_out.open("w", encoding="utf-8") as f:
        for rec in sections:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with amendments_out.open("w", encoding="utf-8") as f:
        for rec in amendments:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return sections, amendments, arrangement


def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk TN Tenancy Act PDF into JSONL.")
    parser.add_argument("--pdf", default="data/raw/2017TN42.pdf")
    parser.add_argument("--sections-out", default="data/processed/sections.jsonl")
    parser.add_argument("--amendments-out", default="data/processed/amendments.jsonl")
    args = parser.parse_args()

    sections, amendments, arrangement = run_chunking(
        args.pdf, args.sections_out, args.amendments_out
    )
    print(
        f"Arrangement count: {len(arrangement)} | "
        f"sections.jsonl count: {len(sections)} | "
        f"amendments.jsonl count: {len(amendments)}"
    )
    flagged = [r["section"] for r in sections if r["needs_manual_review"]]
    print(f"Sections flagged needs_manual_review ({len(flagged)}): {flagged}")


if __name__ == "__main__":
    main()
