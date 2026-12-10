"""Eligibility checks: every condition in the bid that could knock Nurture out, judged against the profile."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from .document import BidDoc
from .profile import Profile, fy_of
from .scope import Scope


@dataclass
class Knockout:
    condition: str
    evidence: list[dict]
    meets: str  # yes | no | unclear
    why: str
    profile_lines: list[str]
    hard: bool = True  # a "no" here disqualifies
    critical_unclear: bool = False  # an "unclear" here should stop a bid until answered
    key: str = ""
    short: str = ""  # one-line headline used by the app (not part of the schema output)
    category: str = ""

    def as_schema(self) -> dict:
        return {"condition": self.condition, "evidence": self.evidence, "nurture_meets_it": self.meets,
                "why": self.why + " [" + ", ".join(self.profile_lines) + "]" if self.profile_lines else self.why}


def lakh(n: int | float) -> str:
    return f"₹{n / 1e5:,.2f} lakh".replace(".00 lakh", " lakh")


def money_from_cell(v: str) -> int | None:
    m = re.search(r"([\d.,]+)\s*(Lakh|Crore|Cr)?", v or "", re.I)
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    u = (m.group(2) or "").lower()
    return int(round(n * (1e7 if u.startswith("cr") else 1e5 if u.startswith("lakh") else 1)))


def int_from(v: str) -> int | None:
    m = re.search(r"\d+(?:\.\d+)?", v or "")
    return int(float(m.group(0))) if m else None


def parse_dt(v: str) -> datetime | None:
    m = re.search(r"(\d{2})-(\d{2})-(\d{4})\s+(\d{2}):(\d{2})", v or "")
    return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), int(m.group(4)), int(m.group(5))) if m else None


@dataclass
class Context:
    doc: BidDoc
    pr: Profile
    scope: Scope
    as_of: date
    opening: date
    last_fy_end: int
    emd: int = 0
    emd_exempt: str = "unclear"
    est_value: int | None = None
    epbg_pct: float | None = None
    relax_mse: bool = False
    relax_startup: bool = False
    knockouts: list[Knockout] = field(default_factory=list)
    headline: str = ""
    category: str = ""
    headline_lines: list[str] = field(default_factory=list)

    @property
    def relaxed(self) -> bool:
        return (self.relax_mse and self.pr.mse) or (self.relax_startup and self.startup_valid)

    @property
    def startup_valid(self) -> bool:
        return self.pr.startup and (self.pr.startup_valid_till is None or self.pr.startup_valid_till >= self.opening)

    def relax_text(self) -> tuple[str, list[str]]:
        bits, lines = [], []
        if self.relax_mse and self.pr.mse:
            bits.append("MSE relaxation applies (Nurture is a Udyam-registered MSE)")
            lines.append("P3")
        if self.relax_startup and self.startup_valid:
            bits.append("startup relaxation applies (DPIIT startup, certificate valid on the opening date)")
            lines.append("P2")
        return "; ".join(bits), lines

    def add(self, k: Knockout):
        self.knockouts.append(k)


def yes_no(v: str | None) -> str:
    if not v:
        return "not stated"
    return "yes" if v.strip().lower().startswith("yes") else "no" if v.strip().lower().startswith("no") else "not stated"


def similar_orders(ctx: Context, kind: str | None = None) -> list:
    """Nurture's past government orders that count as 'same or similar' to what this bid buys."""
    sc, pr = ctx.scope, ctx.pr
    if sc.category in ("outside", "forbidden"):
        return []
    out = []
    for o in pr.orders:
        if not o.government:
            continue
        if sc.kind == "goods" and o.kind == "goods":
            out.append(o)
        elif sc.kind == "service" and o.kind == "service":
            if re.search(r"photo|video", sc.summary, re.I) and not re.search(r"photo|video", o.text, re.I):
                continue
            out.append(o)
    return out


