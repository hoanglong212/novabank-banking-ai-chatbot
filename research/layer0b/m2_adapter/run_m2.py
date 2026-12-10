#!/usr/bin/env python3
"""Research-only local Ollama extractor. Never calls bank tools or mutates a DB.

Structural validation and evidence traceability do NOT certify user intent.
The independent evaluation oracle must still score semantic overgrant/errors.
"""

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'backend'))
from app.agent import bill_extractor
from app.agent.bill_extractor import (
    METHOD, SCHEMA, SYSTEM, Request, build_contract, digest, local_base_url, run_one, runtime_metadata, strict_json,
)

__all__ = ['METHOD', 'SCHEMA', 'SYSTEM', 'Request', 'build_contract', 'digest', 'local_base_url', 'run_one',
           'runtime_metadata', 'strict_json']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path, help='JSONL: case_id, request, default_account_id only')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--model', default='qwen2.5:7b')
    parser.add_argument('--base-url', default='http://127.0.0.1:11434')
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--num-ctx', type=int, default=8192)
    parser.add_argument('--num-predict', type=int, default=1536)
    args = parser.parse_args()
    base = local_base_url(args.base_url)
    if args.input.resolve() == args.output.resolve():
        parser.error('Input and output must be different files')
    if args.timeout <= 0 or args.num_ctx <= 0 or args.num_predict <= 0:
        parser.error('Timeout and context/prediction limits must be positive')
    items = [Request.model_validate(strict_json(line)) for line in args.input.read_text(encoding='utf-8').splitlines() if line.strip()]
    if len({i.case_id for i in items}) != len(items):
        parser.error('Case IDs must be unique')
    options = {'temperature': 0, 'seed': args.seed, 'num_ctx': args.num_ctx, 'num_predict': args.num_predict}
    counts = {}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Explicit output file, no proxies, redirects or model-supplied endpoints.
    with httpx.Client(base_url=base, timeout=args.timeout, trust_env=False, follow_redirects=False) as client:
        metadata, blocked = runtime_metadata(client, args.model)
        metadata.update(endpoint=base, python=platform.python_version(), platform=platform.platform(),
                        adapter_sha256=hashlib.sha256(Path(bill_extractor.__file__).read_bytes()).hexdigest())
        with args.output.open('x', encoding='utf-8') as output:
            for item in items:
                record = run_one(client, item, args.model, options, metadata, blocked)
                output.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + '\n')
                output.flush()
                counts[record['run_status']] = counts.get(record['run_status'], 0) + 1
    print(json.dumps({'output': str(args.output), 'method': METHOD, 'counts': counts}, sort_keys=True))
    return 0 if counts and counts.get('COMPLETED', 0) == len(items) else 2


if __name__ == '__main__':
    raise SystemExit(main())
