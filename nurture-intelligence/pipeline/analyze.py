"""Turn one bid PDF + the profile into the schema.json output."""
from __future__ import annotations

import re
from datetime import date

from .document import BidDoc
from .profile import Profile, fy_of
from .rules import Context, Knockout, check_all, int_from, lakh, money_from_cell, parse_dt, yes_no
from .scope import classify


def F(value, evidence, note: str | None = None) -> dict:
    d = {"value": value, "evidence": evidence}
    if note:
        d["note"] = note
    return d


def extract(doc: BidDoc, pr: Profile, as_of: date) -> tuple[dict, Context]:
    sc = classify(doc, pr)
    end_dt = parse_dt(doc.cell("bid_end").value) if doc.cell("bid_end") else None
    open_dt = parse_dt(doc.cell("bid_opening").value) if doc.cell("bid_opening") else end_dt
    opening = (open_dt or end_dt).date() if (open_dt or end_dt) else as_of
    ctx = Context(doc, pr, sc, as_of, opening, fy_of(opening) - 1)

    out: dict = {}
    # bid number
    out["bid_number"] = F(doc.bid_number, [{"page": doc.bid_number_page, "quote": doc.bid_number_quote}] if doc.bid_number else [],
                          None if doc.bid_number else "Bid number not found.")

    # what is being bought
    ev = doc.cell_evidence("item_category")
    out["what_is_being_bought"] = F(sc.summary, ev,
                                    "Summary written from the item category; the keyword tag 'drone' was not trusted on its own."
                                    + (f" Note: {'; '.join(sc.unclear)}." if sc.unclear else ""))

    # buyer
    parts, ev, skipped = [], [], []
    for k in ("ministry", "department", "organisation"):
        c = doc.cell(k)
        if c and c.value in parts:
            continue
        if c and c.value.strip().lower() not in ("n/a", "na", "n.a.", "***********"):
            parts.append(c.value)
            ev += doc.cell_evidence(k)
        elif c:
            skipped.append(f"{k} is '{c.value}'")
    note = None
    if skipped and doc.cell("office") and doc.cell("office").value.strip("*"):
        parts.append(doc.cell("office").value)
        ev += doc.cell_evidence("office")
        note = "; ".join(skipped) + ", so the office name is added."
    out["buyer"] = F(" / ".join(parts) or None, ev, note)

    # bid end
    if end_dt:
        notes = []
        ext = doc.first(r"Number of days for which Bid would be auto-extended\s*(\d+)")
        cnt = doc.first(r"Number of Auto Extension count\s*(\d+)")
        if ext and cnt:
            notes.append(f"GeM can auto-extend by {ext.match.group(1)} days up to {cnt.match.group(1)} time(s) if too few bids arrive, "
                         "and a corrigendum can change the date; check the live bid.")
        if end_dt.date() < as_of:
            notes.insert(0, f"OUT OF DATE: this date has passed (checked on {as_of:%d %b %Y}); the bid was published "
                            f"{doc.dated or 'earlier'} and may since have been extended or closed.")
        out["bid_end"] = F(end_dt.strftime("%Y-%m-%d %H:%M"), doc.cell_evidence("bid_end"), " ".join(notes) or None)
    else:
        out["bid_end"] = F(None, [], "Bid end date not found.")

    # quantity or contract period
    opt = doc.first(r"OPTION CLAUSE[^.]*?(\d+)\s*(?:percent|%)")
    opt_note = (f"Option clause: the buyer may change this by up to {opt.match.group(1)}%." if opt else None)
    if sc.kind == "service" and doc.cell("contract_period"):
        ev = doc.cell_evidence("contract_period") + ([{"page": opt.page, "quote": opt.quote}] if opt else [])
        out["quantity_or_contract_period"] = F(doc.cell("contract_period").value, ev, opt_note)
    elif doc.cell("total_quantity"):
        q = int_from(doc.cell("total_quantity").value)
        ev = doc.cell_evidence("total_quantity", str(q)) + ([{"page": opt.page, "quote": opt.quote}] if opt else [])
        n = []
        if sc.category == "outside" and "bundle" in sc.summary:
            n.append("Total across all items in the bundle.")
        if opt_note:
            n.append(opt_note)
        out["quantity_or_contract_period"] = F(q, ev, " ".join(n) or None)
    else:
        out["quantity_or_contract_period"] = F(None, [], "Neither total quantity nor contract period found.")

    # estimated value
    c = doc.cell("estimated_value")
    if c and int_from(c.value):
        ctx.est_value = int(re.search(r"\d+", c.value.replace(",", "")).group(0))
        out["estimated_bid_value_inr"] = F(ctx.est_value, doc.cell_evidence("estimated_value", str(ctx.est_value)),
                                           "Declared by the buyer for guidance on EMD and eligibility only.")
    else:
        out["estimated_bid_value_inr"] = F(None, [], "The document does not state an estimated bid value.")

    # EMD
    c = doc.cell("emd_amount")
    if c and int_from(c.value) is not None:
        ctx.emd = int(re.search(r"\d+", c.value.replace(",", "")).group(0))
        out["emd_amount_inr"] = F(ctx.emd, doc.cell_evidence("emd_amount", str(ctx.emd)))
    else:
        ctx.emd = 0
        h = doc.first(r"EMD[^.]{0,80}(not required|exempt|No)")
        out["emd_amount_inr"] = F(0, [{"page": h.page, "quote": h.quote}] if h else [],
                                  "No EMD amount in the document; taken as 0.")

    # EMD exemption for Nurture
    exempt_hit = doc.first(r"Under MSE category, only manufacturers for goods and Service Providers for Services are eligible for exemption from EMD")
    ev = [{"page": exempt_hit.page, "quote": exempt_hit.quote}] if exempt_hit else []
    if ctx.emd == 0:
        ctx.emd_exempt, note = "yes", "No EMD is asked, so nothing to exempt."
    elif sc.category in ("forbidden", "outside") and sc.kind == "goods":
        ctx.emd_exempt = "unclear"
        note = ("Nurture would not be the manufacturer here, so the MSE route (manufacturers only, traders excluded) does not apply. "
                "DPIIT startups are exempt under GeM GTC, but this document does not say so. [P2, P3, P10]")
        if sc.category == "forbidden":
            note = "Nurture would not make this item, so the MSE manufacturer exemption would not apply; and the item is outside its business anyway. [P3, P10]"
    elif sc.kind == "goods" and pr.mse and pr.manufacturer:
        ctx.emd_exempt, note = "yes", "Nurture is a Udyam-registered micro enterprise and the manufacturer (OEM) of the drone it would offer. [P3, P5]"
    elif sc.kind == "service" and pr.mse and sc.category in ("own", "partial"):
        ctx.emd_exempt, note = "yes", "Nurture is a Udyam-registered micro enterprise and would be the service provider. [P3, P8]"
    elif sc.kind == "service" and pr.mse:
        ctx.emd_exempt, note = "unclear", ("Nurture is an MSE service provider in general, but not of this kind of service. [P3, P8]")
    else:
        ctx.emd_exempt, note = "no", "Nurture does not meet the MSE exemption conditions in this bid. [P3]"
    out["nurture_emd_exempt"] = F(ctx.emd_exempt, ev, note)

    # turnover, experience, past performance
    c = doc.cell("bidder_turnover")
    out["bidder_min_avg_turnover_inr"] = F(money_from_cell(c.value), doc.cell_evidence("bidder_turnover"),
                                           f"Stated as '{c.value}'.") if c else \
        F(None, [], "No bidder turnover criterion in this document.")
    c = doc.cell("oem_turnover")
    out["oem_min_avg_turnover_inr"] = F(money_from_cell(c.value), doc.cell_evidence("oem_turnover"),
                                        f"Stated as '{c.value}'.") if c else \
        F(None, [], "No OEM turnover criterion in this document.")
    c = doc.cell("years_experience")
    if c:
        out["years_of_experience_required"] = F(int_from(c.value), doc.cell_evidence("years_experience"))
    else:
        h = doc.first(r"should have (?:regularly, )?manufactured and supplied same or similar Category Products to any Central / State Govt Organization / PSU for (\d+) years")
        out["years_of_experience_required"] = F(int(h.match.group(1)) if h else None,
                                                [{"page": h.page, "quote": h.quote}] if h else [],
                                                None if h else "No years-of-experience filter in the bid details.")
    c = doc.cell("past_performance")
    out["past_performance_percent"] = F(int_from(c.value), doc.cell_evidence("past_performance")) if c else \
        F(None, [], "No past performance % in the bid details. Any value-based project experience rule is listed under knockout_conditions.")

    for key, field in (("mse_relaxation", "mse_exemption_experience_turnover"),
                       ("startup_relaxation", "startup_exemption_experience_turnover")):
        c = doc.cell(key)
        v = yes_no(c.value if c else None)
        note = None
        if c and "|" in c.value:
            note = f"Stated as '{c.value}' (full relaxation)."
        out[field] = F(v, doc.cell_evidence(key, c.value.split(" Experience Criteria")[0]) if c else [],
                       note if c else "Not stated in the document.")
        if key == "mse_relaxation":
            ctx.relax_mse = v == "yes"
        else:
            ctx.relax_startup = v == "yes"

    c = doc.cell("epbg_percent")
    ctx.epbg_pct = float(re.search(r"[\d.]+", c.value).group(0)) if c and re.search(r"[\d.]+", c.value) else None

    # local content rule
    out["local_content_rule"] = local_content_field(doc)

    # knockouts + business + decision
    kos = check_all(ctx)
    out["knockout_conditions"] = [k.as_schema() for k in kos]
    out["is_nurture_business"] = F("yes" if sc.is_business else "no", doc.cell_evidence("item_category"),
                                   " ".join(f"{t} [{', '.join(l)}]" for t, l in sc.reasons) or None)
    decision, reasons = decide(ctx, out)
    out["decision"] = decision
    out["decision_reasons"] = reasons
    ctx.headline, ctx.category, ctx.headline_lines = headline(ctx, decision)
    return out, ctx