def check_all(ctx: Context) -> list[Knockout]:
    doc, pr, sc = ctx.doc, ctx.pr, ctx.scope

    # ---- scope itself ----
    if sc.category == "forbidden":
        c = doc.cell("item_category")
        ctx.add(Knockout("What is being bought is a weapon / counter-drone system", doc.cell_evidence("item_category"),
                         "no", sc.reasons[0][0], ["P10"], key="scope"))
    elif sc.category == "outside":
        ctx.add(Knockout("The bid buys items Nurture does not make or services it does not do",
                         doc.cell_evidence("item_category"), "no", sc.reasons[0][0] if sc.reasons else "",
                         sorted({l for r in sc.reasons for l in r[1]}), key="scope"))

    # ---- bidder turnover ----
    c = doc.cell("bidder_turnover")
    if c:
        req = money_from_cell(c.value)
        avg, fys = pr.avg_turnover(ctx.last_fy_end)
        rt, rl = ctx.relax_text()
        fy_txt = ", ".join(f"FY{y - 1}-{str(y)[2:]}" for y in fys)
        if ctx.relaxed:
            meets, why = "yes", f"{rt}, so the turnover criterion is relaxed. (Average turnover {lakh(avg or 0)} over {fy_txt} anyway.)"
        elif avg is None:
            meets, why = "unclear", "Turnover for the relevant years is not in the profile."
        else:
            meets = "yes" if avg >= req else "no"
            why = (f"Needs an average of {lakh(req)}; Nurture's average over {fy_txt} (the completed years since "
                   f"incorporation, as the bid allows) is {lakh(avg)}. No MSE/startup relaxation in this bid.")
        ctx.add(Knockout(f"Minimum average annual turnover of the bidder: {c.value}", doc.cell_evidence("bidder_turnover"),
                         meets, why, ["P4", "P1"] + rl, key="bidder_turnover"))

    # ---- OEM turnover ----
    c = doc.cell("oem_turnover")
    if c:
        req = money_from_cell(c.value)
        avg, fys = pr.avg_turnover(ctx.last_fy_end)
        rt, rl = ctx.relax_text()
        nurture_is_oem = sc.category in ("own", "partial") and sc.kind == "goods" and pr.manufacturer
        if not nurture_is_oem:
            meets, why, lines = "unclear", "Nurture would not be the OEM of these products, so this depends on other makers.", ["P5", "P10"]
        elif ctx.relaxed:
            meets, why, lines = "yes", f"{rt}; the bid relaxes OEM turnover too when the bidder is itself the MSE/startup OEM of the offered product.", ["P4"] + rl + ["P5"]
        else:
            meets = "yes" if avg and avg >= req else "no"
            why = (f"Nurture is the OEM (it makes the drone), so its own turnover counts: average {lakh(avg or 0)} "
                   f"against {lakh(req)} required. No MSE/startup relaxation in this bid.")
            lines = ["P4", "P5"]
        ctx.add(Knockout(f"OEM average turnover (last 3 years): {c.value}", doc.cell_evidence("oem_turnover"),
                         meets, why, lines, key="oem_turnover"))

    # ---- years of experience ----
    c = doc.cell("years_experience")
    if c:
        n = int_from(c.value)
        rt, rl = ctx.relax_text()
        orders = similar_orders(ctx)
        window = range(ctx.last_fy_end - n + 1, ctx.last_fy_end + 1)
        fys = sorted({fy_of(o.when) for o in orders if fy_of(o.when) in window})
        age = pr.age_years(ctx.opening) or 0
        fy_txt = ", ".join(f"FY{y - 1}-{str(y)[2:]}" for y in fys) or "none"
        if ctx.relaxed:
            meets, why = "yes", f"{rt}, so the experience criterion is relaxed."
        elif age < n:
            meets, why = "no", (f"Needs {n} years; Nurture was incorporated on {pr.incorporated:%d %b %Y}, about "
                                 f"{age:.1f} years before bid opening. No MSE/startup relaxation in this bid.")
        else:
            meets = "yes" if len(fys) >= n else "no"
            why = (f"Needs same/similar supplies to government in each of {n} financial years; Nurture's similar "
                   f"government orders fall in {fy_txt} ({len(fys)} of {n}). No MSE/startup relaxation in this bid.")
        ctx.add(Knockout(f"Years of past experience required: {c.value}", doc.cell_evidence("years_experience"),
                         meets, why, ["P1", "P9"] + (["P8"] if sc.kind == "service" else []) + rl, key="experience"))

    # ---- past performance ----
    c = doc.cell("past_performance")
    if c:
        pct = int_from(c.value)
        qty = int_from(doc.cell("total_quantity").value) if doc.cell("total_quantity") else None
        orders = similar_orders(ctx)
        window = range(ctx.last_fy_end - 2, ctx.last_fy_end + 1)
        per_fy: dict[int, int] = {}
        for o in orders:
            if o.quantity and fy_of(o.when) in window:
                per_fy[fy_of(o.when)] = per_fy.get(fy_of(o.when), 0) + o.quantity
        best = max(per_fy.values(), default=0)
        if qty and sc.kind == "goods":
            need = math.ceil(qty * pct / 100)
            meets = "yes" if best >= need else "no"
            why = (f"Needs {pct}% of {qty} = {need} unit(s) of same/similar products supplied to government in one of the last "
                   f"3 financial years; Nurture's best year is {best} drones. This criterion is not relaxed for MSEs/startups.")
            if sc.category in ("outside", "forbidden"):
                meets, why = "no", f"Needs past supply of {pct}% of these same/similar products ({need} units); Nurture has supplied only its own drones."
        else:
            meets, why = "unclear", f"Needs past supply covering {pct}% of the bid; the bid quantity/value basis is unclear."
        ev = doc.cell_evidence("past_performance")
        h = doc.first(r"Past Performance: The Bidder or its OEM")
        if h:
            ev.append({"page": h.page, "quote": h.quote})
        ctx.add(Knockout(f"Past performance: {c.value} of bid quantity", ev, meets, why, ["P9", "P5"], key="past_performance"))

    project_value_checks(ctx)
    emd_and_pbg(ctx)
    local_content(ctx)
    other_conditions(ctx)
    for k in ctx.knockouts:
        add_headline(ctx, k)
    return ctx.knockouts


