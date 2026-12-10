"""Compare pipeline outputs with the hand-made answer key and report accuracy per field.

    python evaluation/compare.py [--outputs outputs] [--key evaluation/answer_key.csv]
Writes evaluation/reports/evaluation.md and evaluation.json. Empty cells in the key count as
'not filled' and are skipped; write null for 'not in the document'.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

if hasattr(sys.stdout, "reconfigure"):  # Windows consoles: print ₹ and Hindi safely
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evaluation.fields import ALL_FIELDS, FUZZY  # noqa: E402
from evaluation.keyio import load_key, norm, page_texts, quote_ok  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NULLS = {"null", "none", "n/a", "-", "not stated in document", "not in document"}


def to_number(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).lower().replace(",", "").replace("₹", "").replace("rs.", "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(crore|cr|lakh|lac)?", s)
    if not m:
        return None
    n = float(m.group(1))
    u = m.group(2) or ""
    return n * (1e7 if u.startswith("cr") else 1e5 if u.startswith("la") else 1)


def words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", norm(s).lower())) - {"the", "a", "of", "and", "for", "to", "in", "with", "an"}


def same(field: str, pipe, key: str) -> tuple[bool, str]:
    k = key.strip()
    if k.lower() in NULLS:
        return pipe in (None, "", 0) if field != "emd_amount_inr" else pipe in (None, 0), "null"
    if pipe is None:
        return False, "pipeline null"
    if field in FUZZY:
        a, b = words(str(pipe)), words(k)
        j = len(a & b) / max(1, len(a | b))
        r = len(a & b) / max(1, len(b))  # how much of the key is covered
        return (j >= 0.5 or r >= 0.7), f"word overlap {j:.2f}"
    if field == "bid_end":
        return re.sub(r"\D", "", str(pipe))[:12] == re.sub(r"\D", "", k)[:12], ""
    pn, kn = to_number(pipe), to_number(k)
    if pn is not None and kn is not None and field not in ("bid_number",):
        if field == "quantity_or_contract_period" and not isinstance(pipe, (int, float)):
            return norm(str(pipe)).lower().replace("(s)", "") == norm(k).lower().replace("(s)", ""), ""
        return abs(pn - kn) < 0.5, ""
    return norm(str(pipe)).lower() == norm(k).lower(), ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outputs", default=str(ROOT / "outputs"))
    ap.add_argument("--key", default=str(ROOT / "evaluation" / "answer_key.csv"))
    a = ap.parse_args(argv)
    key = load_key(Path(a.key))
    per_field = {f: {"right": 0, "wrong": 0, "missing": 0} for f in ALL_FIELDS}
    per_bid, disagreements, quote_stats = {}, [], {"total": 0, "verified": 0, "page_matches_key": 0, "key_pages": 0}

    for bid, rows in sorted(key.items()):
        out_path = Path(a.outputs) / f"{bid}.json"
        filled = {f: r for f, r in rows.items() if r["value"]}
        if not filled or not out_path.exists():
            continue
        out = json.loads(out_path.read_text(encoding="utf-8"))
        texts = page_texts(ROOT / "bids" / f"{bid}.pdf")
        right = total = 0
        for field, r in filled.items():
            if field not in per_field:
                continue
            total += 1
            pv = out[field] if field == "decision" else out[field]["value"]
            ok, how = same(field, pv, r["value"])
            if pv is None and r["value"].lower() not in NULLS:
                per_field[field]["missing"] += 1
            if ok:
                right += 1
                per_field[field]["right"] += 1
            else:
                per_field[field]["wrong"] += 1
                disagreements.append({"bid": bid, "field": field, "pipeline": pv, "key": r["value"],
                                      "detail": how, "review": field in FUZZY})
            if field != "decision":
                evs = out[field]["evidence"]
                for e in evs:
                    quote_stats["total"] += 1
                    quote_stats["verified"] += quote_ok(e["quote"], e["page"], texts)
                if r["page"].isdigit() and evs:
                    quote_stats["key_pages"] += 1
                    quote_stats["page_matches_key"] += any(e["page"] == int(r["page"]) for e in evs)
        per_bid[bid] = {"right": right, "total": total, "accuracy": right / total if total else None,
                        "decision_pipeline": out["decision"], "decision_key": rows.get("decision", {}).get("value")}

    report = {"per_field": {f: {**v, "accuracy": v["right"] / (v["right"] + v["wrong"]) if v["right"] + v["wrong"] else None}
                            for f, v in per_field.items()},
              "per_bid": per_bid, "quotes": quote_stats, "disagreements": disagreements}
    tot_r = sum(v["right"] for v in per_field.values())
    tot = tot_r + sum(v["wrong"] for v in per_field.values())
    report["overall_accuracy"] = tot_r / tot if tot else None
    rep_dir = ROOT / "evaluation" / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    (rep_dir / "evaluation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    (rep_dir / "evaluation.md").write_text(to_markdown(report), encoding="utf-8")
    if not per_bid:
        print("The answer key has no filled values yet. Fill evaluation/answer_key.csv by hand, then re-run.")
        return 1
    print(to_markdown(report))
    return 0


def pct(x):
    return "—" if x is None else f"{100 * x:.0f}%"


def to_markdown(r: dict) -> str:
    L = ["# Pipeline vs hand-made answer key", ""]
    L.append(f"Overall field accuracy: **{pct(r['overall_accuracy'])}**")
    q = r["quotes"]
    L.append(f"Pipeline quotes verified on their page: {q['verified']}/{q['total']}; "
             f"pipeline cites the same page as the key: {q['page_matches_key']}/{q['key_pages']}")
    L += ["", "## Accuracy per field", "", "| Field | Right | Wrong | Pipeline missing | Accuracy |", "|---|---|---|---|---|"]
    for f, v in r["per_field"].items():
        L.append(f"| {f} | {v['right']} | {v['wrong']} | {v['missing']} | {pct(v['accuracy'])} |")
    L += ["", "## Accuracy per bid", "", "| Bid | Right / filled | Accuracy | Pipeline decision | Key decision |", "|---|---|---|---|---|"]
    for b, v in r["per_bid"].items():
        L.append(f"| {b} | {v['right']} / {v['total']} | {pct(v['accuracy'])} | {v['decision_pipeline']} | {v['decision_key'] or '—'} |")
    L += ["", "## Where they disagree", ""]
    if not r["disagreements"]:
        L.append("No disagreements.")
    for d in r["disagreements"]:
        flag = " (free text: check by eye)" if d["review"] else ""
        L.append(f"- **{d['bid']} / {d['field']}**{flag}: pipeline `{d['pipeline']}` vs key `{d['key']}` {d['detail']}")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    sys.exit(main())
