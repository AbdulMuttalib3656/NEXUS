"""Live NEXUS benchmark: all 18 tasks, judged by the hidden evaluator.

Saves after every task to benchmarks/results/nexus_benchmark.json and skips tasks
that are already recorded, so it can be stopped (or hit an API limit) and resumed.

    python scripts/run_nexus_benchmark.py            # run / resume
    python scripts/run_nexus_benchmark.py --summary  # print results so far
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from dataclasses import asdict, is_dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.benchmark.loader import load_all_tasks  # noqa: E402
from app.benchmark.runner import V1BenchmarkRunner  # noqa: E402
from app.llm.groq import GroqProvider  # noqa: E402
from app.tools import build_default_tool_registry  # noqa: E402

OUT = Path("benchmarks/results/nexus_benchmark.json")


def _load() -> dict:
    if OUT.exists():
        return json.loads(OUT.read_text(encoding="utf-8"))
    return {"model": "openai/gpt-oss-120b", "tasks": {}}


def _plain(obj):
    if is_dataclass(obj):
        return asdict(obj)
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return obj


def summary(data: dict) -> dict:
    rows = list(data["tasks"].values())
    done = [r for r in rows if not r.get("provider_error")]
    passed = [r for r in done if r["passed"]]
    times = [r["duration_seconds"] for r in passed]
    return {
        "tasks_recorded": len(rows),
        "tasks_scored": len(done),
        "passed_hidden_tests": len(passed),
        "pass_rate": round(len(passed) / len(done) * 100, 1) if done else 0.0,
        "false_releases": sum(1 for r in done if r["released"] and not r["passed"]),
        "median_seconds_to_release": round(statistics.median(times), 1) if times else None,
        "skipped_for_provider_limits": len(rows) - len(done),
    }


async def main() -> None:
    data = _load()
    if "--summary" in sys.argv:
        print(json.dumps(summary(data), indent=2))
        return

    runner = V1BenchmarkRunner(llm=GroqProvider(), tools=build_default_tool_registry())
    for task in load_all_tasks():
        prev = data["tasks"].get(task.task_id)
        if prev and not prev.get("provider_error"):
            continue
        print(f"-> {task.task_id}", flush=True)
        t0 = time.time()
        result = await runner.run_campaign(tasks=[task], campaign_name=f"nexus_{task.task_id}")
        ev = _plain(result.evaluations[0]) if result.evaluations else {}
        snap = result.mission_snapshots[0] if result.mission_snapshots else {}
        state = str(snap.get("state") or snap.get("terminal_state") or "")
        text = json.dumps(snap, default=str).lower()
        data["tasks"][task.task_id] = {
            "terminal_state": state,
            "released": "release" in state.lower(),
            "passed": bool(ev.get("passed")),
            "duration_seconds": round(time.time() - t0, 1),
            "provider_error": "provider" in text and "rate limit" in text and not ev.get("passed"),
            "evaluation": ev,
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        print(f"   {state} passed={data['tasks'][task.task_id]['passed']}", flush=True)

    print(json.dumps(summary(data), indent=2))


if __name__ == "__main__":
    asyncio.run(main())