CATEGORY = {
    "bidder_turnover": "Turnover too low", "oem_turnover": "OEM turnover too low", "experience": "Not enough experience",
    "past_performance": "Past supplies too small", "project_value": "No past work of the required value",
    "project_value_abs": "No past work of the required value", "emd": "Guarantee above limit",
    "epbg": "Guarantee above limit", "local_content": "Local content too low", "lc_pct": "Local content too low",
    "pplc": "Local content too low", "stale": "Bid date has passed", "attachments": "Missing information",
}


def add_headline(ctx: Context, k: Knockout) -> None:
    pr = ctx.pr
    k.category = CATEGORY.get(k.key, "Other condition")
    nums = [x for x in re.findall(r"₹[\d,.]+ (?:lakh|crore)", k.why)]
    if k.meets == "no":
        if k.key in ("bidder_turnover", "oem_turnover") and len(nums) >= 2:
            what = "OEM turnover" if k.key == "oem_turnover" else "average turnover"
            req, have = (nums[1], nums[0]) if k.key == "bidder_turnover" and "Needs an average of" not in k.why else (nums[0], nums[1])
            if k.key == "oem_turnover":
                have, req = nums[0], nums[1]
            k.short = f"Needs {req} {what}; Nurture averages {have}"
        elif k.key == "experience":
            m = re.search(r"Needs (\d+) years.*?about ([\d.]+) years", k.why)
            m2 = re.search(r"in each of (\d+) financial years.*?\((\d+) of", k.why)
            k.short = (f"Needs {m.group(1)} years of experience; Nurture is about {m.group(2)} years old" if m else
                       f"Needs government supplies in {m2.group(1)} financial years; Nurture has {m2.group(2)}" if m2 else k.condition)
        elif k.key == "past_performance":
            k.short = "Not enough past supplies of the same product"
        elif k.key in ("project_value", "project_value_abs"):
            k.short = "No past work of the type and value the bid requires"
        elif k.key in ("emd", "epbg"):
            approx = "at least " if "This is an estimate" in k.why else ""
            amt = nums[-2] if k.key == "epbg" and "estimate" in k.why.lower() and len(nums) >= 2 else (nums[-2] if len(nums) >= 2 else "")
            if k.key == "epbg" and "estimated value =" in k.why:
                amt = re.search(r"= (₹[\d,.]+ lakh);", k.why).group(1) if re.search(r"= (₹[\d,.]+ lakh);", k.why) else amt
            label = "Performance guarantee" if k.key == "epbg" else "EMD"
            k.short = f"{label} of {approx}{amt} is above Nurture's {lakh(pr.guarantee_cap_inr or 0)} limit"
        elif k.key in ("lc_pct", "local_content"):
            m = re.search(r"asks for (\d+)% local content; (\S+) has (\d+)%", k.why)
            k.short = f"Needs {m.group(1)}% local content; {m.group(2)} has {m.group(3)}%" if m else "Local content too low"
        elif k.key == "scope":
            k.short = ""  # filled from the scope reasons
        else:
            k.short = k.condition
    elif k.meets == "unclear":
        k.short = ("Bid end date has passed; check GeM for an extension" if k.key == "stale"
                   else f"Unresolved: {k.condition[0].lower() + k.condition[1:]}")


