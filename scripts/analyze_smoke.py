import json
from pathlib import Path

results = sorted(Path("benchmarks/results").glob("smoke_test_*.json"))
if not results:
    print("No smoke test artifact found")
    raise SystemExit(1)

data = json.loads(results[-1].read_text())
print("=== BUDGET ===")
print(json.dumps(data.get("budget_report", {}), indent=2))
print("=== TRAJECTORIES ===")
for t in data.get("trajectories", []):
    print(f"  condition={t['condition']} state={t['terminal_state']} events={len(t['events'])} failures={len(t['failures'])}")
    for f in t["failures"]:
        print(f"    failure: category={f['category']} origin={f['state_origin']} raw={str(f.get('raw_output',''))[:120]}")
print("=== TELEMETRY ===")
for tel in data.get("telemetry_records", []):
    print(f"  {tel['condition']}: llm_calls={tel['llm_call_count']} tool_calls={tel['tool_call_count']} tokens={tel['llm_total_tokens']} duration={tel['duration_seconds']}")
    for c in tel.get("llm_calls", []):
        print(f"    call: status={c.get('status')} http={c.get('http_status')} retries={c.get('retries')} latency={c.get('latency_ms')}")
print("=== EVALUATIONS ===")
for ev in data.get("evaluations", []):
    print(f"  {ev['condition']}: passed={ev['passed']} commit={ev.get('evaluated_commit')} container_id={ev.get('container_id')} container_used={ev.get('container_used')}")
    print(f"    test_results={json.dumps(ev.get('test_results', {}))[:200]}")
