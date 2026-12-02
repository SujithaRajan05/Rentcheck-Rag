import re
from pathlib import Path

import fitz


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ACT_PDF = PROJECT_ROOT / "data" / "raw" / "2017TN42.pdf"
SOURCE_NOTES = PROJECT_ROOT / "data" / "raw" / "SOURCE_NOTES.txt"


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

    # Pages 4-7 (0-indexed 3..6) cover Chapters I-III (Sections 1-11)
    sample_text = "\n".join(doc[i].get_text() for i in range(3, 7))

    # Section numbers appear at line start as `1.` (followed by newline or space)
    pattern = re.compile(r"(?m)^(\d+)\.(?:\s|$)")
    found_numbers = [int(m.group(1)) for m in pattern.finditer(sample_text)]

    for expected in range(1, 12):
        assert expected in found_numbers, f"Missing section {expected} in sample pages"
