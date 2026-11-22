"""Project serial wall time from the public stream smoke and the frozen cell inventory."""
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_bytes())
rows = [r for r in data["observations"] if r["submitted"]]
assert data["complete"] and data["public_smoke"] and len(rows) == 12 and all(r["status"] == "OK" for r in rows)
timing = data["timing"]
pairs = len(data["paired_calls"]["inventory"])
turns = 9216
# D has 80 S, 40 N and 20 C sequences. A has 16 fewer S proposal scenarios.
fixtures = (140 + 124) * 2 * 3
groups = fixtures * 4
replay_origins = turns // 2
mean_base_ms = sum(r["latency_ms"] - r.get("replay_capture_ms", 0) for r in rows) / len(rows)
mean_refresh_ms = sum(r["refresh_ms"] for r in rows) / len(rows)
replay_ms = sum(r["replay_overhead_ms"] for r in rows)
parts = {
    "startup_ms": timing["startup_ms"] * 3,
    "fixture_setup_ms": timing["fixture_setup_ms"] / timing["fixtures"] * fixtures,
    "group_overhead_ms": timing["group_overhead_ms"] / timing["group_runs"] * groups,
    "refresh_ms": mean_refresh_ms * turns,
    "chat_ms": mean_base_ms * turns,
}
# Keep peripheral scheduling and evidence I/O visible. Scale this small residual by submissions.
smoke_accounted = (timing["startup_ms"] + timing["fixture_setup_ms"] + timing["group_overhead_ms"] +
                   (mean_base_ms + mean_refresh_ms) * len(rows) + replay_ms)
parts["other_collection_ms"] = max(0, data["collection_wall_ms"] - smoke_accounted) * turns / len(rows)
base = sum(parts.values())
overhead = replay_ms / len(rows) * replay_origins
print(json.dumps({
    "public_submissions": len(rows), "smoke_wall_s": data["collection_wall_ms"]/1000,
    "smoke_chat_mean_ms_without_capture": mean_base_ms, "smoke_pairs": pairs,
    "smoke_replay_ms_including_snapshot": replay_ms,
    "mean_replay_ms_per_call": replay_ms/pairs, "full_submissions": turns,
    "full_fixture_setups": fixtures, "full_group_runs": groups, "full_replay_origin_submissions": replay_origins,
    "projected_counterpart_calls": replay_origins*pairs/len(rows),
    "projected_hours_by_component": {k.removesuffix("_ms"):v/3600000 for k,v in parts.items()},
    "without_replay_hours": base/3600000, "replay_hours": overhead/3600000,
    "with_replay_hours": (base+overhead)/3600000,
}, indent=2))
