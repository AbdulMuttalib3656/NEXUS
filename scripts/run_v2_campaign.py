"""Run and persist the fully crossed Phase 7 V2 campaign.

The default is one repeated A/B/C pass over the validated 18-task corpus:
54 missions, with every trajectory and independent evaluation persisted.
Use ``--repetitions 3`` for the design's proposed three-repetition run.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.benchmark.loader import load_all_tasks
from app.benchmark.stub_llm import StateAwareStubLLM
from app.benchmark.v2 import V2BenchmarkRunner
from app.tools.base import ToolRegistry


async def main(repetitions: int, output: Path) -> None:
    tasks = load_all_tasks()
    result = await V2BenchmarkRunner(
        llm=StateAwareStubLLM(),
        tools=ToolRegistry(),
        repetitions=repetitions,
        max_steps_per_mission=20,
        max_recovery_attempts=3,
    ).run_campaign(tasks=tasks, campaign_name="v2_condition_abc")
    result.write_json(output)
    print(json.dumps({
        "output": str(output),
        "missions": len(result.trajectories),
        "metrics_by_condition": result.metrics_by_condition,
    }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("benchmarks/v2_results.json"))
    args = parser.parse_args()
    asyncio.run(main(args.repetitions, args.output))