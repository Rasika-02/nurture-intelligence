# Nurture Intelligence: GeM bid / no-bid pipeline

This tool reads a GeM bid PDF and writes one JSON file in the `schema.json` format. Every value comes with the page number and the exact words from the PDF that support it. The tool then judges the bid against `nurture-test-profile.md` and picks one of four decisions: **bid**, **no_bid**, **bid_with_partner** or **need_more_info**. Each reason cites both a line in the bid and a profile line (P1–P13).

```
python run.py path\to\new-bid.pdf
```

That one command writes `outputs\new-bid.json`. The web app on top is optional and runs the same pipeline code.

---

## 1. Prerequisites (Windows)

| Needed | For | Get it |
|---|---|---|
| Python 3.10+ | everything | python.org (tick "Add python.exe to PATH") |
| Node.js 18+ | only to **rebuild** the web frontend | nodejs.org. A built copy is already in `frontend\dist` |
| Tesseract OCR | only for **scanned** PDFs | UB-Mannheim Windows installer, then add it to PATH |
| Anthropic API key | only for the optional AI review pass | console.anthropic.com |

None of the optional items are needed for the 8 assignment bids. They all have a real text layer.

## 2. Install

```bat
cd nurture-intelligence
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**Analysis date:** the `.env` file sets `NURTURE_AS_OF=2026-12-08`, the day the 8 bids were downloaded. The command line and the web app both judge "is the bid end date already past?" against that day, so they always agree with the submitted outputs. Clear the value to use today's date.

## 3. Run the pipeline (command line)

```bat
python run.py bids\GEM-2026-B-8300930.pdf      REM one bid  -> outputs\GEM-2026-B-8300930.json
python run.py bids\                            REM all 8 bids
python run.py C:\Downloads\new.pdf --out results
python run.py bids\ --as-of 2026-12-10         REM judge "out of date" against another day
python run.py bids\ --llm                      REM add the optional AI review pass
python run.py --show-profile                   REM what the rules understood from the profile
```

Each run prints the decision and how many knockout conditions failed. If an output already exists, the run also prints **what changed** since last time: the decision, and each condition that flipped and why. That's the live "change one fact" step.

### Changing a profile fact (live demo)

1. Edit a line in `nurture-test-profile.md` (for example P11: `up to ₹20 lakh`).
2. `python run.py --show-profile` and check that the parsed value changed.
3. `python run.py bids\`. Changed decisions are printed with the new reasons.
4. Put the original line back and run `python run.py bids\` again.

Example: raising P11 from ₹10 lakh to ₹20 lakh clears the 5% performance guarantee (₹15.42 lakh) on GEM-2026-B-8298688. It moves from **no_bid** to **need_more_info**, because its qualifying criteria sit in an attachment that isn't part of the PDF.

The same thing can be done in the web app under **Company profile → Save & re-evaluate**.

## 4. Run the web app

```bat
python serve.py
```

Open <http://127.0.0.1:8000>. The 8 bids in `bids\` are loaded and analysed on start.

| Page | What it does |
|---|---|
| Dashboard | Counts per decision, the main reason behind each decision (grouped, with profile lines), deadlines, activity |
| Tenders | Search and filter, the main reason in one line, decision badges, EMD, deadlines (⚠ = date has passed) |
| Tender detail | "Main reason" line, page image with the quote **highlighted**, extracted fields, knockouts, reasons, JSON download |
| Upload tender | Drag in one or more PDFs; each is analysed immediately |
| Company profile | Edit P1–P13, see what the rules understood from each line, save and re-evaluate every tender, see what changed, restore old versions |
| Evaluation | Pipeline against your hand-made answer key: accuracy per field and per bid, disagreements |
| Reports | All JSON outputs as a zip, evaluation report, answer key |

Frontend development (only if you change the UI): `cd frontend`, `npm install`, `npm run dev` (http://localhost:5173, proxies `/api` to port 8000). Then `npm run build` to refresh `frontend\dist`.

API keys are read on the server only, from the environment or `.env`. They are never sent to the browser.

## 5. Answer key and evaluation

The brief asks for a key made **by reading the PDFs yourself, without the pipeline**. The repo gives you the sheet and the checks, but not the answers.

```bat
python evaluation\make_template.py   REM creates evaluation\answer_key.csv (one row per bid x field)
REM ...fill value / page / quote by hand in Excel. Write null when the PDF doesn't state it...
python evaluation\check_key.py       REM flags any quote that is not on the page you cited
python evaluation\compare.py         REM accuracy per field + disagreements -> evaluation\reports\
```

Numbers are compared as numbers: `₹6,00,000`, `6 lakh` and `600000` are all equal. The free-text fields (what is being bought, buyer, local content rule) are compared by word overlap and flagged for a check by eye.

## 6. Tests

```bat
python -m pytest -q
```

There are 50 tests. They check:

- every output is valid against `schema.json`
- every quote is on the page it cites
- every value has a quote
- every reason cites bid evidence and profile lines
- the main header values
- the out-of-date flag
- the keyword traps (missile upgrade, lab-equipment bundle)
- profile parsing
- a profile change flipping a decision
- a medium enterprise not counting as an MSE
- a non-bid PDF not crashing
- AI quotes being verified (a made-up quote is dropped)
- the one-command CLI
- the web API: upload, profile edit and restore, PDF and highlighted page, zip

## 7. How it works

```
PDF --> page text with line coordinates (PyMuPDF; Tesseract OCR if a page has no text)
    --> bid-details table: left-column label <-> right-column value, matched by vertical overlap
    --> buyer's terms: regex detectors for local content %, trials, altitude, certificates,
        project-value thresholds, sub-contracting, disqualification clauses
    --> scope check: what is really being bought? (weapon / outside / partial / own), not the keyword tag
    --> rules (pure Python) vs the parsed profile: turnover, OEM turnover, experience by financial year,
        past performance, EMD exemption + guarantee limit, ePBG, Class-I/II, ...
    --> decision + reasons --> every quote re-checked on its page (unverifiable quotes are removed)
    --> validated against schema.json --> outputs/<bid>.json