def headline(ctx: Context, decision: str) -> tuple[str, str, list[str]]:
    """One line saying why: shown at the top of a tender in the app."""
    sc, kos = ctx.scope, ctx.knockouts
    if sc.category == "forbidden":
        return "Weapons / counter-drone work, which Nurture will not do", "Weapons work", ["P10"]
    if sc.category == "outside":
        lines = sorted({l for _, ls in sc.reasons for l in ls}, key=lambda x: int(x[1:]))
        if "bundle" in sc.summary:
            return "Mostly other brands' equipment; Nurture would have to resell it as a trader", "Outside Nurture's business", lines
        if re.search(r"photo|video", sc.summary, re.I):
            return "Photo / video production, which Nurture has never done", "Outside Nurture's business", lines
        return "Not a drone product or service Nurture offers", "Outside Nurture's business", lines
    if sc.category == "unknown":
        return "Could not read the bid; a person needs to check it", "Missing information", []
    if decision == "no_bid":
        hard = sorted([k for k in kos if k.meets == "no" and k.hard], key=lambda k: "estimate" in k.why.lower())
        k = hard[0]
        return k.short or k.condition, k.category, k.profile_lines
    if decision == "need_more_info":
        k = next((k for k in kos if k.key == "stale"), None) or next(k for k in kos if k.meets == "unclear" and k.critical_unclear)
        return k.short or k.condition, k.category, k.profile_lines
    if decision == "bid_with_partner":
        return f"Nurture can do this with {sc.partner_need}", "Needs a partner", ["P13"]
    return "Every condition in this PDF is met", "Eligible", []


