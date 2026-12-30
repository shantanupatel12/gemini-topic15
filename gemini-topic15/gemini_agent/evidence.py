"""Run everything and save real output to evidence/<mode>/ and the README."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

from .config import ROOT, output_dir
from .metrics import load_traces, markdown_table, summarise
from .runner import TASKS, guardrail_demos, run_task

LABEL = {
    "live": "Captured against the real Gemini API.",
    "rehearsal": ("**Rehearsal only: replies come from the local fake server, not from Gemini.** "
                  "Token counts, latency and cost are synthetic."),
}


def _command(*args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in {"RUN_LIVE", "GEMINI_OUTPUT_DIR"}}
    done = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    return (done.stdout + done.stderr).strip()


def _text(result: dict) -> str:
    log = "\n".join(result.pop("log", []))
    for demo in result.get("demos", []):
        log += f"\n--- {demo['control']} ---\n" + "\n".join(demo.pop("log", []))
    return f"LOG\n{log}\n\nRESULT\n{json.dumps(result, indent=2, default=str)}\n"


def _write_readme(mode: str, body: str) -> None:
    path = ROOT / "README.md"
    if not path.exists():
        return
    start, end = f"<!-- EVIDENCE:{mode} -->", f"<!-- /EVIDENCE:{mode} -->"
    text = path.read_text(encoding="utf-8")
    if start in text and end in text:
        head, rest = text.split(start, 1)
        path.write_text(f"{head}{start}\n{body}\n{end}{rest.split(end, 1)[1]}", encoding="utf-8")


def capture(mode: str) -> bool:
    folder = ROOT / "evidence" / mode
    folder.mkdir(parents=True, exist_ok=True)
    summary, trace_ids, passed = [], [], True
    for name in [*TASKS, "guardrails"]:
        result = guardrail_demos(mode) if name == "guardrails" else run_task(name, mode)
        ids = [d["trace_id"] for d in result.get("demos", [])] or [result["trace_id"]]
        trace_ids += ids
        ok = result["passed"]
        passed &= ok
        text = _text(result)
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")
        summary.append(f"| {name} | {'PASS' if ok else 'FAIL'} | evidence/{mode}/{name}.txt |")
        print(f"{name}: {'PASS' if ok else 'FAIL'}")
    traces = [t for t in load_traces() if t["trace_id"] in trace_ids]
    table = markdown_table(summarise(traces))
    tests = _command("-m", "pytest", "-v", "-p", "no:cacheprovider")
    secrets = _command("scripts/check_secrets.py")
    if shutil.which("grep"):
        command = ["grep", "-rnIE", "AIza[0-9A-Za-z_-]{30,}", ".", "--exclude-dir=.venv", "--exclude-dir=.git"]
        found = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=60)
        secrets += f"\n$ grep -rnIE 'AIza[0-9A-Za-z_-]{{30,}}' .\n{found.stdout or '(no matches)'}"
    (folder / "metrics.md").write_text(f"{LABEL[mode]}\n\n{table}\n", encoding="utf-8")
    (folder / "pytest.txt").write_text(tests + "\n", encoding="utf-8")
    (folder / "secret_scan.txt").write_text(secrets + "\n", encoding="utf-8")
    rejected = sorted((output_dir() / "quarantine").glob("*.json"), key=lambda f: f.stat().st_mtime)
    if rejected:
        (folder / "quarantine_example.json").write_text(rejected[-1].read_text(encoding="utf-8"), encoding="utf-8")
    body = "\n".join([LABEL[mode], "", "| run | result | full output |", "|---|---|---|", *summary, "",
                      "Measurements:", "", table, "", "pytest:", "```", tests[-1500:], "```",
                      "Secret scan:", "```", secrets, "```"])
    _write_readme(mode, body)
    print(f"saved to evidence/{mode}/")
    return passed and "failed" not in tests and "0 finding" in secrets
