"""Read the standard GeM 'Bid Details' table: label in the left column, value in the right column."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .pdftext import LABEL_COL_MAX_X, Line, Page, norm

FOOTER_RE = re.compile(r"^\d+\s*/\s*\d+$")

# key -> regex for the English part of the label (matched against the label cell text)
LABELS: dict[str, str] = {
    "bid_end": r"Bid End Date/Time",
    "bid_opening": r"Bid Opening Date/Time",
    "ministry": r"Ministry/State Name",
    "department": r"Department Name",
    "organisation": r"Organisation Name",
    "office": r"Office Name",
    "total_quantity": r"Total Quantity",
    "item_category": r"Item Category",
    "contract_period": r"Contract Period",
    "bidder_turnover": r"Minimum Average Annual Turnover of the bidder",
    "oem_turnover": r"OEM Average Turnover",
    "years_experience": r"Years of Past Experience Required",
    "mse_relaxation": r"MSE Relaxation for Years [Oo]f Experience and Turnover",
    "startup_relaxation": r"Startup Relaxation for Years [Oo]f Experience and Turnover",
    "past_performance": r"Past Performance",
    "estimated_value": r"Estimated Bid Value",
    "emd_amount": r"EMD Amount",
    "epbg_percent": r"ePBG Percentage\(%\)",
    "mii_preference": r"MII Purchase Preference",
    "mse_preference": r"MSE Purchase Preference",
    "mii_compliance": r"MII Compliance",
    "class12_only": r"Allow participation only from Class 1/Class 2 local suppliers",
    "local_content_min": r"Minimum Local Content required",
    "type_of_bid": r"Type of Bid",
    "documents_required": r"Document required from seller",
    "similar_category": r"Similar Category",
    "searched_strings": r"Searched Strings used in GeMARPTS",
    "relevant_categories": r"Relevant Categories selected for notification",
    "consortium": r"Consortium|Joint Venture",
}


@dataclass
class Cell:
    key: str
    label_quote: str  # exact English label text as it appears in the PDF
    value: str
    page: int
    value_lines: list[Line]


def _groups(lines: list[Line]) -> list[list[Line]]:
    left = sorted((l for l in lines if l.x0 < LABEL_COL_MAX_X), key=lambda l: (l.y0, l.x0))
    groups: list[list[Line]] = []
    for l in left:
        if groups and l.y0 - max(x.y1 for x in groups[-1]) < 4:
            groups[-1].append(l)
        else:
            groups.append([l])
    return groups


def _overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def read_header(pages: list[Page]) -> dict[str, Cell]:
    found: dict[str, Cell] = {}
    for page in pages:
        groups = _groups(page.lines)
        right = sorted((l for l in page.lines if l.x0 >= LABEL_COL_MAX_X and not FOOTER_RE.match(l.text)
                        and not l.text.startswith(("Bid Number:",))), key=lambda l: (l.y0, l.x0))
        # group right-column lines into cells
        rgroups: list[list[Line]] = []
        for l in right:
            if rgroups and l.y0 - max(x.y1 for x in rgroups[-1]) < 4:
                rgroups[-1].append(l)
            else:
                rgroups.append([l])
        # each value cell belongs to the label cell it overlaps most
        owner: dict[int, list[Line]] = {}
        for rg in rgroups:
            r0, r1 = min(l.y0 for l in rg), max(l.y1 for l in rg)
            best, score = None, 0.0
            for gi, g in enumerate(groups):
                g0, g1 = min(l.y0 for l in g), max(l.y1 for l in g)
                ov = _overlap(r0, r1, g0, g1)
                if ov > score:
                    best, score = gi, ov
            if best is None:  # no overlap: nearest label above within 30pt
                cands = [(r0 - max(l.y1 for l in g), gi) for gi, g in enumerate(groups)
                         if 0 <= r0 - max(l.y1 for l in g) < 30]
                if cands:
                    best = min(cands)[1]
            if best is not None:
                owner.setdefault(best, []).extend(rg)
        for gi, g in enumerate(groups):
            gtext = norm(" ".join(l.text for l in g))
            if len(gtext) > 600 or any(l.x1 > 430 for l in g):
                continue  # a paragraph, not a label cell
            for key, rx in LABELS.items():
                if key in found and found[key].value:
                    continue
                m = re.search(rx, gtext)
                if not m:
                    continue
                vals = sorted(owner.get(gi, []), key=lambda l: (round(l.y0), l.x0))
                value = norm(" ".join(l.text for l in vals))
                if key not in found or value:
                    found[key] = Cell(key, gtext[m.start():], value, page.number, vals)
                break
    return found


def page_bottom(page: Page) -> float:
    return max((l.y1 for l in page.lines), default=842) + 1


def bid_number(pages: list[Page]) -> tuple[str | None, int | None, str | None]:
    for p in pages:
        m = re.search(r"Bid Number:\s*(GEM/\d{4}/[A-Z]/\d+)", p.text)
        if m:
            return m.group(1), p.number, norm(m.group(0))
    return None, None, None


def bid_dated(pages: list[Page]) -> str | None:
    for p in pages:
        m = re.search(r"Dated:\s*(\d{2}-\d{2}-\d{4})", p.text)
        if m:
            return m.group(1)
    return None
