import asyncio
import json
import time
from pathlib import Path

from app.benchmark.loader import load_all_tasks
from app.benchmark.v2 import V2BenchmarkRunner
from app.llm.groq import GroqProvider
from app.tools import build_default_tool_registry


async def main():
    timestamp = int(time.time())
    print("=== Starting NEXUS live benchmark (54 missions) ===", flush=True)
    print(f"Timestamp: {timestamp}", flush=True)
    print("Provider: Groq, Model: openai/gpt-oss-120b", flush=True)
    print("Budget: max_missions=54, max_campaign_calls=300, max_mission_calls=10", flush=True)

    runner = V2BenchmarkRunner(
        llm=GroqProvider(),
        tools=build_default_tool_registry(),
        repetitions=1,
        max_missions=54,
        max_campaign_calls=300,
        max_mission_calls=10,
        seed=42,
    )

    tasks = load_all_tasks()
    print(f"Loaded {len(tasks)} benchmark tasks.", flush=True)

    schedule = runner.plan_schedule(tasks)
    print(f"Planned schedule: {len(schedule)} missions.", flush=True)
    for i, (rep, t, cond) in enumerate(schedule, 1):
        cat = t.category.value if hasattr(t.category, "value") else str(t.category)
        print(f"  {i:2d}. [Rep {rep}] Task {t.task_id} ({cat}) -> {cond.value}", flush=True)

    print("\nExecuting campaign...", flush=True)
    t0 = time.time()
    res = await runner.run_campaign(
        tasks=tasks,
        campaign_name="nexus_live_benchmark",
    )
    t1 = time.time()
    print(f"\nCampaign execution finished in {t1 - t0:.1f}s.", flush=True)

    out = Path(f"benchmarks/results/live_benchmark_{timestamp}.json")
    res.write_json(out)
    print(f"Persisted full campaign results to: {out}", flush=True)

    summary_path = Path(f"benchmarks/results/live_benchmark_summary_{timestamp}.json")
    summary_data = {
        "timestamp": timestamp,
        "duration_seconds": round(t1 - t0, 1),
        "total_missions_attempted": len(res.trajectories),
        "budget_report": res.budget_report,
        "metrics_by_condition": res.metrics_by_condition,
        "artifact_path": str(out),
    }
    summary_path.write_text(json.dumps(summary_data, indent=2), encoding="utf-8")
    print(f"Persisted summary to: {summary_path}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
