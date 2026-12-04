"""PDF text extraction with coordinate-based margin separation and OCR fallback."""

from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import fitz

try:
    import pytesseract
    from PIL import Image
except ImportError:  # pragma: no cover - optional at Phase 0/early Phase 1
    pytesseract = None
    Image = None


_LIGATURE_MAP = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
    }
)

_GAZETTE_FOOTER_RE = re.compile(
    r"^(?:\d+-Ex-IV-\d+.*|PRINTED\s+AND\s+PUBLISHED\s+BY\s+THE\s+DIRECTOR.*|ON\s+BEHALF\s+OF\s+THE\s+GOVERNMENT\s+OF\s+TAMIL\s+NADU|\[\s*\d+\s*\])$",
    re.IGNORECASE,
)


@dataclass
class TextLine:
    """Single extracted line with bounding box coordinates."""

    x0: float
    y0: float
    x1: float
    y1: float
    text: str


@dataclass
class ExtractedPage:
    """Extracted content for one PDF page separated into body and margin columns."""

    page_number: int  # 1-based
    raw_text: str
    body_lines: list[TextLine] = field(default_factory=list)
    left_margin_lines: list[TextLine] = field(default_factory=list)
    right_margin_lines: list[TextLine] = field(default_factory=list)
    used_ocr: bool = False

    @property
    def body_text(self) -> str:
        return "\n".join(line.text for line in self.body_lines)

    @property
    def left_margin_text(self) -> str:
        return "\n".join(line.text for line in self.left_margin_lines)

    @property
    def right_margin_text(self) -> str:
        return "\n".join(line.text for line in self.right_margin_lines)


def normalize_ligatures(text: str) -> str:
    """Replace PDF ligature codepoints (e.g., ﬁ, ﬂ) with ASCII equivalents."""
    # Gazette PDFs often emit a spurious space after ligature glyphs before lowercase letters
    text = re.sub(r"([\ufb00-\ufb04])\s+(?=[a-z])", r"\1", text)
    return text.translate(_LIGATURE_MAP)


def _ocr_page(page: fitz.Page, lang: str = "eng+tam") -> str:
    """Render a scanned PDF page to an image and run Tesseract OCR."""
    if pytesseract is None or Image is None:
        raise RuntimeError(
            "OCR requested but pytesseract/Pillow are not installed."
        )
    tesseract_cmd = os.getenv("TESSERACT_CMD", "").strip()
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    pix = page.get_pixmap(dpi=300)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    try:
        text = pytesseract.image_to_string(img, lang=lang)
    except pytesseract.TesseractError:
        text = pytesseract.image_to_string(img, lang="eng")
    return normalize_ligatures(text)