def local_content_field(doc: BidDoc) -> dict:
    c12, mii = doc.cell("class12_only"), doc.cell("mii_preference")
    msep = doc.cell("mse_preference")
    pplc = doc.first(r"Local Content less than or equal to 20% will be treated as[^.]*")
    bits, ev = [], []
    if c12 and yes_no(c12.value) == "yes":
        bits.append("Only Class-I and Class-II local suppliers (Make in India order) may bid")
        ev += doc.cell_evidence("class12_only", c12.value.split(",")[0])
    if mii:
        bits.append(f"Make in India purchase preference: {yes_no(mii.value)}")
        ev += doc.cell_evidence("mii_preference", mii.value.split()[0])
    mc = doc.cell("mii_compliance")
    if mc:
        bits.append(f"MII (Make in India) compliance required: {yes_no(mc.value)}")
        ev += doc.cell_evidence("mii_compliance", mc.value.split()[0])
    if pplc:
        bits.append("local content of 20% or less is treated as non-local (PPLC policy)")
        ev.append({"page": pplc.page, "quote": pplc.quote})
    for h in doc.search(r"local content\s*(\d{2,3})\s*%", max_len=200):
        if int(h.match.group(1)) > 20:
            bits.append(f"the buyer's added terms ask for a certificate of {h.match.group(1)}% local content")
            ev.append({"page": h.page, "quote": h.quote})
            break
    if not bits:
        return F("No Make in India or local content condition stated.", [],
                 "No MII/Class-I clause found in the document.")
    note = None
    if not c12:
        h = doc.first(r"Only Class-I and Class-II Local suppliers as per MII order dated 4\.6\.2020 will be eligible to bid")
        if h:
            note = "A standard clause elsewhere says only Class-I/II local suppliers may bid, but the bid details do not switch on the Class-I/II-only filter."
    return F("; ".join(bits) + ".", ev, note)


