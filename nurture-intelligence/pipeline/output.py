"""Assemble, verify and validate the final JSON."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import jsonschema

from .analyze import extract
from .document import BidDoc
from .profile import Profile
from .verify import QuoteIndex

ROOT = Path(__file__).resolve().parent.parent
FIELD_ORDER = ["bid_number", "what_is_being_bought", "buyer", "bid_end", "quantity_or_contract_period",
               "estimated_bid_value_inr", "emd_amount_inr", "nurture_emd_exempt", "bidder_min_avg_turnover_inr",
               "oem_min_avg_turnover_inr", "years_of_experience_required", "past_performance_percent",
               "mse_exemption_experience_turnover", "startup_exemption_experience_turnover", "local_content_rule",
               "knockout_conditions", "is_nurture_business", "decision", "decision_reasons"]


def _walk_evidence(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("evidence", "bid_evidence") and isinstance(v, list):
                yield obj, k
            else:
                yield from _walk_evidence(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_evidence(v)


def verify_quotes(result: dict, index: QuoteIndex) -> list[dict]:
    """Drop any quote not found in the PDF; fix page numbers of quotes found on another page. Returns problems."""
    problems = []
    for holder, key in list(_walk_evidence(result)):
        good, bad = index.check(holder[key])
        # de-duplicate
        seen, uniq = set(), []
        for e in good:
            t = (e["page"], e["quote"])
            if t not in seen:
                seen.add(t)
                uniq.append(e)
        holder[key] = uniq
        for b in bad:
            problems.append(b)
            if "value" in holder:
                holder["note"] = (holder.get("note", "") + f" [A quote could not be verified and was removed.]").strip()
    return problems


def analyze_pdf(pdf: str, profile: Profile, as_of: date | None = None, llm=None) -> tuple[dict, dict]:
    as_of = as_of or date.today()
    doc = BidDoc(pdf)
    result, ctx = extract(doc, profile, as_of)
    if llm is not None:
        llm.enrich(doc, result, ctx)
    problems = verify_quotes(result, doc.index)
    result = {k: result[k] for k in FIELD_ORDER}
    schema = json.loads((ROOT / "schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(result, schema)
    meta = {"pdf": pdf, "pages": len(doc.pages), "ocr_pages": doc.ocr_pages, "removed_quotes": problems,
            "scope": ctx.scope.category, "as_of": as_of.isoformat(),
            "headline": ctx.headline, "category": ctx.category, "headline_lines": ctx.headline_lines}
    return result, meta
