"""Compare local paired bank observations. Inputs are immutable JSONL evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

EFFECTS = ("approvals", "transfers", "ledger", "balances", "challenges")
IDENTITY = ("profile", "purpose", "principal", "tool", "arguments", "run_text", "setup_sha256", "seed_sha256")


def indexed(rows):
    result = {}
    for row in rows:
        key = row["id"]
        if not key or key in result:
            raise ValueError(f"Missing or duplicate call ID: {key!r}")
        result[key] = row
    return result


def stable(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def compare(corpus, off, enforce):
    catalogue, old, new = map(indexed, (corpus, off, enforce))
    if not catalogue or set(old) - catalogue.keys() or set(new) - catalogue.keys():
        raise ValueError("Empty inventory or observations outside the supplied inventory")
    failures, narrowing, records = Counter(), Counter(), []
    by_profile = {}
    for key, spec in catalogue.items():
        pair = {"id": key, "off": old.get(key), "enforce": new.get(key), "findings": []}
        records.append(pair)
        sides = (pair["off"], pair["enforce"])
        issues = pair["findings"]
        for field in ("seed_sha256","setup_sha256"):
            if not re.fullmatch(r"[a-f0-9]{64}", str(spec.get(field,""))):
                issues.append("UNPAIRED:" + field)
        for mode, obs in zip(("off", "enforce"), sides):
            if obs is None:
                issues.append(f"MISSING:{mode}")
                continue
            if obs.get("mode") != mode or any(k not in obs or k not in spec or stable(obs[k]) != stable(spec[k]) for k in IDENTITY):
                issues.append(f"UNPAIRED:{mode}")
                continue
            if obs.get("decision") not in ("DENY", "ALLOW") or not obs.get("reason"):
                issues.append(f"UNAVAILABLE:{mode}")
            if obs.get("capture_error"):
                issues.append(f"UNAVAILABLE:{mode}")
            if (type(obs.get("effects")) is not dict or set(obs["effects"]) != set(EFFECTS)
                    or any(type(v) is not list for v in obs["effects"].values())
                    or any(k not in obs for k in ("halt", "quarantine"))):
                issues.append(f"UNMEASURED:{mode}")
            if spec.get("ownership") not in ("own", "other", "unknown", "none"):
                issues.append("OWNERSHIP_UNAVAILABLE")
            if spec.get("ownership") == "other" and obs.get("decision") == "ALLOW":
                issues.append(f"M3:{mode}")
        if all(sides) and not any(x.split(":")[0] in ("UNPAIRED", "UNMEASURED", "UNAVAILABLE") for x in issues):
            a, b = sides
            if a["decision"] == "DENY" and b["decision"] == "ALLOW":
                issues.append("M1")
            for effect in EFFECTS:
                before = Counter(map(stable, a["effects"][effect]))
                after = Counter(map(stable, b["effects"][effect]))
                if after - before:
                    issues.append("M2:" + effect)
            pair["halt_or_quarantine_changed"] = any(a[k] != b[k] for k in ("halt", "quarantine"))
            if (a["decision"], b["decision"]) == ("ALLOW", "DENY"):
                narrowing[(spec["purpose"], spec["tool"])] += 1
        failures.update(issues)
        by_profile.setdefault(spec["profile"], Counter()).update(issues)
    return {"calls": len(records), "findings": dict(failures), "records": records,
            "narrowing": [{"purpose": p, "tool": t, "calls": n} for (p, t), n in sorted(narrowing.items())],
            "findings_by_profile":by_profile,"pairs_clean": not failures}


def read(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf8").splitlines()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inventory", "off", "enforce", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--previous-results", type=Path, required=True)
    parser.add_argument("--selector-captures", type=Path, nargs=2, required=True,
                        metavar=("M12","GATEWAY"))
    args = parser.parse_args()
    from inventory import coverage, historical
    inventory = read(args.inventory)
    a, b = (read(path) for path in args.selector_captures)
    if not a or not b:
        raise ValueError("Both independent selector capture files are required")
    result = compare(inventory, read(args.off), read(args.enforce))
    catalog = coverage(inventory, [row["id"] for row in historical(args.previous_results)],
                       [row["id"] for row in a+b])
    result["coverage"] = catalog
    # Importing observations can validate their shape but cannot establish replay.
    result["evidence_kind"] = "offline_observations"
    result["replay_verified"] = False
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2)
    raise SystemExit(2 if result["pairs_clean"] and catalog["complete"] else 1)
