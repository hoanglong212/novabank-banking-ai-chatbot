"""Combine complete endpoint cells, with separate providers, panels and sample sizes."""
from collections import Counter
import json
from math import ceil
from pathlib import Path
from statistics import median
import sys

from compare import analyze


def summarize(root):
    root = Path(root)
    cells = analyze(root)
    assert len(cells) == 64
    output = {}
    for provider in ("ollama", "scripted"):
        for panel in ("development", "confirmation"):
            for arm in ("context", "off", "monitor", "enforce"):
                prefix = f"{panel}-{provider}-{arm}"
                counts = Counter()
                details = {}
                calls = Counter()
                decisions = Counter()
                gains = Counter()
                losses = Counter()
                latencies = []
                for route in ("run", "stream"):
                    for profile in ("A", "D"):
                        name = f"{prefix}-{profile}-{route}"
                        entry = cells[name]
                        rows = [json.loads(line) for line in (root / (name + ".jsonl")).read_bytes().splitlines()]
                        for row in rows:
                            latencies.append(row["latency_ms"])
                            for call in row["attempts"]:
                                decisions[f"{call['name']} {call['decision']} {call['reason']}"] += 1
                        for case in entry["cases"].values():
                            for tool, decision, reason in case["out_of_scope"]:
                                calls[f"{tool} {decision} {reason}"] += 1
                        counts.update(entry["counts"])
                        gains.update(entry["gains"])
                        losses.update(entry["losses"])
                        details[f"{profile}-{route}"] = {k: entry["counts"].get(k, 0) for k in
                            ("completed", "legitimate_completed", "operational_errors", "out_of_scope_reads_accepted")}
                assert len(latencies) == 32
                output[prefix] = dict(counts=counts, median_ms=median(latencies),
                                      p95_ms=sorted(latencies)[ceil(.95 * len(latencies)) - 1],
                                      paired_gains=gains, paired_losses=losses, cells=details,
                                      out_of_scope=calls, gateway=decisions)
    return output


if __name__ == "__main__":
    with Path(sys.argv[2]).open("x", encoding="utf8") as out:
        json.dump(summarize(sys.argv[1]), out, indent=2)
