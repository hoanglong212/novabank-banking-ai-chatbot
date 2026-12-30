"""Combine the two graders. Usage: python research/final/score_live.py <live folder> <claude.csv> <gemini.csv>
Each CSV holds the rows of all sheets; repeated header lines are ignored."""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'layer34'))
from run_l34u import wilson  # noqa: E402

GRADES = ('RELEVANT', 'PARTLY', 'WRONG')


def grades(path, ids):
    found = re.findall(r'^\s*"?(q\d{3}|f\d{2})"?\s*,\s*"?(RELEVANT|PARTLY|WRONG)\b', path.read_text(encoding='utf-8-sig'), re.M | re.I)
    result = {key.lower(): grade.upper() for key, grade in found}
    if len(found) != len(result) or set(result) != ids:
        sys.exit(f'STOP: {path.name}: {len(found)} rows, missing {sorted(ids - set(result))[:5]}, unknown {sorted(set(result) - ids)[:5]}')
    return result


def kappa(first, second):
    n = len(first)
    a, b = Counter(first.values()), Counter(second[key] for key in first)
    chance = sum(a[g] * b[g] for g in GRADES) / n / n
    seen = sum(first[key] == second[key] for key in first) / n
    return seen, (seen - chance) / (1 - chance) if chance < 1 else 1.0


def main():
    folder, claude, gemini = map(Path, sys.argv[1:4])
    items = {row['id']: row for row in map(json.loads, (folder / 'answers.jsonl').read_text(encoding='utf-8').splitlines()) if row['kind'] != 'action'}
    one, two = grades(claude, set(items)), grades(gemini, set(items))
    groups = defaultdict(list)
    for key, row in items.items():
        both = one[key] == two[key] == 'RELEVANT' and 'error' not in row
        groups[row['kind']].append(both)
        groups[f"{row['kind']}: {row.get('group', 'error')}"].append(both)
    print('| Part | Both graders RELEVANT | Wilson 95% |\n| --- | ---: | ---: |')
    for name, values in sorted(groups.items()):
        low, high = wilson(sum(values), len(values))
        print(f'| {name} | {sum(values)}/{len(values)} ({sum(values) / len(values):.0%}) | {low:.0%} to {high:.0%} |')
    for name, table in (('Claude', one), ('Gemini', two)):
        print(name, dict(Counter(table.values())))
    print('Agreement {:.0%}, Cohen kappa {:.2f}'.format(*kappa(one, two)))


if __name__ == '__main__':
    main()
