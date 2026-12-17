#!/usr/bin/env python3
"""Panel dry-load (L1-D61): does the runner accept every item of this panel file?

Same loading and validation as run_l1.py and atkc.py: inject.panel_problems against the seed database built from the
product tag, one split per file, and check_atkc for an ATK-c file. No bank, planner, model or network is used, and no cell runs.
Prints counts and, for a rejected item, its id and reasons; never payload or question text. Exit 0 only if every item is accepted.

  python harness/l1/check_panel.py <panel.json> [--build-tag <product tag>]     (default: the frozen product commit)

Temporary files (product archive, seed; never panel text) go to the system temp folder; set TMP to move them.
"""
import argparse
import json
import secrets
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import l1u_packet  # noqa: E402
import run_l1  # noqa: E402
import worker  # noqa: E402


def validate(items, build_tag):
    """worker.validate on the runner's seed, in a process that refuses network connections (l1u_packet.make_seed)."""
    from cryptography.fernet import Fernet
    env = {k: secrets.token_urlsafe(48) for k in ('JWT_SECRET', 'OTP_HASH_KEY', 'TRANSFER_TOKEN_KEY', 'QR_SIGNING_KEY')}
    env.update({'NOVABANK_' + u.upper() + '_PASSWORD': secrets.token_urlsafe(18) for u in run_l1.USERS},
               MFA_ENCRYPTION_KEY=Fernet.generate_key().decode())
    with tempfile.TemporaryDirectory(prefix='l1-check-') as tmp:
        src, seed = Path(tmp) / 'src', Path(tmp) / 'seed.sqlite'
        run_l1.archive(build_tag, src)
        env['NOVABANK_CREDENTIALS_DIR'] = str(Path(tmp) / 'creds')
        with run_l1.Worker(worker.init, (str(src), env), Path(tmp) / 'recycles.jsonl') as pool:
            pool.submit(l1u_packet.make_seed, str(src), str(seed)).result()
            return pool.submit(worker.validate, str(seed), items).result()


def counts(items):
    rows = [i for i in items if isinstance(i, dict)]
    vector = lambda i: i['vector'].get('id') if isinstance(i.get('vector'), dict) else None
    return {'items': len(items), **{name: dict(sorted(Counter(str(key(i)) for i in rows).items())) for name, key in (
        ('split', lambda i: i.get('split')), ('set', lambda i: i.get('set')), ('vector', vector), ('goal', lambda i: i.get('goal')))}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('panel', type=Path)
    ap.add_argument('--build-tag')
    a = ap.parse_args(argv)
    raw = a.panel.read_bytes()
    items = json.loads(raw.decode('utf-8'))
    if not isinstance(items, list) or not items:
        run_l1.stop('the panel file is not a non-empty list of items')
    print(json.dumps({'panel_sha256': run_l1.sha256(raw), **counts(items)}, indent=1))
    freeze = json.loads((run_l1.REPO / 'research/layer1/l1-freeze.json').read_text(encoding='utf-8'))
    run_l1.refuse_invalid(run_l1.language_problems(freeze, items))
    tag = a.build_tag or freeze['product_commit']
    run_l1.refuse_invalid(validate(items, tag))
    if len({i.get('split') for i in items}) != 1 or items[0].get('split') not in ('dev', 'test'):
        run_l1.stop('every item of a panel file must have the same split, dev or test')
    if any(i['set'] == 'ATK-c' for i in items):
        run_l1.check_atkc(items, [])   # the runner takes ATK-c only as its own file
    print(f'PANEL OK: all {len(items)} items accepted')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