def extract_pdf_pages(
    pdf_path: Path | str,
    *,
    ocr_min_chars: int = 40,
    ocr_lang: Optional[str] = None,
    header_y_max: float = 82.0,
    footer_y_min: float = 900.0,
    left_margin_x_max: float = 105.0,
    right_margin_x_min: float = 485.0,
    amendment_right_margin_x_min: float = 450.0,
    amendment_start_page: int = 21,
) -> list[ExtractedPage]:
    """Extract text from a PDF page by page, separating body and margin notes.

    Args:
        pdf_path: Path to the PDF file.
        ocr_min_chars: If a page has fewer non-whitespace chars than this, run OCR.
        ocr_lang: Tesseract language code (defaults to TESSERACT_LANG env or 'eng+tam').
        header_y_max: Lines starting above this y0 are treated as running headers.
        footer_y_min: Lines starting below this y0 are treated as running footers.
        left_margin_x_max: Lines with x0 < this value belong to the left margin.
        right_margin_x_min: Right margin x0 threshold for Principal Act pages.
        amendment_right_margin_x_min: Right margin x0 threshold for Amendment Act pages.
        amendment_start_page: 1-based page where appended Amendment Acts begin.
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    lang = ocr_lang or os.getenv("TESSERACT_LANG", "eng+tam")
    doc = fitz.open(pdf_path)
    pages: list[ExtractedPage] = []

    try:
        for idx, page in enumerate(doc):
            page_num = idx + 1
            raw_text = normalize_ligatures(page.get_text())
            non_ws = len(re.sub(r"\s+", "", raw_text))

            if non_ws < ocr_min_chars:
                ocr_text = _ocr_page(page, lang=lang)
                ocr_lines = [
                    TextLine(0.0, float(i * 12), 500.0, float(i * 12 + 10), ln.strip())
                    for i, ln in enumerate(ocr_text.splitlines())
                    if ln.strip()
                ]
                pages.append(
                    ExtractedPage(
                        page_number=page_num,
                        raw_text=ocr_text,
                        body_lines=ocr_lines,
                        used_ocr=True,
                    )
                )
                continue

            r_thresh = (
                amendment_right_margin_x_min
                if page_num >= amendment_start_page
                else right_margin_x_min
            )

            body_lines: list[TextLine] = []
            left_lines: list[TextLine] = []
            right_lines: list[TextLine] = []

            page_dict = page.get_text("dict")
            for block in page_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    x0, y0, x1, y1 = line["bbox"]
                    text = normalize_ligatures(
                        "".join(span.get("text", "") for span in line.get("spans", []))
                    ).strip()
                    if not text:
                        continue
                    # Skip Gazette running header (except page 1/21 title/cover)
                    if page_num not in (1, 21) and y0 < header_y_max:
                        continue
                    if y0 > footer_y_min or _GAZETTE_FOOTER_RE.match(text):
                        continue

                    tl = TextLine(x0=x0, y0=y0, x1=x1, y1=y1, text=text)
                    if x0 < left_margin_x_max:
                        left_lines.append(tl)
                    elif x0 >= r_thresh:
                        right_lines.append(tl)
                    else:
                        body_lines.append(tl)

            body_lines.sort(key=lambda ln: (round(ln.y0, 1), ln.x0))
            left_lines.sort(key=lambda ln: (round(ln.y0, 1), ln.x0))
            right_lines.sort(key=lambda ln: (round(ln.y0, 1), ln.x0))

            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    raw_text=raw_text,
                    body_lines=body_lines,
                    left_margin_lines=left_lines,
                    right_margin_lines=right_lines,
                    used_ocr=False,
                )
            )
    finally:
        doc.close()

    return pages


def extract_text_from_bytes(
    data: bytes,
    filename: str = "agreement.pdf",
    *,
    ocr_min_chars: int = 40,
    ocr_lang: Optional[str] = None,
) -> str:
    """Extract text from uploaded file bytes strictly in memory (never written to disk)."""
    ext = Path(filename).suffix.lower()
    lang = ocr_lang or os.getenv("TESSERACT_LANG", "eng+tam")

    if ext in (".txt", ".md"):
        try:
            return normalize_ligatures(data.decode("utf-8"))
        except UnicodeDecodeError:
            return normalize_ligatures(data.decode("latin-1", errors="replace"))

    if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
        if pytesseract is None or Image is None:
            raise RuntimeError(
                "OCR requested for image upload, but pytesseract/Pillow are not installed."
            )
        tesseract_cmd = os.getenv("TESSERACT_CMD", "").strip()
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        img = Image.open(io.BytesIO(data))
        try:
            return normalize_ligatures(pytesseract.image_to_string(img, lang=lang))
        except pytesseract.TesseractError:
            return normalize_ligatures(pytesseract.image_to_string(img, lang="eng"))

    if ext == ".pdf" or data.lstrip().startswith(b"%PDF"):
        doc = fitz.open(stream=data, filetype="pdf")
        page_texts: list[str] = []
        try:
            for page in doc:
                txt = normalize_ligatures(page.get_text())
                if len(re.sub(r"\s+", "", txt)) < ocr_min_chars:
                    txt = _ocr_page(page, lang=lang)
                if txt.strip():
                    page_texts.append(txt.strip())
        finally:
            doc.close()
        return "\n\n".join(page_texts)

    raise ValueError(
        f"Unsupported file type {ext!r}. Upload a PDF, image (PNG/JPG), or TXT file."
    )
