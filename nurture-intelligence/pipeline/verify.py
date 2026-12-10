"""Check that every quote really appears on the page it cites."""
from __future__ import annotations

from .pdftext import Page, norm


class QuoteIndex:
    def __init__(self, pages: list[Page]):
        self.pages = {p.number: norm(p.text) for p in pages}
        # a second view in reading order of the lines (helps when table cells are ordered differently)
        self.alt = {p.number: norm(" ".join(l.text for l in sorted(p.lines, key=lambda l: (round(l.y0), l.x0))))
                    for p in pages}

    def on_page(self, quote: str, page: int) -> bool:
        q = norm(quote)
        if not q:
            return False
        return q in self.pages.get(page, "") or q in self.alt.get(page, "")

    def find(self, quote: str) -> list[int]:
        q = norm(quote)
        return [n for n in self.pages if q and (q in self.pages[n] or q in self.alt[n])]

    def check(self, evidence: list[dict]) -> tuple[list[dict], list[dict]]:
        """Split evidence into (valid, invalid). Quotes on the wrong page are moved if found elsewhere."""
        good, bad = [], []
        for ev in evidence:
            if self.on_page(ev["quote"], ev["page"]):
                good.append(ev)
                continue
            found = self.find(ev["quote"])
            if found:
                good.append({**ev, "page": found[0]})
            else:
                bad.append(ev)
        return good, bad
