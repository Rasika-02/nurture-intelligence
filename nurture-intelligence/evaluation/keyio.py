import csv
import re
import unicodedata
from pathlib import Path


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).replace("’", "'").replace("‘", "'")
    s = s.replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def load_key(path: Path) -> dict[str, dict[str, dict]]:
    key: dict[str, dict[str, dict]] = {}
    with path.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            key.setdefault(row["bid"].strip(), {})[row["field"].strip()] = {
                "value": row["value"].strip(), "page": row["page"].strip(), "quote": row["quote"].strip(),
                "note": row.get("note", "").strip()}
    return key


def page_texts(pdf: Path) -> dict[int, list[str]]:
    """Each page as text from two extractors (PyMuPDF, and pdftotext when installed)."""
    import shutil
    import subprocess
    import pymupdf
    out: dict[int, list[str]] = {}
    for i, p in enumerate(pymupdf.open(str(pdf)), 1):
        out.setdefault(i, []).append(norm(p.get_text("text")))
    if shutil.which("pdftotext"):
        for mode in ([], ["-layout"]):
            txt = subprocess.run(["pdftotext", *mode, str(pdf), "-"], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace").stdout
            for i, t in enumerate(txt.split("\f"), 1):
                out.setdefault(i, []).append(norm(t))
    return out


def quote_ok(quote: str, page: int, texts: dict[int, list[str]]) -> bool:
    q = norm(quote)
    return bool(q) and any(q in t for t in texts.get(page, []))


def quote_pages(quote: str, texts: dict[int, list[str]]) -> list[int]:
    q = norm(quote)
    return [n for n, ts in texts.items() if q and any(q in t for t in ts)]
