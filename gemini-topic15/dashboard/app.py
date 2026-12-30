"""Run: python -m uvicorn dashboard.app:app --port 8000   (binds to localhost)"""
from __future__ import annotations

import base64
import binascii
import os
import re
import subprocess
import sys
import threading
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from gemini_agent.config import ROOT, output_dir
from gemini_agent.metrics import load_traces, summarise
from gemini_agent.multimodal import SAMPLE_TRUTH, make_sample_receipt
from gemini_agent.runner import SAMPLE_IMAGE, TASKS, guardrail_demos, run_task
from gemini_agent.tracing import scrub

app = FastAPI(title="Gemini Topic 15 dashboard", docs_url=None, redoc_url=None)
# Localhost only: this also stops other sites reaching it through DNS rebinding.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")])
LOCK = threading.Lock()


class RunRequest(BaseModel):
    task: Literal["task1", "task2", "task3", "task4", "task5", "stretch", "guardrails"]
    mode: Literal["live", "rehearsal"] = "rehearsal"
    text: str = Field(default="", max_length=20000)
    image_base64: str = Field(default="", max_length=6_000_000)


TEXT_ARG = {"task1": "prompt", "task2": "goal", "task3": "message", "task5": "prompt", "stretch": "goal"}


@app.middleware("http")
async def require_header(request: Request, call_next):
    # A custom header cannot be sent cross-site without a CORS preflight, which we never allow.
    if request.method == "POST" and request.headers.get("x-dashboard") != "1":
        return JSONResponse({"detail": "missing X-Dashboard header"}, status_code=403)
    return await call_next(request)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "dashboard" / "static" / "index.html")


@app.get("/sample.png")
def sample() -> FileResponse:
    if not SAMPLE_IMAGE.exists():
        make_sample_receipt(SAMPLE_IMAGE)
    return FileResponse(SAMPLE_IMAGE)


@app.get("/api/status")
def status() -> dict:
    return {"key_present": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
            "model": os.environ.get("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite",
            "tasks": [*TASKS, "guardrails"], "sample_total": SAMPLE_TRUTH["total"]}


@app.post("/api/run")
def run(body: RunRequest) -> dict:
    args: dict = {}
    if body.text.strip() and body.task in TEXT_ARG:
        args[TEXT_ARG[body.task]] = body.text.strip()
    if body.image_base64 and body.task == "task4":
        try:
            args["image_bytes"] = base64.b64decode(body.image_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(400, "image is not valid base64") from exc
    if not LOCK.acquire(blocking=False):
        raise HTTPException(409, "another run is in progress")
    try:
        return guardrail_demos(body.mode) if body.task == "guardrails" else run_task(body.task, body.mode, args)
    finally:
        LOCK.release()


@app.get("/api/traces")
def traces() -> list[dict]:
    keys = ("trace_id", "task", "mode", "status", "started", "duration_ms")
    return [{k: t[k] for k in keys} for t in reversed(load_traces())][:200]


@app.get("/api/traces/{trace_id}")
def trace(trace_id: str) -> FileResponse:
    if not re.fullmatch(r"[A-Za-z0-9_\-]{1,100}", trace_id):
        raise HTTPException(400, "bad trace id")
    path = output_dir() / "traces" / f"{trace_id}.json"
    if not path.is_file():
        raise HTTPException(404, "trace not found")
    return FileResponse(path, media_type="application/json")


@app.get("/api/logs")
def logs() -> dict:
    path = output_dir() / "logs" / "gemini.log"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()[-300:] if path.exists() else []
    return {"lines": lines}


@app.get("/api/metrics")
def metrics() -> list[dict]:
    return summarise(load_traces())


@app.post("/api/tests")
def tests() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in {"RUN_LIVE", "GEMINI_API_KEY", "GEMINI_OUTPUT_DIR"}}
    if not LOCK.acquire(blocking=False):
        raise HTTPException(409, "another run is in progress")
    try:
        done = subprocess.run([sys.executable, "-m", "pytest", "-v", "-p", "no:cacheprovider"], cwd=ROOT,
                              env=env, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "tests exceeded 300 seconds") from exc
    finally:
        LOCK.release()
    return {"passed": done.returncode == 0, "output": scrub(done.stdout + done.stderr)}
