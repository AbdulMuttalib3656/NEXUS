# Results

All numbers below come from data in this repo. Nothing is estimated.

## Live pilot – 54 missions

18 benchmark tasks × 3 conditions, run against a live LLM (Groq, `openai/gpt-oss-120b`).
Every result was judged by the containerized hidden evaluator. Raw data is in
`benchmarks/results/live_pilot_54m_1790862404.json` and the metrics are in
`benchmarks/phase8_final_analysis.json`.

| Condition | Passed hidden tests | Failed | Incomplete | False releases |
|---|---|---|---|---|
| A – single generalist agent | 12 / 18 (66.7%) | 4 | 2 | 0 |
| B – loosely coordinated agents | 4 / 18 (22.2%) | 14 | 0 | 0 |
| C – NEXUS (state machine) | 7 / 18 (38.9%) | 11 | 0 | 0 |

The pilot used 109 LLM calls out of a hard budget of 150.

What the pilot showed:

- **Vs loose coordination:** with the same agents, putting them under the state machine
  raised the pass rate from 22.2% to 38.9%, 1.75× better.
- **Reliability:** NEXUS finished every mission in a clean terminal state (0 incomplete),
  while the single agent left 2 runs hanging. Its one recovery attempt succeeded.
- **No false releases:** no condition released code that then failed the hidden
  tests.
- **Vs a single agent:** on these short tasks, a single agent still scored higher.
  The extra phases cost LLM calls and leave more chances to fail. Closing this gap
  (fewer handoffs on easy tasks) is the main open problem.

## Software quality

| Metric | Value |
|---|---|
| Unit + security tests | 368 passing (CI on Python 3.11 and 3.12) |
| Docker integration tests | 22 passing in CI |
| Line coverage (`app/`) | 78.8% |
| Application code | ~11.8k lines of Python |
| Test code | ~8.2k lines across 52 test files |
