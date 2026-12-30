# Before you submit

1. Set `GEMINI_API_KEY`, then run `python run.py evidence`. Check every line says PASS and read the outputs.
   Task 5 may FAIL if the filter blocks none of the probes; try your own mild probe in the dashboard.
2. Swap in your Topic 1 agent loop in `gemini_agent/agent_loop.py` if you have it.
3. Edit the reflection in README.md and add your live findings.
4. The ZIP has no git history. Start it with `git init -b main && git add -A && git commit -m "Gemini Topic 15"`,
   then commit each later change (live evidence, your Topic 1 loop, your reflection) separately.
5. Create an empty public GitHub repository, then `git remote add origin <url> && git push -u origin main`.
6. Record the video (outline below) and submit both links in the LMS.

## Video outline (about 5 minutes)
1. Project tree and README; show the key is only an environment variable (do not show its value).
2. Dashboard in live mode: tasks 1 to 5, showing result, log and trace for each.
3. `python run.py guardrails`: point to each limit, timeout, retry, budget and quarantine line.
4. Stretch: compare the two planners.
5. `python -m pytest -v`, then `python scripts/check_secrets.py`.
6. Limitations: rehearsal versus live.

## LMS description (edit after your live run)
Implemented a guarded Gemini agent with google-genai: env-only setup, a function-calling loop, JSON schema
validation, receipt extraction from an image, safety-block handling, traces, metrics, tests and a local
dashboard. Challenges: a retired starter model and the SDK's move to httpx2, which broke timeout handling
until fixed. Limitations: offline tests use scripted replies; one synthetic receipt; local token estimates.
