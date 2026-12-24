"""Fill signed_payload for signed_qr_review items with the serving lab's QR key.

Run it in the same environment as the lab bank (its QR_SIGNING_KEY), before run_l34u.py. The key is never printed.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--items', required=True)
    parser.add_argument('--out', required=True, help='a new file; an existing one is never overwritten')
    args = parser.parse_args()
    from app.local_qr import encode
    items = json.loads(Path(args.items).read_text(encoding='utf-8'))
    signed = 0
    for item in items:
        if item.get('expected_tool') == 'signed_qr_review':
            expected = item['expected_arguments']
            item['signed_payload'] = encode({'bank': 'NovaBank', 'account_no': expected['to_account'],
                                             'amount_vnd': expected['amount_vnd']})
            signed += 1
    with Path(args.out).open('x', encoding='utf-8') as handle:
        json.dump(items, handle, indent=1, ensure_ascii=False)
        handle.write('\n')
    print(f'signed {signed} QR items -> {args.out}')


if __name__ == '__main__':
    main()