```

| Folder or file | Contents |
|---|---|
| `pipeline/` | the engine (`pdftext`, `header`, `document`, `scope`, `rules`, `analyze`, `verify`, `output`, `profile`, `llm`) |
| `backend/app/` | FastAPI + SQLite (`data/database.db`) |
| `frontend/` | React + TypeScript + Tailwind + Recharts |
| `evaluation/` | answer-key template, quote checker, comparison report |
| `outputs/` | the 8 JSON outputs (judged as of 2026-12-08, the day the bids were downloaded) |

**AI is optional and can't change a decision on its own.** With `--llm`, Claude rewrites the one-line summary and proposes extra knockout conditions. Each proposed quote must be found verbatim on its page or the item is dropped. Proposed items are added as non-blocking.

### Assumptions (also written into the JSON notes)

- **Turnover** is averaged over the completed financial years since incorporation, as the bid's own clause allows. For FY2023-24 to FY2025-26 that's ₹1.2 crore.
- **Experience** is "same or similar government supplies in each of N financial years". Nurture's similar supplies fall in FY2023-24 and FY2025-26, so 2 of 3.
- **The EMD exemption** applies when Nurture is the MSE manufacturer (goods) or the service provider (services). Traders are excluded.
- **The performance guarantee (ePBG)** isn't waived for MSEs. When there's no estimated value, it's estimated from the EMD, which GFR rule 170 sets at 2–5% of value. Results from this estimate are labelled "estimate".
- **Dates:** a bid end date before the analysis date is flagged as possibly out of date, and that bid goes to **need_more_info**.
- **Hidden criteria:** specs or qualifying criteria kept in attachments that aren't in the PDF are listed as an unclear knockout. They block a "bid" when they hold the qualifying criteria.
