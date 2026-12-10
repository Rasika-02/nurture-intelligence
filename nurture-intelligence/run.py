#!/usr/bin/env python3
"""Nurture GeM bid analyser.

    python run.py path/to/bid.pdf            # one bid  -> outputs/<name>.json
    python run.py bids/                      # every PDF in a folder
    python run.py bids/ --profile my.md      # judge against another profile
    python run.py --show-profile             # print what the profile parser understood
"""
from __future__ import annotations

import argparse
import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):  # Windows consoles: print ₹ and Hindi safely
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import warnings
from datetime import date, datetime
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from pipeline.output import analyze_pdf  # noqa: E402
from pipeline.profile import load_profile  # noqa: E402


def print_changes(old: dict, new: dict) -> None:
    """Show what changed since the last run (used after editing the profile)."""
    if old.get("decision") != new["decision"]:
        print(f"    DECISION CHANGED: {old.get('decision')} -> {new['decision']}")
    before = {k["condition"]: k["nurture_meets_it"] for k in old.get("knockout_conditions", [])}
    for k in new["knockout_conditions"]:
        b = before.get(k["condition"])
        if b and b != k["nurture_meets_it"]:
            print(f"    {k['condition'][:70]}: {b} -> {k['nurture_meets_it']}\n      why: {k['why'][:220]}")
    if old.get("decision") != new["decision"]:
        for r in new["decision_reasons"]:
            print(f"    reason: {r['reason'][:200]} {r['profile_lines']}")


def load_env() -> None:
    env = ROOT / ".env" if (ROOT / ".env").exists() else ROOT / ".env.example"  # .env is git-ignored
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())


def main(argv=None) -> int:
    load_env()
    ap = argparse.ArgumentParser(description="Bid / no-bid analysis of GeM bid PDFs for Nurture Aerospace")
    ap.add_argument("inputs", nargs="*", help="PDF files or folders")
    ap.add_argument("--profile", default=str(ROOT / "nurture-test-profile.md"))
    ap.add_argument("--out", default=str(ROOT / "outputs"))
    ap.add_argument("--as-of", help="date to judge 'out of date' against, YYYY-MM-DD (default: today)")
    ap.add_argument("--llm", action="store_true", help="also use an AI model (needs ANTHROPIC_API_KEY) to add a review pass")
    ap.add_argument("--show-profile", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    profile = load_profile(a.profile)
    if a.show_profile:
        print(json.dumps(profile.as_dict(), indent=2, ensure_ascii=False))
        if not a.inputs:
            return 0
    if not a.inputs:
        ap.print_help()
        return 1
    as_of_s = a.as_of or os.environ.get("NURTURE_AS_OF")
    as_of = datetime.strptime(as_of_s, "%Y-%m-%d").date() if as_of_s else date.today()
    llm = None
    if a.llm:
        from pipeline.llm import LLMReviewer
        llm = LLMReviewer.from_env()

    pdfs: list[Path] = []
    for i in a.inputs:
        p = Path(i)
        pdfs += sorted(p.glob("*.pdf")) if p.is_dir() else [p]
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    for pdf in pdfs:
        try:
            result, meta = analyze_pdf(str(pdf), profile, as_of, llm)
        except Exception as e:  # keep going on a bad file
            failures += 1
            print(f"FAILED {pdf.name}: {e}", file=sys.stderr)
            continue
        target = out_dir / (pdf.stem + ".json")
        old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
        target.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        if not a.quiet:
            ko = sum(1 for k in result["knockout_conditions"] if k["nurture_meets_it"] == "no")
            print(f"{pdf.name:32} {result['decision']:16} knockouts failed: {ko:2}  -> {target}"
                  + (f"  (removed {len(meta['removed_quotes'])} unverified quotes)" if meta["removed_quotes"] else ""))
            if old:
                print_changes(old, result)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
