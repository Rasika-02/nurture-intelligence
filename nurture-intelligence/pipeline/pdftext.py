"""Page-by-page text extraction with line coordinates, plus an optional OCR fallback."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

import pymupdf

LABEL_COL_MAX_X = 265  # GeM bid tables: labels sit left of this x, values to the right


@dataclass
class Line:
    page: int  # 1-based
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class Page:
    number: int  # 1-based
    text: str  # PyMuPDF plain text, as stored in the PDF
    lines: list[Line] = field(default_factory=list)
    ocr: bool = False


def norm(s: str) -> str:
    """Normalise text for quote matching: unicode NFKC, unify quotes/dashes, collapse whitespace."""
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip()


def _ocr_page(page: "pymupdf.Page", number: int) -> tuple[str, list[Line]] | None:
    """OCR one page; returns text and lines with real coordinates (in PDF points) so the table parser still works."""
    try:
        import io
        import pytesseract
        from PIL import Image
        dpi = 300
        pix = page.get_pixmap(dpi=dpi)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        # English-only OCR reads the bilingual GeM labels far better than eng+hin (tested on a scanned copy);
        # set NURTURE_OCR_LANG=eng+hin for Hindi-only documents.
        import os
        lang = os.environ.get("NURTURE_OCR_LANG", "eng")
        data = pytesseract.image_to_data(img, lang=lang, config="--psm 4", output_type=pytesseract.Output.DICT)
    except Exception:
        return None
    k = 72 / dpi
    rows: dict[tuple, list[int]] = {}
    for i, w in enumerate(data["text"]):
        if w.strip():
            rows.setdefault((data["block_num"][i], data["par_num"][i], data["line_num"][i]), []).append(i)
    lines = []
    for idx in rows.values():
        # split a row where there is a wide gap (label cell | value cell)
        idx.sort(key=lambda i: data["left"][i])
        chunk = [idx[0]]
        for a, b in zip(idx, idx[1:]):
            if data["left"][b] - (data["left"][a] + data["width"][a]) > 60:
                lines.append(_mk(data, chunk, k, number))
                chunk = []
            chunk.append(b)
        lines.append(_mk(data, chunk, k, number))
    lines.sort(key=lambda l: (round(l.y0), l.x0))
    return "\n".join(l.text for l in lines), lines


def _mk(data, idx, k, number) -> Line:
    x0 = min(data["left"][i] for i in idx) * k
    y0 = min(data["top"][i] for i in idx) * k
    x1 = max(data["left"][i] + data["width"][i] for i in idx) * k
    y1 = max(data["top"][i] + data["height"][i] for i in idx) * k
    return Line(number, " ".join(data["text"][i] for i in idx), x0, y0, x1, y1)


def load_pdf(path: str, ocr_min_chars: int = 40) -> list[Page]:
    doc = pymupdf.open(path)
    pages: list[Page] = []
    for i, p in enumerate(doc, 1):
        text = p.get_text("text")
        lines: list[Line] = []
        for block in p.get_text("dict")["blocks"]:
            for ln in block.get("lines", []):
                t = "".join(span["text"] for span in ln["spans"])
                if t.strip():
                    x0, y0, x1, y1 = ln["bbox"]
                    lines.append(Line(i, t.strip(), x0, y0, x1, y1))
        page = Page(i, text, lines)
        if len(text.strip()) < ocr_min_chars:
            res = _ocr_page(p, i)
            if res:
                page.text, page.lines = res
                page.ocr = True
        pages.append(page)
    return pages
