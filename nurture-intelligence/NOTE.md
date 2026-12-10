# Note: the 3 hardest things about these documents

*Draft: review and rewrite in your own words before submitting.*

**1. The keyword tag is not the purchase.** All 8 were tagged "drone", but only some are drones Nurture could sell.

- 8170746 is an upgrade to the Igla-1M missile system, aimed at drones (P10).
- 8272146 is a bundle of about 24 lab and IT items for a drone lab: computers, 3D printers, welding machines. Nurture would have to resell these as a trader (P10).
- 8308513 is photo and video production (P8).
- 8315883 is a land survey that names DGPS and total station before drones.

The real signal is in the item category, the item list and the buyer's terms. The "searched strings" box even lists "Anti Drone Gun" and "Revolving Chair" on ordinary drone bids. The pipeline decides scope from the item itself, and only then applies the eligibility rules.

**2. The deciding conditions are spread out, and some aren't in the PDF at all.** The standard "Bid Details" table gives turnover, experience, EMD and the MSE/startup relaxation. The conditions that actually knock Nurture out are often elsewhere:

- 100% local content and flights at 5,000 m are in a pasted clause on page 11 of 8173888.
- Rupee thresholds for past work are in the scope of work of 8308513.
- In 8298688 the qualifying criteria live in a separate attachment that the PDF only names.

The PDF is also inconsistent about itself. 8104097 has a bid end date that had already passed when it was downloaded. Option clauses let the buyer change the quantity by 25–50%. A table row may say "Startup relaxation: Yes", while a later clause narrows the OEM-turnover relaxation to bidders who are themselves the OEM. The pipeline flags these in notes and treats missing attachments as an open question, not as a pass.

**3. Exact quotes from bilingual PDFs.** The Hindi text layer is broken: conjuncts are dropped, and different PDFs map the same letters to different garbage. Words are split mid-word ("t he local conte nt"), and table cells come out in a different order from what you see on screen. So the label/value pairs are read by position (left column against right column, by vertical overlap), not by text order. Quotes are cut at sentence boundaries and stopped before any Hindi. Each quote is re-checked against the page text, and unverifiable quotes are removed. All 291 quotes in the 8 outputs are also found by a second extractor (pdftotext).

## What I'd fix with one more week

- **Download and read the attachments.** The buyer spec document, ATC files and qualifying-criteria PDFs hold the conditions this pipeline can only call "unclear" today.
- **Track the bid's own history on GeM.** Fetch corrigenda and the live bid end date, so "out of date" becomes a fact, not a flag.
- **Better scanned and Hindi-only support.** Today the OCR fallback (Tesseract) recovers only part of the table on a scanned copy. I'd add per-cell OCR on the detected table grid and Hindi label patterns.
- **A real specification match.** Parse endurance, range, payload and altitude from the technical spec and compare them with the product line in P5, instead of marking them unclear.
- **Grow the test set.** Run on 50+ new bids, measure field accuracy against a hand key for each, and turn every miss into a regression test.