def project_value_checks(ctx: Context):
    doc, pr = ctx.doc, ctx.pr
    orders = similar_orders(ctx)
    vals = sorted([o.value_inr for o in orders if o.value_inr], reverse=True)

    def can(counts_amounts: list[tuple[int, int]]) -> bool:
        return any(len([v for v in vals if v >= amt]) >= cnt for cnt, amt in counts_amounts)

    word = {"one": 1, "single": 1, "two": 2, "three": 3}
    # (a) "Single order of at least 35% of estimated bid value" style
    hits = doc.search(r"(single|one|two|three) (?:similar )?(?:completed )?(?:orders?|services?|works?)[^.]{0,40}?"
                      r"(?:of at least|costing not less than the amount equal to|not less than)\s*(\d+)\s*%")
    if hits:
        opts = [(word[h.match.group(1).lower()], int(h.match.group(2))) for h in hits]
        ev = [{"page": h.page, "quote": h.quote} for h in hits[:3]]
        if ctx.est_value:
            amts = [(c, int(ctx.est_value * p / 100)) for c, p in opts]
            meets = "yes" if can(amts) else "no"
            why = ("Options: " + "; ".join(f"{c} order(s) of {lakh(a)}+" for c, a in amts) +
                   f". Nurture's similar government orders: {', '.join(lakh(v) for v in vals) or 'none'}.")
        else:
            meets = "no" if not vals else "unclear"
            why = ("Thresholds are a % of the estimated bid value, which this document does not state. "
                   + ("Nurture has no same/similar orders to offer." if not vals else
                      f"Nurture's similar orders: {', '.join(lakh(v) for v in vals)}."))
        ctx.add(Knockout("Past project experience: " + "; or ".join(f"{c} order(s) of at least {p}% of estimated value"
                                                                     for c, p in opts),
                         ev, meets, why, ["P9", "P8"], key="project_value"))
    # (b) absolute rupee thresholds, e.g. "One work of Executed value not less than Rs.26,93,232/-"
    hits = doc.search(r"(one|two|three) works? of executed value (?:each )?not less than Rs\.?\s*([\d,]+)")
    if hits:
        opts = [(word[h.match.group(1).lower()], int(h.match.group(2).replace(",", ""))) for h in hits]
        meets = "yes" if can(opts) else "no"
        why = ("Options: " + "; ".join(f"{c} work(s) of {lakh(a)}+" for c, a in opts) +
               f". Nurture's same/similar executed work: {', '.join(lakh(v) for v in vals) or 'none'}"
               + (" (its only survey order is not photography/videography)." if not vals else "."))
        what = doc.first(r"should have successfully executed[^.]{0,160}")
        ev = ([{"page": what.page, "quote": what.quote}] if what else []) + [{"page": h.page, "quote": h.quote} for h in hits[:3]]
        ctx.add(Knockout("Executed similar work of a minimum value: " +
                         "; or ".join(f"{c} work(s) of at least {lakh(a)}" for c, a in opts),
                         ev, meets, why, ["P8", "P9"], key="project_value_abs"))


