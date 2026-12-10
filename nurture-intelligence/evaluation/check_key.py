"""Check the hand-made answer key: every quote must be on the page it cites.

    python evaluation/check_key.py
Prints each problem (typo in a quote, wrong page) so it can be fixed by hand.
"""
import sys

if hasattr(sys.stdout, "reconfigure"):  # Windows consoles: print ₹ and Hindi safely
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evaluation.keyio import load_key, page_texts, quote_ok, quote_pages  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    key = load_key(ROOT / "evaluation" / "answer_key.csv")
    problems = filled = 0
    for bid, fields in key.items():
        pdf = ROOT / "bids" / f"{bid}.pdf"
        texts = page_texts(pdf)
        for field, row in fields.items():
            if row["value"]:
                filled += 1
            if not row["quote"]:
                if row["value"] and row["value"].lower() not in ("null", "none") and field != "decision":
                    print(f"[no quote]   {bid} {field}: value given without a quote")
                    problems += 1
                continue
            try:
                page = int(row["page"])
            except ValueError:
                print(f"[bad page]   {bid} {field}: page '{row['page']}'")
                problems += 1
                continue
            if not quote_ok(row["quote"], page, texts):
                found = quote_pages(row["quote"], texts)
                hint = f" (found on page {found})" if found else " (not found anywhere: check spelling)"
                print(f"[quote]      {bid} {field} p{page}: '{row['quote'][:80]}'{hint}")
                problems += 1
    print(f"\n{filled} values filled, {problems} problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
