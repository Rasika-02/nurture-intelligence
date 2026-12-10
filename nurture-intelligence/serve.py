#!/usr/bin/env python3
"""Start the web app (API + built frontend) on http://127.0.0.1:8000"""
import os
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    env = ROOT / ".env" if (ROOT / ".env").exists() else ROOT / ".env.example"  # .env is git-ignored
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip():
                    os.environ.setdefault(k.strip(), v.strip())
    port = int(os.environ.get("PORT", "8000"))
    print(f"Nurture Intelligence on http://127.0.0.1:{port}")
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=port, reload=False)
