"""Create the blank answer-key sheet (CSV) for the bids in bids/. Fill it in by hand, reading the PDFs.

    python evaluation/make_template.py            -> evaluation/answer_key.csv (won't overwrite)
Columns: bid, field, value, page, quote, note
  value : what the PDF says (numbers in rupees, dates as YYYY-MM-DD HH:MM, yes/no/unclear/not stated)
  page  : 1-based PDF page; quote : exact words copied from that page (leave both empty if value is null)
  decision row: bid / no_bid / bid_with_partner / need_more_info (page/quote optional)
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evaluation.fields import ALL_FIELDS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    target = ROOT / "evaluation" / "answer_key.csv"
    if target.exists() and "--force" not in sys.argv:
        print(f"{target} already exists; use --force to overwrite.")
        return
    with target.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["bid", "field", "value", "page", "quote", "note"])
        for pdf in sorted((ROOT / "bids").glob("*.pdf")):
            for field in ALL_FIELDS:
                w.writerow([pdf.stem, field, "", "", "", ""])
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
