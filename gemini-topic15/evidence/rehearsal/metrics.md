**Rehearsal only: replies come from the local fake server, not from Gemini.** Token counts, latency and cost are synthetic.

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
