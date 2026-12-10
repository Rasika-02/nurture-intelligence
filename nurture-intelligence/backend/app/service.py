"""Glue between the web API and the pipeline package (the same code the CLI runs)."""
from __future__ import annotations

import json
import os
import re
import sys
import warnings
from datetime import date
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline.output import analyze_pdf  # noqa: E402
from pipeline.profile import load_profile  # noqa: E402

from . import db  # noqa: E402

PROFILE_PATH = ROOT / "nurture-test-profile.md"
OUTPUTS = ROOT / "outputs"
UPLOADS = ROOT / "data" / "uploads"


def as_of() -> date:
    v = os.environ.get("NURTURE_AS_OF")
    return date.fromisoformat(v) if v else date.today()


def tender_id(filename: str) -> str:
    stem = Path(filename).stem
    m = re.search(r"GEM-\d{4}-B-\d+", stem, re.I)
    base = m.group(0).upper() if m else re.sub(r"[^A-Za-z0-9_-]+", "-", stem)[:60]
    return base


def analyze(tid: str, use_llm: bool = False) -> dict:
    t = db.get(tid)
    llm = None
    if use_llm:
        from pipeline.llm import LLMReviewer
        llm = LLMReviewer.from_env(str(PROFILE_PATH))
    try:
        result, meta = analyze_pdf(t["path"], load_profile(str(PROFILE_PATH)), as_of(), llm)
    except Exception as e:  # report, don't crash the server
        db.save_result(tid, None, None, error=f"{type(e).__name__}: {e}")
        db.log("error", f"Analysis failed: {e}", tid)
        raise
    OUTPUTS.mkdir(exist_ok=True)
    (OUTPUTS / f"{tid}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    db.save_result(tid, result, meta)
    return result


def seed() -> None:
    """Register the PDFs in bids/ and re-analyse every tender, so results always match the current code and profile."""
    db.init()
    known = {t["id"] for t in db.all_tenders()}
    for pdf in sorted((ROOT / "bids").glob("*.pdf")):
        tid = tender_id(pdf.name)
        if tid not in known:
            db.upsert_tender(tid, pdf.name, str(pdf), "bids")
            db.log("analyzed", f"Analysed {pdf.name}", tid)
    for t in db.all_tenders():
        if Path(t["path"]).exists():
            try:
                analyze(t["id"])
            except Exception:
                pass
    if not db.profile_history(1):
        db.add_profile_version(PROFILE_PATH.read_text(encoding="utf-8"), "Initial profile")


def diff(old: dict | None, new: dict) -> dict:
    if not old:
        return {"decision_before": None, "decision_after": new["decision"], "changed_conditions": []}
    before = {k["condition"]: k for k in old.get("knockout_conditions", [])}
    changed = []
    for k in new["knockout_conditions"]:
        b = before.get(k["condition"])
        if b and b["nurture_meets_it"] != k["nurture_meets_it"]:
            changed.append({"condition": k["condition"], "before": b["nurture_meets_it"], "after": k["nurture_meets_it"],
                            "why": k["why"]})
    return {"decision_before": old.get("decision"), "decision_after": new["decision"], "changed_conditions": changed}


def reanalyze_all() -> list[dict]:
    out = []
    for t in db.all_tenders():
        old = t["result"]
        try:
            new = analyze(t["id"])
        except Exception as e:
            out.append({"id": t["id"], "error": str(e)})
            continue
        d = diff(old, new)
        d["id"] = t["id"]
        d["reasons"] = new["decision_reasons"] if d["decision_before"] != d["decision_after"] else []
        out.append(d)
    changed = [x for x in out if x.get("decision_before") != x.get("decision_after")]
    db.log("reanalyzed", f"Re-evaluated {len(out)} tenders; {len(changed)} decision(s) changed")
    return out


PROFILE_LINE = re.compile(r"^\s*-\s*\*\*(P\d+)\.\s*([^*]*)\*\*\s*(.*)$")


def profile_lines(text: str) -> list[dict]:
    """Split the profile into P-lines (with their sub-bullets) for the editor."""
    items, cur = [], None
    for ln in text.splitlines():
        m = PROFILE_LINE.match(ln)
        if m:
            cur = {"id": m.group(1), "label": m.group(2).strip().rstrip(":"), "text": m.group(3).strip()}
            items.append(cur)
        elif cur and re.match(r"^\s+-\s+", ln):
            cur["text"] += "\n" + ln.strip()[2:].strip()
    return items


def render_profile(original: str, lines: list[dict]) -> str:
    """Write edited P-lines back into the markdown, keeping the header text and line ids."""
    head = []
    for ln in original.splitlines():
        if PROFILE_LINE.match(ln):
            break
        head.append(ln)
    body = []
    for it in lines:
        first, *subs = it["text"].split("\n")
        body.append(f"- **{it['id']}. {it['label']}:** {first.strip()}".rstrip())
        body += [f"  - {s.strip()}" for s in subs if s.strip()]
    return "\n".join(head).rstrip() + "\n\n" + "\n".join(body) + "\n"
