"""FastAPI backend for Nurture Intelligence.  Start:  python serve.py   (or uvicorn backend.app.main:app)"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, service

ROOT = service.ROOT
app = FastAPI(title="Nurture Intelligence API", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _startup():
    service.seed()


def summary(t: dict) -> dict:
    r = t.get("result") or {}
    v = lambda k: (r.get(k) or {}).get("value") if isinstance(r.get(k), dict) else None
    kos = r.get("knockout_conditions", [])
    return {"id": t["id"], "filename": t["filename"], "source": t["source"], "uploaded_at": t["uploaded_at"],
            "analyzed_at": t["analyzed_at"], "status": t["status"], "error": t["error"], "decision": t["decision"],
            "bid_number": v("bid_number"), "buyer": v("buyer"), "what": v("what_is_being_bought"),
            "bid_end": v("bid_end"), "bid_end_note": (r.get("bid_end") or {}).get("note"),
            "emd": v("emd_amount_inr"), "is_business": v("is_nurture_business"),
            "knockouts_failed": sum(1 for k in kos if k["nurture_meets_it"] == "no"),
            "knockouts_unclear": sum(1 for k in kos if k["nurture_meets_it"] == "unclear"),
            "knockouts_total": len(kos), "pages": (t.get("meta") or {}).get("pages"),
            "headline": (t.get("meta") or {}).get("headline"), "category": (t.get("meta") or {}).get("category"),
            "headline_lines": (t.get("meta") or {}).get("headline_lines") or []}


@app.get("/api/health")
def health():
    return {"status": "ok", "tenders": len(db.all_tenders()), "llm_available": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "as_of": service.as_of().isoformat()}


@app.get("/api/tenders")
def tenders():
    return [summary(t) for t in db.all_tenders()]


@app.post("/api/tenders/upload")
async def upload(files: list[UploadFile] = File(...), analyze: bool = True):
    service.UPLOADS.mkdir(parents=True, exist_ok=True)
    out = []
    for f in files:
        if not f.filename.lower().endswith(".pdf"):
            out.append({"filename": f.filename, "error": "Only PDF files are accepted."})
            continue
        data = await f.read()
        if not data.startswith(b"%PDF"):
            out.append({"filename": f.filename, "error": "This file is not a valid PDF."})
            continue
        tid = service.tender_id(f.filename)
        path = service.UPLOADS / f"{tid}.pdf"
        path.write_bytes(data)
        db.upsert_tender(tid, Path(f.filename).name, str(path), "upload")
        db.log("uploaded", f"Uploaded {f.filename}", tid)
        item = {"filename": f.filename, "id": tid}
        if analyze:
            try:
                service.analyze(tid)
                db.log("analyzed", f"Analysed {f.filename}", tid)
                item["decision"] = db.get(tid)["decision"]
            except Exception as e:
                item["error"] = f"Analysis failed: {e}"
        out.append(item)
    return out


class AnalyzeOpts(BaseModel):
    use_llm: bool = False


@app.post("/api/tenders/{tid}/analyze")
def analyze(tid: str, opts: AnalyzeOpts | None = None):
    t = db.get(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    old = t["result"]
    try:
        new = service.analyze(tid, use_llm=bool(opts and opts.use_llm))
    except SystemExit as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Analysis failed: {e}")
    db.log("analyzed", f"Re-analysed {t['filename']}", tid)
    return {"summary": summary(db.get(tid)), "changes": service.diff(old, new)}


@app.get("/api/tenders/{tid}")
def tender(tid: str):
    t = db.get(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    return {**summary(t), "result": t["result"], "meta": t["meta"]}


@app.get("/api/tenders/{tid}/result")
def result(tid: str, download: bool = False):
    t = db.get(tid)
    if not t or not t["result"]:
        raise HTTPException(404, "No result for this tender")
    body = json.dumps(t["result"], indent=2, ensure_ascii=False)
    headers = {"Content-Disposition": f'attachment; filename="{tid}.json"'} if download else {}
    return Response(body, media_type="application/json", headers=headers)


@app.get("/api/tenders/{tid}/pdf")
def pdf(tid: str):
    t = db.get(tid)
    if not t or not Path(t["path"]).exists():
        raise HTTPException(404, "PDF not found")
    return FileResponse(t["path"], media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{tid}.pdf"'})


@app.get("/api/tenders/{tid}/page/{n}.png")
def page_image(tid: str, n: int, q: str = "", zoom: float = 1.6):
    """One page as an image, with the quote highlighted (so evidence can be checked by eye)."""
    import pymupdf
    t = db.get(tid)
    if not t or not Path(t["path"]).exists():
        raise HTTPException(404, "PDF not found")
    doc = pymupdf.open(t["path"])
    if not 1 <= n <= len(doc):
        raise HTTPException(404, "No such page")
    page = doc[n - 1]
    found = 0
    if q.strip():
        words = q.split()
        for r in page.search_for(q, quads=True):
            page.add_highlight_annot(r)
            found += 1
        if not found:  # long quotes: highlight each line-sized piece we can find
            for i in range(0, len(words), 6):
                for r in page.search_for(" ".join(words[i:i + 6]), quads=True):
                    page.add_highlight_annot(r)
                    found += 1
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True)
    return Response(pix.tobytes("png"), media_type="image/png",
                    headers={"X-Highlights": str(found), "X-Page-Count": str(len(doc)), "Cache-Control": "no-store"})


@app.delete("/api/tenders/{tid}")
def delete(tid: str):
    t = db.get(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    if t["source"] != "upload":
        raise HTTPException(400, "Only uploaded tenders can be removed; the 8 assignment bids stay.")
    with db.conn() as c:
        c.execute("DELETE FROM tenders WHERE id=?", (tid,))
    db.log("deleted", f"Removed {t['filename']}", tid)
    return {"ok": True}


# ---------------- profile ----------------
class ProfileUpdate(BaseModel):
    lines: list[dict] | None = None
    text: str | None = None
    comment: str = ""
    reanalyze: bool = True


@app.get("/api/profile")
def get_profile():
    text = service.PROFILE_PATH.read_text(encoding="utf-8")
    from pipeline.profile import load_profile
    return {"text": text, "lines": service.profile_lines(text), "parsed": load_profile(str(service.PROFILE_PATH)).as_dict(),
            "history": [{k: v for k, v in h.items() if k != "text"} for h in db.profile_history()]}


@app.put("/api/profile")
def put_profile(body: ProfileUpdate):
    old_text = service.PROFILE_PATH.read_text(encoding="utf-8")
    if body.text is not None:
        new_text = body.text
    elif body.lines is not None:
        ids = [l.get("id") for l in body.lines]
        if ids != [l["id"] for l in service.profile_lines(old_text)]:
            raise HTTPException(400, "Profile line ids (P1, P2 ...) must be kept in order.")
        new_text = service.render_profile(old_text, body.lines)
    else:
        raise HTTPException(400, "Send 'lines' or 'text'.")
    if len(service.profile_lines(new_text)) < 1:
        raise HTTPException(400, "No P-lines found in the new profile.")
    service.PROFILE_PATH.write_text(new_text, encoding="utf-8")
    db.add_profile_version(new_text, body.comment or "Edited in the web app")
    db.log("profile", f"Profile saved{': ' + body.comment if body.comment else ''}")
    changes = service.reanalyze_all() if body.reanalyze else []
    return {"ok": True, "changes": changes}


@app.post("/api/profile/restore/{version_id}")
def restore_profile(version_id: int):
    with db.conn() as c:
        r = c.execute("SELECT * FROM profile_history WHERE id=?", (version_id,)).fetchone()
    if not r:
        raise HTTPException(404, "Version not found")
    service.PROFILE_PATH.write_text(r["text"], encoding="utf-8")
    db.add_profile_version(r["text"], f"Restored version {version_id}")
    return {"ok": True, "changes": service.reanalyze_all()}


@app.post("/api/reanalyze")
def reanalyze_all():
    return service.reanalyze_all()


# ---------------- evaluation & reports ----------------
@app.get("/api/evaluation")
def evaluation(refresh: bool = True):
    key = ROOT / "evaluation" / "answer_key.csv"
    rep = ROOT / "evaluation" / "reports" / "evaluation.json"
    filled = 0
    if key.exists():
        import csv
        with key.open(encoding="utf-8-sig") as f:
            filled = sum(1 for r in csv.DictReader(f) if r["value"].strip())
    if refresh and filled:
        subprocess.run([sys.executable, str(ROOT / "evaluation" / "compare.py")], cwd=str(ROOT), capture_output=True)
    report = json.loads(rep.read_text(encoding="utf-8")) if rep.exists() and filled else None
    return {"key_exists": key.exists(), "key_values_filled": filled, "report": report}


@app.get("/api/reports")
def reports():
    items = [{"id": t["id"], "decision": t["decision"], "json": f"/api/tenders/{t['id']}/result?download=true"}
             for t in db.all_tenders() if t["result"]]
    return {"tenders": items, "zip": "/api/reports/outputs.zip",
            "evaluation_md": "/api/reports/evaluation.md", "answer_key": "/api/reports/answer_key.csv"}


@app.get("/api/reports/outputs.zip")
def outputs_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for t in db.all_tenders():
            if t["result"]:
                z.writestr(f"{t['id']}.json", json.dumps(t["result"], indent=2, ensure_ascii=False))
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": 'attachment; filename="nurture-outputs.zip"'})


@app.get("/api/reports/evaluation.md")
def evaluation_md():
    p = ROOT / "evaluation" / "reports" / "evaluation.md"
    if not p.exists():
        raise HTTPException(404, "No evaluation report yet. Fill the answer key and run evaluation/compare.py.")
    return FileResponse(p, media_type="text/markdown", filename="evaluation.md")


@app.get("/api/reports/answer_key.csv")
def answer_key():
    p = ROOT / "evaluation" / "answer_key.csv"
    if not p.exists():
        raise HTTPException(404, "No answer key file yet.")
    return FileResponse(p, media_type="text/csv", filename="answer_key.csv")


@app.get("/api/activity")
def activity():
    return db.activity()


# ---------------- built frontend (optional) ----------------
DIST = ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
