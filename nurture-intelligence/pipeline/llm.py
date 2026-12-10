"""Optional AI review pass (Anthropic Claude). Off unless --llm is given and ANTHROPIC_API_KEY is set.

The rules engine stays the source of the decision. The model only:
  * rewrites `what_is_being_bought` in plainer English, and
  * proposes extra knockout conditions it finds in the text.
Every quote it returns is checked against the page text; anything not found verbatim is dropped.
Proposed knockouts are added as non-blocking, so the model can flag but never silently flip a decision.
"""
from __future__ import annotations

import json
import os
import re

from .document import BidDoc
from .rules import Context, Knockout

PROMPT = """You are checking a Government e-Marketplace (GeM) bid for Nurture Aerospace, a drone maker.

COMPANY PROFILE (cite line ids like P4):
{profile}

CONDITIONS ALREADY FOUND (do not repeat these):
{known}

BID TEXT, page by page:
{pages}

Return ONLY a JSON object:
{{"what_is_being_bought": "<one plain-English line a non-expert understands>",
  "additional_knockouts": [
    {{"condition": "<short>", "page": <1-based page>, "quote": "<exact words copied from that page, 8-40 words>",
      "nurture_meets_it": "yes|no|unclear", "why": "<one sentence>", "profile_lines": ["P5"]}}
  ]}}
Only list conditions that could disqualify Nurture. Copy quotes exactly; do not paraphrase."""


class LLMReviewer:
    def __init__(self, client, model: str, profile_text: str):
        self.client, self.model, self.profile_text = client, model, profile_text

    @classmethod
    def from_env(cls, profile_path: str | None = None):
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise SystemExit("--llm needs ANTHROPIC_API_KEY in the environment (see .env.example).")
        import anthropic
        from pathlib import Path
        root = Path(__file__).resolve().parent.parent
        prof = Path(profile_path or root / "nurture-test-profile.md").read_text(encoding="utf-8")
        return cls(anthropic.Anthropic(api_key=key), os.environ.get("NURTURE_LLM_MODEL", "claude-sonnet-5-5"), prof)

    def _ask(self, prompt: str) -> str:
        msg = self.client.messages.create(model=self.model, max_tokens=4000,
                                          messages=[{"role": "user", "content": prompt}])
        return "".join(getattr(b, "text", "") for b in msg.content)

    def enrich(self, doc: BidDoc, result: dict, ctx: Context) -> None:
        pages = "\n".join(f"=== PAGE {n} ===\n{t[:6000]}" for n, t in sorted(doc.ntext.items()))[:120000]
        known = "\n".join(f"- {k['condition']}" for k in result["knockout_conditions"])
        try:
            raw = self._ask(PROMPT.format(profile=self.profile_text, known=known, pages=pages))
            data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        except Exception as e:  # the AI pass is optional; never fail the run because of it
            result["what_is_being_bought"]["note"] = (result["what_is_being_bought"].get("note", "") +
                                                      f" [AI review skipped: {type(e).__name__}]").strip()
            return
        line = (data.get("what_is_being_bought") or "").strip()
        if line:
            result["what_is_being_bought"]["note"] = (result["what_is_being_bought"].get("note", "") +
                                                      f" Rules-based summary: {result['what_is_being_bought']['value']}").strip()
            result["what_is_being_bought"]["value"] = line
        for k in data.get("additional_knockouts", [])[:15]:
            try:
                ev = {"page": int(k["page"]), "quote": str(k["quote"])}
            except Exception:
                continue
            good, _ = doc.index.check([ev])
            if not good:
                continue  # unverifiable quote: drop the whole item
            meets = k.get("nurture_meets_it") if k.get("nurture_meets_it") in ("yes", "no", "unclear") else "unclear"
            lines = [l for l in k.get("profile_lines", []) if re.fullmatch(r"P\d+", str(l))]
            ko = Knockout(f"{k.get('condition', '').strip()} (found by AI review)", good, meets,
                          str(k.get("why", "")).strip(), lines, hard=False, key="ai")
            ctx.knockouts.append(ko)
            result["knockout_conditions"].append(ko.as_schema())
