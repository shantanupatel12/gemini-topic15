"""Command line entry point."""
from __future__ import annotations

import argparse
import json
import sys

from .runner import TASKS, guardrail_demos, run_task


def main(preset: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Topic 15 Gemini tasks")
    if preset is None:
        parser.add_argument("command", choices=[*TASKS, "guardrails", "evidence"])
    parser.add_argument("--mode", choices=["live", "rehearsal"], default="live")
    args = parser.parse_args()
    command = preset[0] if preset else args.command
    if command == "evidence":
        from .evidence import capture
        sys.exit(0 if capture(args.mode) else 1)
    result = guardrail_demos(args.mode) if command == "guardrails" else run_task(command, args.mode)
    result.pop("log", None)
    for demo in result.get("demos", []):
        demo.pop("log", None)
    print(json.dumps(result, indent=2, default=str))
    sys.exit(0 if result["passed"] else 1)