def emd_and_pbg(ctx: Context):
    doc, pr, sc = ctx.doc, ctx.pr, ctx.scope
    cap = pr.guarantee_cap_inr
    exempt_hit = doc.first(r"Under MSE category, only manufacturers for goods and Service Providers for Services are eligible for exemption from EMD")
    if ctx.emd > 0:
        if ctx.emd_exempt == "yes":
            meets, why = "yes", (f"EMD is {lakh(ctx.emd)}, but Nurture is exempt: an MSE "
                                 f"{'manufacturer of the offered goods' if sc.kind == 'goods' else 'provider of the offered service'}.")
        elif cap is not None and ctx.emd <= cap:
            meets, why = "yes", f"EMD {lakh(ctx.emd)} is within Nurture's guarantee limit of {lakh(cap)}."
        elif cap is not None:
            meets, why = "no", f"EMD {lakh(ctx.emd)} is more than Nurture's guarantee limit of {lakh(cap)}, and the MSE exemption does not clearly apply."
        else:
            meets, why = "unclear", "Guarantee limit not in profile."
        ev = doc.cell_evidence("emd_amount") + ([{"page": exempt_hit.page, "quote": exempt_hit.quote}] if exempt_hit else [])
        ctx.add(Knockout(f"Earnest money deposit (EMD) of {lakh(ctx.emd)}", ev, meets, why, ["P11", "P3", "P2"], key="emd"))

    if ctx.epbg_pct:
        pct = ctx.epbg_pct
        ev = doc.cell_evidence("epbg_percent")
        emd_load = 0 if ctx.emd_exempt == "yes" else ctx.emd
        if ctx.est_value:
            pbg = ctx.est_value * pct / 100
            ev += doc.cell_evidence("estimated_value")
            total = pbg + emd_load
            meets = "yes" if cap and total <= cap else "no" if cap else "unclear"
            why = (f"Performance guarantee = {pct:g}% of the {lakh(ctx.est_value)} estimated value = {lakh(pbg)}"
                   + (f", plus EMD {lakh(emd_load)}" if emd_load else "") +
                   f"; Nurture can put up at most {lakh(cap or 0)} in guarantees at a time. MSE status does not waive the performance guarantee.")
        elif ctx.emd > 0:
            lo, hi = ctx.emd * pct / 5, ctx.emd * pct / 2
            if cap and lo + emd_load > cap:
                meets = "no"
                why = (f"The bid gives no estimated value. Government EMD is normally 2-5% of the estimated value (GFR rule 170), "
                       f"so an EMD of {lakh(ctx.emd)} implies a value of at least {lakh(ctx.emd * 20)} and a {pct:g}% performance "
                       f"guarantee of at least {lakh(lo)}: above Nurture's {lakh(cap)} limit. This is an estimate; confirm the value.")
            elif cap and hi + emd_load <= cap:
                meets = "yes"
                why = (f"No estimated value given; using the usual 2-5% EMD rule the {pct:g}% guarantee would be about "
                       f"{lakh(lo)}-{lakh(hi)}, within Nurture's {lakh(cap)} limit. Estimate only.")
            else:
                meets = "unclear"
                why = (f"No estimated value given; using the usual 2-5% EMD rule the {pct:g}% guarantee would be about "
                       f"{lakh(lo)}-{lakh(hi)}, against Nurture's {lakh(cap or 0)} limit. Confirm the contract value.")
        else:
            meets, why = "unclear", "No estimated value or EMD to size the performance guarantee."
        ctx.add(Knockout(f"Performance security (ePBG) of {pct:g}% of contract value", ev, meets, why, ["P11"],
                         critical_unclear=(meets == "unclear"), key="epbg"))


