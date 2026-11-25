# Benchmarks

- `tasks/` – 18 task definitions (6 per fixture repo).
- `hidden_tests/` – acceptance tests only the independent evaluator runs. Agents never see them.
- `phase8_final_analysis.json` – metrics from the 54-mission live pilot.
- `results/live_pilot_*.json` – raw trajectories and summary for that pilot.

Recreate the fixture repos with `python scripts/setup_benchmark_repos.py`.