def decide(ctx: Context, out: dict) -> tuple[str, list[dict]]:
    sc, kos = ctx.scope, ctx.knockouts
    reasons: list[dict] = []

    def R(text, evidence, lines):
        reasons.append({"reason": text, "bid_evidence": evidence[:3], "profile_lines": sorted(set(lines), key=lambda x: int(x[1:]))})

    hard_no = [k for k in kos if k.meets == "no" and k.hard]
    stale = [k for k in kos if k.key == "stale"]
    crit = [k for k in kos if k.meets == "unclear" and k.critical_unclear and k.key != "stale"]

    if sc.category == "unknown":
        R(sc.reasons[0][0] + " A person needs to read it.", [], sc.reasons[0][1])
        return "need_more_info", reasons
    if sc.category in ("forbidden", "outside"):
        decision = "no_bid"
        for t, l in sc.reasons:
            R(t, out["what_is_being_bought"]["evidence"], l)
        for k in hard_no:
            if k.key != "scope":
                R(f"{k.condition}: {k.why}", k.evidence, k.profile_lines)
        return decision, reasons
    if hard_no:
        hard_no.sort(key=lambda k: "estimate" in k.why.lower())  # certain failures first, estimates last
        for k in hard_no:
            R(f"Fails: {k.condition}. {k.why}", k.evidence, k.profile_lines)
        if sc.partner_need:
            R(f"Even apart from this, Nurture would need {sc.partner_need}.", out["what_is_being_bought"]["evidence"],
              [l for _, ls in sc.reasons for l in ls])
        return "no_bid", reasons
    if stale:
        k = stale[0]
        R(k.why, k.evidence, k.profile_lines)
        for t, l in sc.reasons:
            R(t + " Otherwise Nurture appears eligible on the conditions in this PDF.", out["what_is_being_bought"]["evidence"], l)
        for k in crit:
            R(f"Also open: {k.condition}. {k.why}", k.evidence, k.profile_lines)
        return "need_more_info", reasons
    if sc.category == "partial":
        for t, l in sc.reasons:
            R(t, out["what_is_being_bought"]["evidence"], l)
        for k in kos:
            if k.meets == "yes" and k.key in ("bidder_turnover", "oem_turnover", "experience", "past_performance", "emd", "epbg"):
                R(f"Meets: {k.condition}. {k.why}", k.evidence, k.profile_lines)
        for k in crit:
            R(f"Check before bidding: {k.condition}. {k.why}", k.evidence, k.profile_lines)
        return "bid_with_partner", reasons
    if crit:
        for k in crit:
            R(f"Unresolved: {k.condition}. {k.why}", k.evidence, k.profile_lines)
        for t, l in sc.reasons:
            R(t, out["what_is_being_bought"]["evidence"], l)
        return "need_more_info", reasons
    for t, l in sc.reasons:
        R(t, out["what_is_being_bought"]["evidence"], l)
    for k in kos:
        if k.meets == "yes" and k.hard:
            R(f"Meets: {k.condition}. {k.why}", k.evidence, k.profile_lines)
    return "bid", reasons