def local_content(ctx: Context):
    doc, pr, sc = ctx.doc, ctx.pr, ctx.scope
    c = doc.cell("class12_only")
    prod = next((p for p in pr.products if p.code == sc.product), None)
    if c and yes_no(c.value) == "yes":
        if prod and prod.local_content is not None:
            cls = "Class-I" if prod.local_content >= 50 else "Class-II" if prod.local_content > 20 else "non-local"
            meets = "yes" if prod.local_content > 20 else "no"
            why = f"{prod.code} has {prod.local_content}% local content, so it is a {cls} local supplier."
            if sc.partner_need and "lidar" in sc.partner_need.lower():
                meets, why = "unclear", why + " A bought LiDAR sensor would lower the share; recheck the figure for the full system."
            lines = ["P5", "P6"]
        else:
            meets, why, lines = "unclear", "Local content of the products Nurture would offer is not in the profile (they are not Nurture products).", ["P5", "P10"]
        ctx.add(Knockout("Only Class-I / Class-II local suppliers (Make in India) may bid", doc.cell_evidence("class12_only"),
                         meets, why, lines, key="local_content"))
    h = doc.first(r"Local Content less than or equal to 20% will be treated as")
    if h:
        lc = prod.local_content if prod else None
        ctx.add(Knockout("Local content of 20% or less counts as a non-local supplier (PPLC policy)",
                         [{"page": h.page, "quote": h.quote}],
                         "yes" if lc and lc > 20 else "unclear",
                         f"{prod.code} has {lc}% local content." if lc else "No Nurture product fits this bid.",
                         ["P5"], key="pplc"))


PROCEDURAL = [
    (r"liable to be rejected if they don't upload any of the certificates / documents sought",
     "All certificates and documents asked for in the bid, ATC and corrigenda must be uploaded, or the offer is rejected",
     "yes", "A paperwork step Nurture can meet if every document is uploaded."),
    (r"In case of any unexplained mismatch of technical parameters, the bid is liable for rejection",
     "Uploaded data sheet must match the offered specifications, or the bid is rejected",
     "yes", "Nurture makes the product and can supply a matching data sheet."),
    (r"having matching/common IP a ?ddress of Bidders shall be outrightly rejected|matching/common IP",
     "Bids from a matching/common IP address are rejected", "yes", "Nurture submits on its own."),
    (r"all bidders are advi ?sed not to mention any price element\(s\) in the technical bid",
     "No price in the technical bid, or the offer is rejected as non-responsive", "yes", "A paperwork step."),
    (r"Bidder financial standing: The bidder should not be under liquidation",
     "Bidder must not be under liquidation, receivership or bankruptcy (undertaking needed)", "yes",
     "Nothing in the profile suggests this; Nurture is an operating company with growing turnover (assumption)."),
]
BOILERPLATE = r"GeM reserves the right|Inclusion of disqualification criteria related to suspension|treated as null & void|shall be outrightly rejected and shall not be consid|price element|liable to be rejected if they don't upload|unexplained mismatch"


def _add_hit(ctx, key, pattern, condition, meets, why, lines, hard=True, critical=False, max_len=320):
    h = ctx.doc.first(pattern, max_len=max_len)
    if h:
        ctx.add(Knockout(condition, [{"page": h.page, "quote": h.quote}], meets, why, lines, hard=hard,
                         critical_unclear=critical, key=key))
    return h


