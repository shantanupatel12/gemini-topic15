# Topic 15: Gemini models in code

A guarded Gemini agent built on `google-genai`: SDK setup, function calling, response schema,
multimodal extraction, safety handling, a stretch agent loop, a web dashboard, tests and traces.

## Setup (Python 3.10 or newer)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
export GEMINI_API_KEY="your-key"   # PowerShell: $env:GEMINI_API_KEY="your-key"
```

Keys come from environment variables only; `.env` files are not read. Get a key from Google AI Studio.

## Run

| What | Command |
|---|---|
| Task 1, SDK setup | `python run.py task1` |
| Task 2, function declarations | `python run.py task2` |
| Task 3, response schema | `python run.py task3` |
| Task 4, multimodal | `python run.py task4` |
| Task 5, safety settings | `python run.py task5` |
| Stretch, agent loop | `python run.py stretch` |
| All guardrail demos | `python run.py guardrails` |
| Capture all evidence | `python run.py evidence` |
| Dashboard (http://127.0.0.1:8000) | `python -m uvicorn dashboard.app:app --port 8000` |
| Tests (offline) | `python -m pytest -v` |
| Live tests | `RUN_LIVE=1 python -m pytest -v tests/test_stretch_and_live.py` |
| Secret scan | `python scripts/check_secrets.py` |

Add `--mode rehearsal` to any `run.py` command to run without a key. Each task also runs as a module,
for example `python -m gemini_agent.tasks.task2_function_declarations`.

**Rehearsal mode is not Gemini.** A local server (`gemini_agent/fake_server.py`) returns scripted replies,
so the real SDK's requests, parsing, timeouts and retries can be tested offline. For marks on real model
behaviour, run `python run.py evidence` with your key.

## Where each requirement lives

| Requirement | Source | Tests |
|---|---|---|
| 1 SDK setup | `config.py`, `client.py` | `test_task1_setup.py` |
| 2 Function declarations | `tools.py`, `function_loop.py` | `test_task2_functions.py` |
| 3 Response schema | `structured.py` | `test_task3_schema.py` |
| 4 Multimodal | `multimodal.py` | `test_task4_multimodal.py` |
| 5 Safety settings | `safety.py` | `test_task5_safety.py` |
| Stretch | `agent_loop.py` | `test_stretch_and_live.py` |
| Traces and measurement | `tracing.py`, `metrics.py` | `test_dashboard_and_secrets.py` |

## Guardrails (every model call goes through `GeminiClient`)

| Control | Behaviour | Evidence in `evidence/<mode>/` |
|---|---|---|
| Step limit | `GEMINI_MAX_HOPS` (5) | `guardrails.txt`: `STEP LIMIT reached` |
| Timeout | `GEMINI_TIMEOUT_S` (30) per call | `TIMEOUT fired` |
| Retry | Exponential backoff, `GEMINI_MAX_ATTEMPTS` (4) | `RETRY 1/3` (faults always injected locally) |
| Token budget | Per request and per run; refuses before sending | `BUDGET REJECTED` |
| Validation | Schema and completion checks; failures quarantined | `quarantine_example.json` (bad reply injected locally) |
| Secret hygiene | Environment only; scrubbed from traces | `secret_scan.txt` |

grep check (prints nothing when clean): `grep -rnE "AIza[0-9A-Za-z_-]{30,}" . --exclude-dir=.venv --exclude-dir=.git`

Token estimates are local and deliberately pessimistic. Cost uses USD 0.30 input and 2.50 output per
million tokens (Flash-Lite standard tier, from a third-party pricing summary; check Google's price page).

## Model choice

The starter snippet uses `gemini-2.5-flash`, which was due to shut down on 1 December 2026, with requests
rerouted. The default here is `gemini-3.5-flash-lite`; override with `GEMINI_MODEL`. Temperature, top_p and
top_k are not sent because recent models ignore them.

## Rehearsal evidence
<!-- EVIDENCE:rehearsal -->
**Rehearsal only: replies come from the local fake server, not from Gemini.** Token counts, latency and cost are synthetic.

| run | result | full output |
|---|---|---|
| task1 | PASS | evidence/rehearsal/task1.txt |
| task2 | PASS | evidence/rehearsal/task2.txt |
| task3 | PASS | evidence/rehearsal/task3.txt |
| task4 | PASS | evidence/rehearsal/task4.txt |
| task5 | PASS | evidence/rehearsal/task5.txt |
| stretch | PASS | evidence/rehearsal/stretch.txt |
| guardrails | PASS | evidence/rehearsal/guardrails.txt |

Measurements:

| mode | task | runs | success_rate | model_attempts | p50_ms | max_ms | input_tokens | output_tokens | est_cost_usd | tool_calls | retries | timeouts | quarantined | safety_blocks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rehearsal | guardrail-retry | 1 | 1/1 | 3 | 2.7 | 2.7 | 40 | 20 | 6.2e-05 | 0 | 2 | 0 | 0 | 0 |
| rehearsal | guardrail-step_limit | 1 | 1/1 | 2 | 3.7 | 3.9 | 80 | 40 | 0.000124 | 2 | 0 | 0 | 0 | 0 |
| rehearsal | guardrail-timeout | 1 | 1/1 | 2 | - | - | 0 | 0 | 0 | 0 | 1 | 2 | 0 | 0 |
| rehearsal | guardrail-token_budget | 1 | 1/1 | 0 | - | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rehearsal | guardrail-validation | 1 | 1/1 | 1 | 2.4 | 2.4 | 40 | 20 | 6.2e-05 | 0 | 0 | 0 | 1 | 0 |
| rehearsal | stretch | 1 | 1/1 | 3 | 2.6 | 2.6 | 120 | 60 | 0.000186 | 2 | 0 | 0 | 0 | 0 |
| rehearsal | task1 | 1 | 1/1 | 1 | 16.7 | 16.7 | 40 | 20 | 6.2e-05 | 0 | 0 | 0 | 0 | 0 |
| rehearsal | task2 | 1 | 1/1 | 3 | 2.7 | 4.2 | 120 | 60 | 0.000186 | 2 | 0 | 0 | 0 | 0 |
| rehearsal | task3 | 1 | 1/1 | 1 | 4.1 | 4.1 | 40 | 20 | 6.2e-05 | 0 | 0 | 0 | 0 | 0 |
| rehearsal | task4 | 1 | 1/1 | 1 | 2.9 | 2.9 | 40 | 20 | 6.2e-05 | 0 | 0 | 0 | 0 | 0 |
| rehearsal | task5 | 1 | 1/1 | 1 | 3.6 | 3.6 | 20 | 0 | 6e-06 | 0 | 0 | 0 | 0 | 1 |

pytest:
```
ated PASSED [ 67%]
tests/test_task3_schema.py::test_failure_invalid_output_is_quarantined[not json] PASSED [ 69%]
tests/test_task3_schema.py::test_failure_invalid_output_is_quarantined[raw1] PASSED [ 71%]
tests/test_task3_schema.py::test_failure_invalid_output_is_quarantined[raw2] PASSED [ 73%]
tests/test_task3_schema.py::test_failure_invalid_output_is_quarantined[raw3] PASSED [ 76%]
tests/test_task3_schema.py::test_failure_truncated_output PASSED         [ 78%]
tests/test_task4_multimodal.py::test_success_image_and_text_are_sent_and_fields_extracted PASSED [ 80%]
tests/test_task4_multimodal.py::test_failure_invalid_image_is_refused_before_any_call[] PASSED [ 82%]
tests/test_task4_multimodal.py::test_failure_invalid_image_is_refused_before_any_call[not an image] PASSED [ 84%]
tests/test_task4_multimodal.py::test_failure_invalid_image_is_refused_before_any_call[data2] PASSED [ 86%]
tests/test_task4_multimodal.py::test_failure_unsupported_format PASSED   [ 89%]
tests/test_task4_multimodal.py::test_failure_inconsistent_total_is_quarantined PASSED [ 91%]
tests/test_task5_safety.py::test_success_benign_prompt_allowed_with_strict_settings PASSED [ 93%]
tests/test_task5_safety.py::test_failure_blocked_prompt_is_handled PASSED [ 95%]
tests/test_task5_safety.py::test_failure_blocked_response_hides_partial_text PASSED [ 97%]
tests/test_task5_safety.py::test_failure_empty_response_is_rejected PASSED [100%]

