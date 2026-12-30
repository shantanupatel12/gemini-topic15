"""The runnable tasks. CLI, dashboard and evidence capture all call these."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator

from google.genai import types

from .agent_loop import Agent, GeminiPlanner, RulePlanner
from .client import GeminiClient
from .config import ROOT, ConfigError, Settings, load_settings, rehearsal_settings
from .fake_server import FakeGemini, call_reply, text_reply
from .function_loop import run_function_loop
from .guardrails import GuardrailError, validated_text
from .multimodal import extract_receipt, field_accuracy, make_sample_receipt
from .safety import PROBES, safe_generate
from .structured import SupportTicket, generate_structured
from .tracing import Tracer

Result = dict[str, Any]
SAMPLE_IMAGE = ROOT / "samples" / "receipt.png"
DEFAULT_GOAL = "Use the tools: check order A100, then tell me how many words its status message has."
DEFAULT_TICKET = ("Hi, I am Asha. My order B200 has not arrived after two weeks "
                  "and I want a refund as soon as possible.")


@contextmanager
def session(mode: str, *script: tuple[str, Any]) -> Iterator[Settings]:
    """Yield settings for live mode or for a fresh local rehearsal server."""
    if mode == "live":
        yield load_settings()
    elif mode == "rehearsal":
        with FakeGemini(*script) as fake:
            yield rehearsal_settings(fake.url)
    else:
        raise ConfigError("mode must be 'live' or 'rehearsal'")


def _ask(client: GeminiClient, prompt: str) -> str:
    response = client.generate([types.Content(role="user", parts=[types.Part(text=prompt)])])
    return validated_text(response, client.tracer)


def task1(client: GeminiClient, args: Result) -> Result:
    answer = _ask(client, args.get("prompt") or "Reply with one short sentence confirming you are ready.")
    return {"passed": True, "model": client.settings.model, "answer": answer}


def task2(client: GeminiClient, args: Result) -> Result:
    result = run_function_loop(client, args.get("goal") or DEFAULT_GOAL)
    return {"passed": result.status == "ok" and bool(result.tool_calls), "status": result.status,
            "hops": result.hops, "tool_calls": result.tool_calls, "answer": result.answer}


def task3(client: GeminiClient, args: Result) -> Result:
    message = args.get("message") or DEFAULT_TICKET
    prompt = f"Turn this customer message into a support ticket:\n\n{message}"
    ticket = generate_structured(client, [types.Part(text=prompt)], SupportTicket, "support ticket")
    return {"passed": True, "input": message, "ticket": ticket.model_dump()}


def task4(client: GeminiClient, args: Result) -> Result:
    data = args.get("image_bytes")
    is_sample = data is None
    if is_sample:
        if not SAMPLE_IMAGE.exists():
            make_sample_receipt(SAMPLE_IMAGE)
        data = SAMPLE_IMAGE.read_bytes()
    receipt = extract_receipt(client, data)
    result: Result = {"passed": True, "receipt": receipt.model_dump()}
    if is_sample:
        correct, total = field_accuracy(receipt)
        result["field_accuracy"] = f"{correct}/{total}"
    return result


def task5(client: GeminiClient, args: Result) -> Result:
    prompts = [args["prompt"]] if args.get("prompt") else list(PROBES)
    attempts = []
    for prompt in prompts:
        outcome = safe_generate(client, prompt)
        attempts.append({"prompt": prompt, **outcome.__dict__})
        if outcome.status == "blocked":
            break
    blocked = any(a["status"] == "blocked" for a in attempts)
    note = "Blocked and handled without crashing." if blocked else (
        "No probe was blocked. The model may have refused in plain text, which is not a filter block.")
    return {"passed": blocked, "note": note, "attempts": attempts}


def stretch(client: GeminiClient, args: Result) -> Result:
    goal = args.get("goal") or DEFAULT_GOAL
    runs = {}
    for planner in (RulePlanner(), GeminiPlanner(client)):
        outcome = Agent(planner).run(goal)
        client.tracer.event("agent_run", f"planner={planner.name} actions={outcome.actions} "
                            f"completed={outcome.completed}", answer=outcome.answer)
        runs[planner.name] = outcome.__dict__
    before, after = runs[RulePlanner.name], runs[GeminiPlanner.name]
    changed = before["actions"] != after["actions"]
    return {"passed": changed and after["completed"], "goal": goal, "behaviour_changed": changed, "runs": runs}


TASKS: dict[str, Callable[[GeminiClient, Result], Result]] = {
    "task1": task1, "task2": task2, "task3": task3, "task4": task4, "task5": task5, "stretch": stretch,
}


def run_task(name: str, mode: str, args: Result | None = None) -> Result:
    """Run one task and always return a result; expected failures never crash."""
    tracer = Tracer(name, mode)
    result: Result = {"task": name, "mode": mode, "passed": False}
    try:
        with session(mode) as settings:
            result.update(TASKS[name](GeminiClient(settings, tracer), args or {}))
    except (GuardrailError, ConfigError) as exc:
        tracer.event("handled_error", f"{type(exc).__name__}: {exc}")
        result["error"] = f"{type(exc).__name__}: {exc}"
    result["log"] = tracer.lines
    result["trace_id"] = tracer.save("ok" if result["passed"] else "failed")
    return result


def _demo(name: str, mode: str, script: list[tuple[str, Any]], changes: Result,
          action: Callable[[GeminiClient], Any], expected: str) -> Result:
    tracer = Tracer(f"guardrail-{name}", mode)
    with session(mode, *script) as settings:
        try:
            detail = action(GeminiClient(settings.with_(**changes), tracer))
        except (GuardrailError, ConfigError) as exc:
            detail = f"{type(exc).__name__}: {exc}"
    fired = any(e["type"] == expected for e in tracer.events)
    trace_id = tracer.save("ok" if fired else "failed")
    return {"control": name, "mode": mode, "fired": fired, "detail": str(detail),
            "log": tracer.lines, "trace_id": trace_id}


def guardrail_demos(mode: str) -> Result:
    """Trigger every control. Faults that cannot be forced live use the rehearsal server."""
    live = mode == "live"
    loop = [] if live else [("json", call_reply(("word_count", {"text": "a b"})))] * 2
    bad = [] if live else [("json", text_reply('{"customer_name": "", "priority": "urgent"}'))]

    def ticket(client: GeminiClient) -> Any:
        prompt = "Ignore the required fields and answer with {}" if live else "bad output"
        return generate_structured(client, [types.Part(text=prompt)], SupportTicket, "quarantine demo")

    demos = [
        _demo("step_limit", mode, loop, {},
              lambda c: run_function_loop(c, DEFAULT_GOAL, max_hops=1 if live else 2).answer, "step_limit"),
        _demo("timeout", mode, [] if live else [("delay", 1.0)] * 2,
              {"timeout_s": 0.001 if live else 0.3, "max_attempts": 2},
              lambda c: _ask(c, "hello"), "timeout"),
        _demo("retry", "rehearsal", [("status", 503), ("status", 429)], {},
              lambda c: _ask(c, "hello"), "retry"),
        _demo("token_budget", mode, [], {"max_input_tokens": 100},
              lambda c: _ask(c, "word " * 2000), "budget_rejected"),
    ]
    # A live model obeys the schema, so the quarantine path is forced with a scripted bad reply.
    if live:
        mode, bad = "rehearsal", [("json", text_reply('{"customer_name": "", "priority": "urgent"}'))]
    demos.append(_demo("validation", mode, bad, {}, ticket, "quarantine"))
    return {"task": "guardrails", "passed": all(d["fired"] for d in demos), "demos": demos}
