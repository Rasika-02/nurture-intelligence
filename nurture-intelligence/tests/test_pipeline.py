"""Run with: python -m pytest -q"""
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.document import BidDoc  # noqa: E402
from pipeline.output import analyze_pdf  # noqa: E402
from pipeline.pdftext import norm  # noqa: E402
from pipeline.profile import load_profile  # noqa: E402

AS_OF = date(2026, 12, 8)
BIDS = sorted((ROOT / "bids").glob("*.pdf"))
SCHEMA = json.loads((ROOT / "schema.json").read_text(encoding="utf-8"))
PROFILE = load_profile(str(ROOT / "nurture-test-profile.md"))


@pytest.fixture(scope="module")
def results():
    return {p.stem: analyze_pdf(str(p), PROFILE, AS_OF)[0] for p in BIDS}


def evidence(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("evidence", "bid_evidence"):
                yield from v
            else:
                yield from evidence(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from evidence(v)


def test_eight_bids_present():
    assert len(BIDS) == 8


@pytest.mark.parametrize("pdf", BIDS, ids=lambda p: p.stem)
def test_schema_valid(results, pdf):
    jsonschema.validate(results[pdf.stem], SCHEMA)


@pytest.mark.parametrize("pdf", BIDS, ids=lambda p: p.stem)
def test_every_quote_is_on_its_page(results, pdf):
    import pymupdf
    pages = {i: norm(p.get_text("text")) for i, p in enumerate(pymupdf.open(str(pdf)), 1)}
    evs = list(evidence(results[pdf.stem]))
    assert evs, "no evidence at all"
    for e in evs:
        assert norm(e["quote"]) in pages[e["page"]], f"p{e['page']}: {e['quote'][:80]}"


@pytest.mark.parametrize("pdf", BIDS, ids=lambda p: p.stem)
def test_non_null_values_have_quotes(results, pdf):
    r = results[pdf.stem]
    for k, v in r.items():
        if isinstance(v, dict) and "value" in v and v["value"] not in (None, 0, "not stated") and k != "what_is_being_bought":
            assert v["evidence"], f"{k} has a value but no quote"


@pytest.mark.parametrize("pdf", BIDS, ids=lambda p: p.stem)
def test_reasons_cite_bid_and_profile(results, pdf):
    r = results[pdf.stem]
    assert r["decision_reasons"]
    for reason in r["decision_reasons"]:
        assert reason["bid_evidence"], reason["reason"]
        assert all(re.fullmatch(r"P\d+", l) for l in reason["profile_lines"]) and reason["profile_lines"]


def test_bid_numbers_match_file_names(results):
    for stem, r in results.items():
        assert r["bid_number"]["value"] == stem.replace("-", "/").replace("GEM/", "GEM/", 1)


def test_header_values(results):
    r = results["GEM-2026-B-8300930"]
    assert r["emd_amount_inr"]["value"] == 600000
    assert r["oem_min_avg_turnover_inr"]["value"] == 50_000_000
    assert r["bid_end"]["value"] == "2026-12-12 15:00"
    assert r["past_performance_percent"]["value"] == 50
    assert results["GEM-2026-B-8298688"]["estimated_bid_value_inr"]["value"] == 30847560
    assert results["GEM-2026-B-8315883"]["years_of_experience_required"]["value"] == 7


def test_out_of_date_flag(results):
    note = results["GEM-2026-B-8104097"]["bid_end"]["note"]
    assert "OUT OF DATE" in note


def test_keyword_tag_not_trusted(results):
    assert results["GEM-2026-B-8170746"]["is_nurture_business"]["value"] == "no"  # missile upgrade
    assert results["GEM-2026-B-8272146"]["is_nurture_business"]["value"] == "no"  # lab equipment bundle


def test_profile_parse():
    p = PROFILE
    assert p.incorporated == date(2023, 3, 15)
    assert p.startup and p.mse and p.manufacturer
    assert p.turnover == {2024: 3_000_000, 2025: 11_000_000, 2026: 22_000_000}
    assert p.guarantee_cap_inr == 1_000_000
    assert [x.code for x in p.products] == ["NA-S1", "NA-M1"]
    assert not p.own_lidar and p.can_fit_bought_lidar and not p.photo_video_done
    assert len(p.orders) == 3


def test_profile_change_flips_decision(tmp_path):
    """Raising the guarantee limit (P11) clears the performance-guarantee knockout on the Power Grid bid."""
    text = (ROOT / "nurture-test-profile.md").read_text(encoding="utf-8").replace("up to ₹10 lakh", "up to ₹20 lakh")
    prof = tmp_path / "p.md"
    prof.write_text(text, encoding="utf-8")
    pdf = ROOT / "bids" / "GEM-2026-B-8298688.pdf"
    before = analyze_pdf(str(pdf), PROFILE, AS_OF)[0]
    after = analyze_pdf(str(pdf), load_profile(str(prof)), AS_OF)[0]
    get = lambda r: next(k for k in r["knockout_conditions"] if k["condition"].startswith("Performance security"))
    assert get(before)["nurture_meets_it"] == "no" and get(after)["nurture_meets_it"] == "yes"
    assert before["decision"] == "no_bid" and after["decision"] != "no_bid"


def test_medium_enterprise_is_not_mse(tmp_path):
    text = (ROOT / "nurture-test-profile.md").read_text(encoding="utf-8").replace("micro enterprise", "medium enterprise")
    prof = tmp_path / "p.md"
    prof.write_text(text, encoding="utf-8")
    assert not load_profile(str(prof)).mse


def test_non_bid_pdf_does_not_crash():
    r, _ = analyze_pdf(str(ROOT / "brief.pdf"), PROFILE, AS_OF)
    jsonschema.validate(r, SCHEMA)
    assert r["decision"] == "need_more_info"


def test_llm_quotes_are_verified():
    """A fake AI reviewer returns one real and one invented quote; only the real one survives."""
    from pipeline.analyze import extract
    from pipeline.llm import LLMReviewer

    class Fake:
        class messages:
            @staticmethod
            def create(**kw):
                class B:
                    text = json.dumps({"what_is_being_bought": "Two surveillance drones for the Gujarat ATS.",
                                       "additional_knockouts": [
                                           {"condition": "Warranty", "page": 10, "quote": "Warranty period of the supplied products shall be 5 years",
                                            "nurture_meets_it": "unclear", "why": "x", "profile_lines": ["P5"]},
                                           {"condition": "Invented", "page": 2, "quote": "Bidder must own a helicopter",
                                            "nurture_meets_it": "no", "why": "x", "profile_lines": ["P5"]}]})
                class M:
                    content = [B()]
                return M()

    doc = BidDoc(str(ROOT / "bids" / "GEM-2026-B-8300930.pdf"))
    res, ctx = extract(doc, PROFILE, AS_OF)
    n = len(res["knockout_conditions"])
    LLMReviewer(Fake(), "fake", "").enrich(doc, res, ctx)
    added = res["knockout_conditions"][n:]
    assert len(added) == 1 and "Warranty" in added[0]["condition"]
    assert res["what_is_being_bought"]["value"].startswith("Two surveillance")


def test_cli_one_command(tmp_path):
    out = subprocess.run([sys.executable, str(ROOT / "run.py"), str(ROOT / "bids" / "GEM-2026-B-8104097.pdf"),
                          "--out", str(tmp_path), "--as-of", "2026-12-08"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    jsonschema.validate(json.loads((tmp_path / "GEM-2026-B-8104097.json").read_text(encoding="utf-8")), SCHEMA)