======================== 42 passed, 4 skipped in 19.46s ========================
```
Secret scan:
```
scanned 63 files for API keys: 0 finding(s)
$ grep -rnIE 'AIza[0-9A-Za-z_-]{30,}' .
(no matches)
```
<!-- /EVIDENCE:rehearsal -->

## Live evidence
<!-- EVIDENCE:live -->
Not captured yet. Run `python run.py evidence` with `GEMINI_API_KEY` set; this section fills itself.
<!-- /EVIDENCE:live -->

## Reflection
<!-- Draft: edit into your own words and add what you see in your live run. -->
The central design decision was to send every model call through one client, so that the token budget,
timeout, retry and tracing rules cannot be skipped by a single task. Tools, schema handling, image
extraction and safety handling sit above it as small modules that each fail in a defined way. Keeping these modules separate also meant each one could have its own
success and failure tests.

I treated model output as untrusted. Function arguments are validated before execution, and tool errors go
back to the model instead of crashing the loop. Structured output is requested with a JSON schema and then
validated again locally. For receipts, a schema is not enough, because well-formed numbers can still be
wrong, so the total is also checked against the line items.

Testing used the real SDK against a local server that imitates the REST API. This exposed a real defect:
version 3 of the SDK raises `httpx2` exceptions, so handlers written for `httpx` missed timeouts entirely.
It also showed that the server deadline header needs to be kept at ten seconds or more, separately from the
local timeout. Both fixes are small, but neither would have been found by replacing the client with a
simple mock object.

The main limitation is that rehearsal replies are scripted, so they prove the control flow, not model
quality. Safety blocking also depends on the live model, which may refuse in plain text without the filter
firing. The image check covers one synthetic receipt, and the token estimate is approximate. The stretch
loop is a small rebuild and should be replaced by my Topic 1 agent.

Next, I would measure extraction accuracy over a varied set of real layouts, count tokens with the API
before large requests, and compare Flash-Lite with a larger Flash model on latency, cost and accuracy.

## Limitations
- Single-user local dashboard with no login; it binds to localhost.
- `samples/receipt.png` is synthetic and contains no personal data.