def other_conditions(ctx: Context):
    doc, pr, sc = ctx.doc, ctx.pr, ctx.scope
    own = sc.category in ("own", "partial")
    prod = next((p for p in pr.products if p.code == sc.product), None)

    # bid end date already passed?
    c = doc.cell("bid_end")
    end = parse_dt(c.value) if c else None
    if end and end.date() < ctx.as_of:
        ctx.add(Knockout("Bid must be submitted before the bid end date", doc.cell_evidence("bid_end"), "unclear",
                         f"The bid end date {end:%d %b %Y} is before {ctx.as_of:%d %b %Y}, when this was checked. The bid may be "
                         f"closed, or extended by a corrigendum that is not in this PDF. Check the live bid on GeM.",
                         ["P12"], critical_unclear=True, key="stale"))

    # specs / criteria kept in attachments that are not in the PDF
    att = doc.search(r"(Buyer uploaded ATC document Click here to view the file|Buyer Specification Document|"
                     r"Project Experience and Qualifying Criteria Requirement:\s*\S+\.pdf|Scope of Work:\s*\S+\.pdf|"
                     r"File Attachment Click here to view the file|ATTACHED AS TECH SPECIFICATION DOCUMENT)", max_len=160)
    if att and own:
        seen, ev = set(), []
        for h in att:
            if h.match.group(0)[:20] not in seen:
                seen.add(h.match.group(0)[:20])
                ev.append({"page": h.page, "quote": h.match.group(0)})
        if any(re.search(r"Qualifying Criteria|Experience", e["quote"]) for e in ev):
            ev.sort(key=lambda e: not re.search(r"Qualifying Criteria|Experience", e["quote"]))
        ctx.add(Knockout("Technical specification and/or extra buyer terms are in attachments that are not part of this PDF",
                         ev[:4], "unclear",
                         "Specs, scope or qualifying criteria in those files could add conditions this analysis cannot see. Download them from GeM before bidding.",
                         ["P5", "P8"], hard=False,
                         critical_unclear=(sc.unclear != [] or any(re.search(r"Qualifying Criteria|Experience", e["quote"]) for e in ev)),
                         key="attachments"))

    if own and sc.kind == "goods":
        _add_hit(ctx, "sample", r"Failure to provide a sample for technical evaluation[^.]*",
                 "A sample must be provided for technical evaluation; no sample means disqualification",
                 "yes", f"Nurture makes its own drones ({sc.product}) and can provide a sample.", ["P5"], hard=False)
        _add_hit(ctx, "trial", r"mandatorily required to demonstrate the performance[^.]*",
                 "Mandatory field trial / demonstration of the offered drone at the buyer's location",
                 "unclear" if sc.partner_need else "yes",
                 "Nurture can deliver and fly anywhere in India" +
                 (", but the trial includes live LiDAR data capture, which depends on the LiDAR partner." if sc.partner_need else "."),
                 ["P12", "P7"] if sc.partner_need else ["P12"], hard=False)
    _add_hit(ctx, "iso", r"ISO 9001: The bidder or the OEM of the offered products must have ISO 9001 certification",
             "Bidder or OEM must hold ISO 9001 certification", "unclear",
             "The profile does not say whether Nurture holds ISO 9001.", ["P1", "P5"], hard=False, critical=own)
    _add_hit(ctx, "networth", r"Net Worth of the OEM should be positive[^.]*", "OEM net worth must be positive",
             "unclear", "The profile gives turnover but not net worth.", ["P4"], hard=False)
    _add_hit(ctx, "bis", r"upload, along with the bid, all relevant certificates such as BIS licence[^.]*",
             "BIS licence / type test / approval certificates as per product specification",
             "unclear" if own else "no",
             ("The profile lists DGCA type certificates for its drones but no BIS or lab test certificates."
              if own else "These would have to come from the other makers' products; Nurture does not resell (P10)."),
             ["P5"] if own else ["P5", "P10"], hard=not own)
    tc = doc.first(r"type certificat\w*[^.]{0,120}(DGCA|Directorate General of Civil Aviation)|(DGCA|Directorate General of Civil Aviation)[^.]{0,80}type certificat")
    if tc:
        ok = prod.type_certificate if prod else None
        ctx.add(Knockout("Drone must have a DGCA type certificate", [{"page": tc.page, "quote": tc.quote}],
                         "yes" if ok else "unclear", f"{prod.code} has a DGCA type certificate." if ok else "Not clear which product fits.",
                         ["P5"], key="dgca"))
    ch = doc.first(r"\b(Chinese|China)\b")
    if ch:
        ctx.add(Knockout("Restriction on Chinese components / origin", [{"page": ch.page, "quote": ch.quote}],
                         "yes" if pr.chinese_parts is False else "unclear",
                         "Nurture's drones have no Chinese parts." if pr.chinese_parts is False else "Not stated.", ["P6"], key="china"))
    _add_hit(ctx, "land_border", r"any bidder from a country which shares a land border with India will be eligible to bid in this tender only if[^.]*",
             "Bidders from countries sharing a land border with India need registration with the Competent Authority",
             "yes", "Nurture is an Indian company (Gurugram) with no Chinese parts.", ["P1", "P6"], hard=False)
    if own and sc.kind == "goods":
        _add_hit(ctx, "imported", r"IMPORTED PRODUCTS: In case of imported products[^.]*",
                 "Imported products need the OEM or its authorised seller to have an office in India",
                 "yes", "Nurture is the Indian OEM; only motors are imported (from Taiwan), the drone is made by Nurture.",
                 ["P1", "P5", "P6"], hard=False)
    _add_hit(ctx, "service_centre", r"Bidder/OEM must have a Functional Service Centre in the State of each[^.]*",
             "Functional service centre in the state of each consignee (or set one up within 30 days of award)",
             "unclear", "The profile says Nurture can deliver and fly anywhere in India, not whether it has service centres.",
             ["P12"], hard=False)
    # local content % demanded in the buyer's own text (e.g. "declaring the local content 100%")
    for h in doc.search(r"local content\s*(?:of\s*)?(?:at least\s*|minimum\s*|min\.?\s*)?(\d{2,3})\s*%", max_len=260):
        need = int(h.match.group(1))
        if need in (20,) or re.search(r"less than or equal to", h.quote):
            continue
        lc = prod.local_content if prod else None
        if lc is None:
            meets, why = "unclear", "No Nurture product fits this bid, so its local content is unknown."
        else:
            meets = "yes" if lc >= need else "no"
            why = f"The bid asks for {need}% local content; {prod.code} has {lc}% (motors are imported from {pr.imported_parts or 'abroad'})."
        ctx.add(Knockout(f"Local content of at least {need}% must be certified", [{"page": h.page, "quote": h.quote}],
                         meets, why, ["P5", "P6"], key="lc_pct"))
        break
    alt = doc.first(r"altitude of (\d[\d,]*)\s*(?:m|meters|metres)\b[^.]{0,40}")
    if alt and own:
        ctx.add(Knockout(f"Drone must operate at {alt.match.group(1)} m above sea level", [{"page": alt.page, "quote": alt.quote}],
                         "unclear", "The profile gives flight time and range but no altitude ceiling for Nurture's drones.",
                         ["P5"], hard=False, critical_unclear=True, key="altitude"))
    for pat, cond, meets, why in (PROCEDURAL if own else []):
        _add_hit(ctx, "procedural", pat, cond, meets, why, ["P1"], hard=False)
    known = {e["quote"] for k in ctx.knockouts for e in k.evidence}
    for h in doc.search(r"(disqualif\w*|shall be rejected|will be rejected|result in re ?jection|liable for rejection|not be eligible)"):
        if (len(h.quote) < 60 or h.quote.startswith('Otherwise') or re.search(BOILERPLATE + r"|field trial", h.quote, re.I)
                or any(h.quote in q or q in h.quote for q in known)):
            continue
        known.add(h.quote)
        ctx.add(Knockout("Other disqualifying condition: " + h.quote[:140], [{"page": h.page, "quote": h.quote}],
                         "unclear", "Read this clause against the full specification; the profile does not settle it.",
                         ["P5", "P8"], hard=False, key="other"))
    sub = doc.first(r"The Seller shall not sub-contract the Contract in whole or part to any entity without obtaining the prior written consent of buyer")
    consort = doc.first(r"\b(consortium|joint venture)\b[^.]{0,160}")
    if sc.partner_need:
        if consort:
            ok = not re.search(r"not (be )?(allowed|permitted|accepted)", consort.quote, re.I)
            ctx.add(Knockout("Consortium / joint venture terms", [{"page": consort.page, "quote": consort.quote}],
                             "yes" if ok else "no", "Nurture can team with another firm if the bid allows it.", ["P13"], key="partner"))
        elif sub:
            ctx.add(Knockout("Sub-contracting only with the buyer's prior written consent", [{"page": sub.page, "quote": sub.quote}],
                             "unclear", f"Nurture needs {sc.partner_need}; sub-contracting needs the buyer's written consent.",
                             ["P13"], hard=False, key="partner"))
