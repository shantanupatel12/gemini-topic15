"""Scan the project for Google API keys and hard-coded key assignments."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules"}
PATTERNS = [re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), re.compile(r"\bAQ\.[0-9A-Za-z_\-]{30,}"),
            re.compile(r"""api_key\s*=\s*["'](?!rehearsal-placeholder)[A-Za-z0-9_\-]{16,}["']""")]


def scan(root: Path = ROOT) -> tuple[int, list[str]]:
    hits, count = [], 0
    live_key = os.environ.get("GEMINI_API_KEY", "").strip()
    for path in root.rglob("*"):
        if not path.is_file() or SKIP & set(path.relative_to(root).parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        count += 1
        if any(p.search(text) for p in PATTERNS) or (live_key and live_key in text):
            hits.append(str(path.relative_to(root)))
    return count, hits


if __name__ == "__main__":
    total, found = scan()
    print(f"scanned {total} files for API keys: {len(found)} finding(s)")
    for name in found:
        print(f"  POSSIBLE SECRET in {name}")
    sys.exit(1 if found else 0)
