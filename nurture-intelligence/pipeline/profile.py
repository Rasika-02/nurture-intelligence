"""Parse nurture-test-profile.md into facts the rules can use.

The profile is the source of truth. Edit the markdown and re-run: nothing about Nurture is hard-coded
in the rules. `python run.py --show-profile` prints what was understood, so a changed fact can be checked.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_date(s: str) -> date | None:
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})", s)
    if m:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()[:3]], int(m.group(1)))
    return None


def inr(num: str, unit: str | None) -> int:
    n = float(num.replace(",", ""))
    unit = (unit or "").lower()
    if unit.startswith("cr"):
        return int(round(n * 1e7))
    if unit.startswith("lakh") or unit.startswith("lac"):
        return int(round(n * 1e5))
    return int(round(n))


def fy_of(d: date) -> int:
    """Financial year identified by the calendar year in which it ends (FY 2023-24 -> 2024)."""
    return d.year + 1 if d.month > 3 else d.year


@dataclass
class Product:
    code: str
    text: str
    kind: str  # surveillance | mapping | other
    category: str | None
    type_certificate: bool | None
    local_content: int | None
    endurance_min: int | None
    range_km: float | None


@dataclass
class Order:
    when: date
    buyer: str
    text: str
    kind: str  # goods | service
    quantity: int | None
    product: str | None
    value_inr: int | None
    government: bool


@dataclass
class Profile:
    lines: dict[str, str]
    incorporated: date | None = None
    startup: bool = False
    startup_valid_till: date | None = None
    mse: bool = False
    mse_class: str | None = None
    manufacturer: bool = False
    turnover: dict[int, int] = field(default_factory=dict)  # FY end year -> INR
    products: list[Product] = field(default_factory=list)
    chinese_parts: bool | None = None
    imported_parts: str | None = None
    own_lidar: bool = False
    can_fit_bought_lidar: bool = False
    services: list[str] = field(default_factory=list)
    pilots: int | None = None
    powerline_done: bool = False
    photo_video_done: bool = False
    orders: list[Order] = field(default_factory=list)
    will_not_do: list[str] = field(default_factory=list)
    guarantee_cap_inr: int | None = None
    pan_india: bool = False
    can_partner: bool = False

    # ---- helpers used by the rules ----
    def avg_turnover(self, last_fy_end: int, years: int = 3) -> tuple[int | None, list[int]]:
        fys = [y for y in range(last_fy_end - years + 1, last_fy_end + 1) if y in self.turnover]
        if not fys:
            return None, []
        return int(sum(self.turnover[y] for y in fys) / len(fys)), fys

    def age_years(self, on: date) -> float | None:
        if not self.incorporated:
            return None
        return (on - self.incorporated).days / 365.25

    def best_product(self, kind: str) -> Product | None:
        for p in self.products:
            if p.kind == kind:
                return p
        return self.products[0] if self.products else None

    def as_dict(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k != "lines"}
        return _jsonable(d)


def _jsonable(x):
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if hasattr(x, "__dict__"):
        return _jsonable(x.__dict__)
    return x


def _neg(text: str, word: str) -> bool:
    """True if `word` appears negated ('no X', 'not X', 'never X') in text."""
    return bool(re.search(rf"\b(no|not|never|without|none)\b[^.;]{{0,40}}{word}", text, re.I))


def load_profile(path: str) -> Profile:
    raw = open(path, encoding="utf-8").read()
    lines: dict[str, str] = {}
    current = None
    for ln in raw.splitlines():
        m = re.match(r"\s*-\s*\*\*(P\d+)\.\s*([^*]*)\*\*\s*(.*)", ln)
        if m:
            current = m.group(1)
            lines[current] = (m.group(2).strip() + " " + m.group(3).strip()).strip()
        elif current and re.match(r"\s+-\s+", ln):
            lines[current] += "\n" + ln.strip()[2:].strip()
    pr = Profile(lines=lines)
    get = lambda k: lines.get(k, "")

    # P1 company
    pr.incorporated = parse_date(re.search(r"Incorporated[^.\n]*", get("P1")).group(0)) \
        if re.search(r"Incorporated", get("P1")) else None
    # P2 startup
    p2 = get("P2")
    pr.startup = bool(re.search(r"recogni[sz]ed", p2, re.I)) and not _neg(p2, "recogni")
    m = re.search(r"valid till ([^.\n]+)", p2, re.I)
    pr.startup_valid_till = parse_date(m.group(1)) if m else None
    # P3 MSE
    p3 = get("P3")
    m = re.search(r"\b(micro|small|medium)\b", p3, re.I)
    # only micro and small enterprises get MSE benefits under the MSE procurement policy
    pr.mse = bool(m) and m.group(1).lower() in ("micro", "small") and not _neg(p3, "registered")
    pr.mse_class = m.group(1).lower() if m else None
    pr.manufacturer = bool(re.search(r"manufacturer", p3, re.I)) and not re.search(r"not a manufacturer", p3, re.I)
    # P4 turnover
    for m in re.finditer(r"FY\s*(\d{4})\s*-\s*(\d{2,4})\s*[:\-]?\s*(?:₹|Rs\.?|INR)\s*([\d.,]+)\s*(crore|cr|lakh|lac)?",
                         get("P4"), re.I):
        pr.turnover[int(m.group(1)) + 1] = inr(m.group(3), m.group(4))
    # P5 products
    for item in get("P5").split("\n")[1:]:
        code = re.match(r"([A-Z]{1,4}-[A-Z0-9]+)", item)
        if not code:
            continue
        low = item.lower()
        kind = "surveillance" if "surveil" in low else "mapping" if ("mapping" in low or "survey" in low) else "other"
        cat = re.search(r"\b(nano|micro|small|medium|large)\s+category", low)
        tc = re.search(r"type certificate:\s*(yes|no)", low)
        lc = re.search(r"local content\s*(\d+)\s*%", low)
        en = re.search(r"(\d+)\s*min", low)
        rg = re.search(r"([\d.]+)\s*km", low)
        pr.products.append(Product(code.group(1), item, kind, cat.group(1) if cat else None,
                                   (tc.group(1) == "yes") if tc else None,
                                   int(lc.group(1)) if lc else None,
                                   int(en.group(1)) if en else None,
                                   float(rg.group(1)) if rg else None))
    # P6 parts
    p6 = get("P6")
    if re.search(r"chinese", p6, re.I):
        pr.chinese_parts = not _neg(p6, "chinese")
    m = re.search(r"imported from ([A-Za-z ]+)", p6)
    pr.imported_parts = m.group(1).strip() if m else None
    # P7 LiDAR
    p7 = get("P7")
    pr.own_lidar = bool(re.search(r"lidar", p7, re.I)) and not _neg(p7, "lidar")
    pr.can_fit_bought_lidar = bool(re.search(r"can (fit|integrate|mount)", p7, re.I))
    # P8 services
    p8 = get("P8")
    first = p8.split(".")[0].lower()  # "Services: drone survey and inspection, ..."
    pr.services = [s for s in ("survey", "inspection", "mapping", "patrol", "photo", "video") if s in first]
    m = re.search(r"(\d+)\s+DGCA[- ]certified remote pilots", p8, re.I)
    pr.pilots = int(m.group(1)) if m else None
    pr.powerline_done = bool(re.search(r"power[- ]?line", p8, re.I)) and not _neg(p8, "power")
    pr.photo_video_done = bool(re.search(r"photo|video", p8, re.I)) and not _neg(p8, "photo")
    # P9 orders
    for item in get("P9").split("\n")[1:]:
        d = parse_date(item)
        if not d:
            continue
        after = item.split(":", 1)[1] if ":" in item else item
        parts = [x.strip() for x in after.split(",")]
        buyer = parts[0] if parts else ""
        qty = re.search(r"(\d+)\s*x\s*([A-Z]{1,4}-[A-Z0-9]+)", item)
        val = re.findall(r"(?:₹|Rs\.?)\s*([\d.,]+)\s*(crore|cr|lakh|lac)?", item)
        kind = "goods" if qty else "service"
        gov = bool(re.search(r"police|army|navy|air force|department|ministry|govt|government|state|municipal|psu|corporation",
                             buyer, re.I))
        pr.orders.append(Order(d, buyer, item, kind, int(qty.group(1)) if qty else None,
                               qty.group(2) if qty else None, inr(*val[-1]) if val else None, gov))
    # P10 will not do
    pr.will_not_do = [x.strip() for x in re.split(r";", get("P10").split(":", 1)[-1]) if x.strip()]
    # P11 guarantees
    m = re.search(r"(?:₹|Rs\.?)\s*([\d.,]+)\s*(crore|cr|lakh|lac)?", get("P11"))
    pr.guarantee_cap_inr = inr(m.group(1), m.group(2)) if m else None
    pr.pan_india = bool(re.search(r"anywhere in India|all over India|pan[- ]India", get("P12"), re.I))
    p13 = get("P13")
    pr.can_partner = bool(re.search(r"team|partner|consortium", p13, re.I)) and not re.search(r"cannot|can not|will not", p13, re.I)
    return pr
