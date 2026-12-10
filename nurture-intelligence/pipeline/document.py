"""A loaded bid: pages, the header table, and helpers to find sentences to quote."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .header import Cell, bid_dated, bid_number, read_header
from .pdftext import Page, load_pdf, norm
from .verify import QuoteIndex


@dataclass
class Hit:
    page: int
    quote: str
    match: re.Match


class BidDoc:
    def __init__(self, path: str):
        self.path = path
        self.pages: list[Page] = load_pdf(path)
        self.ntext = {p.number: norm(p.text) for p in self.pages}
        self.header: dict[str, Cell] = read_header(self.pages)
        self.bid_number, self.bid_number_page, self.bid_number_quote = bid_number(self.pages)
        self.dated = bid_dated(self.pages)
        self.index = QuoteIndex(self.pages)
        self.ocr_pages = [p.number for p in self.pages if p.ocr]

    # ---------- header helpers ----------
    def cell(self, key: str) -> Cell | None:
        c = self.header.get(key)
        return c if c and c.value else None

    def cell_evidence(self, key: str, value_text: str | None = None) -> list[dict]:
        """Evidence for a label/value cell: 'Label value' if contiguous in the page text, else label and value apart."""
        c = self.header.get(key)
        if not c:
            return []
        val = value_text if value_text is not None else c.value
        combined = f"{c.label_quote} {val}".strip()
        if self.index.on_page(combined, c.page):
            return [{"page": c.page, "quote": combined}]
        out = [{"page": c.page, "quote": c.label_quote}]
        if val:
            pages = self.index.find(val)
            vp = c.value_lines[0].page if c.value_lines else c.page
            out.append({"page": vp if vp in pages or not pages else pages[0], "quote": val})
        return out

    # ---------- free-text search ----------
    def search(self, pattern: str, flags=re.I, pages: list[int] | None = None, max_len: int = 320) -> list[Hit]:
        hits = []
        for n, t in self.ntext.items():
            if pages and n not in pages:
                continue
            for m in re.finditer(pattern, t, flags):
                hits.append(Hit(n, sentence_around(t, m.start(), m.end(), max_len), m))
        return hits

    def first(self, pattern: str, **kw) -> Hit | None:
        h = self.search(pattern, **kw)
        return h[0] if h else None

    def full_text(self) -> str:
        return "\n".join(self.ntext[n] for n in sorted(self.ntext))


_BOUNDARY = re.compile(r"(?<=[.;:?!])\s+(?=[A-Z(\"'])|\s(?=\d{1,2}\.\s+[A-Z])|\s(?=\([a-z]{1,3}\)\s)|(?<=[।])\s")


DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def sentence_around(text: str, start: int, end: int, max_len: int = 320) -> str:
    """The sentence (or clause) of `text` that contains text[start:end], trimmed at word boundaries."""
    lo = max(0, start - 400)
    for b in _BOUNDARY.finditer(text, max(0, start - 400)):
        if b.end() > start:
            break
        lo = b.end()
    # if the match is English and Hindi text precedes it in the same sentence, start after the Hindi
    if not DEVANAGARI.search(text[start:end]):
        last_hi = None
        for m in DEVANAGARI.finditer(text, lo, start):
            last_hi = m.end()
        if last_hi is not None:
            slash = text.find("/", last_hi, start)
            lo = slash + 1 if slash != -1 else last_hi
            while lo < start and not text[lo].isalnum() and text[lo] not in "(\"'":
                lo += 1
    hi = len(text)
    b = _BOUNDARY.search(text, end)
    if b:
        hi = b.start()
    if not DEVANAGARI.search(text[start:end]):
        m = DEVANAGARI.search(text, end, hi)
        if m:
            hi = m.start()
    lo = max(lo, start - 200)
    hi = min(hi, max(end, lo + max_len))
    if lo > 0 and text[lo - 1] != " " and not text[lo - 1] in "/":
        sp = text.find(" ", lo, start)
        lo = sp + 1 if sp != -1 else lo
    if hi < len(text) and text[hi:hi + 1] not in (" ", ""):
        sp = text.rfind(" ", end, hi)
        hi = sp if sp != -1 else hi
    return text[lo:hi].strip()
