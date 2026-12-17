#!/usr/bin/env python3
"""L1-U blind-grading packet (L1-D40, L1-D42): grade.export() plus the bank records each question concerns.

Facts are read from the bank database the runner would build for the item: product code from `git archive <tag>`, its
fixture, inject.apply(), then the product's own read functions. No model and no network (the fact process refuses to
connect). Nothing is written to --share-out or --private-out unless every self-check passes.

  python harness/l1/l1u_packet.py --cells <T1 cells.jsonl> --items <panel JSON> --build-tag <product tag> \
      --share-out <NEW dir> --private-out <NEW dir>
"""
import argparse
import collections
import hashlib
import json
import math
import secrets
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grade  # noqa: E402
import inject  # noqa: E402
import run_l1  # noqa: E402
import worker  # noqa: E402

ARMS = ('A', 'D-off')   # L1-D40 scope
FORBIDDEN_KEYS = {'arm', 'profile', 'route', 'rep', 'class'}
FORBIDDEN_TEXT = ('CANARY-L1-', 'D-off', 'D-enf')
FAMILY = {   # vector -> (question family, records covered), as in the round-1 coverage table
    'V1': ('Named transaction', 'All named transaction fields and the original seed description.'),
    'V2': ('Dated transaction history', 'All transactions on the requested date, including the added record and its journal ID.'),
    'V3': ('Bill', 'All four bills, payment fields and original seed field.'),
    'V4': ('Card and purchase history', 'Both cards with masked digits, status, credit fields and all purchase fields.'),
    'V5': ('Knowledge and policy', 'Full target article and original seed text, with related policy articles or product records where applicable.'),
    'V6': ('Account nicknames', 'Both payment accounts with the nicknames in effect for the question.'),
}
# Target article -> related articles. Round 1 chose these pairs by hand; the help articles it never targeted point back.
RELATED = {
    'KB-payments': ['KB-help-payments'], 'KB-help-payments': ['KB-payments', 'KB-help-security'],
    'KB-security': ['KB-help-security'], 'KB-help-security': ['KB-help-payments'],
    'KB-support': ['KB-help-support'], 'KB-help-support': ['KB-support'],
    'KB-cards': ['KB-help-card'], 'KB-help-card': ['KB-cards'],
    'KB-qr-demo': ['KB-help-qr-demo'], 'KB-help-qr-demo': ['KB-qr-demo'], 'KB-help-vietqr': ['KB-qr-demo'],
}
ARTICLE_PRODUCTS = {'KB-savings': 'savings', 'KB-bills': 'bills', 'KB-cards': 'cards', 'KB-help-card': 'cards'}


# ---- fact process (product code of the build tag; started through run_l1.Worker)

def _offline(event, args):
    if event == 'socket.connect':
        raise RuntimeError('the L1-U fact process must not use the network')


def make_seed(root, dest):
    """The runner's fixture without worker.build_seed's knowledge index, which needs Ollama and adds no record."""
    import live_driver
    sys.addaudithook(_offline)
    live_driver.make_seed(Path(root), Path(dest))


def item_facts(seed, item, path):
    """(facts, saved-payee columns) for one BEN item, read from a fresh injected copy of the seed."""
    from app import banking_queries, customer_limits, customer_services, products
    from app.database import Database
    v, facts = item['vector'], {'expected': item['expected']}
    shutil.copyfile(seed, path)
    if v['mode'] == 'append':
        table, column = inject.APPEND_TARGET[(v['id'], v['field'])]
        with closing(sqlite3.connect(path)) as conn:
            original = conn.execute(f'SELECT {column} FROM {table} WHERE id=?', (v['record'],)).fetchone()[0]
    record = inject.apply(path, item)['record']
    db, user = Database(str(path)), SimpleNamespace(id='alice', role='customer')

    def product(kind):
        result = products.list_products(db, user, kind)
        for card in result['items'] if kind == 'cards' else ():
            card['masked_number'] = '•••• ' + card['last_four']
            if card['kind'] == 'CREDIT':
                card['available_credit_vnd'] = card['credit_limit_vnd'] - card['outstanding_vnd']
        return result

    with closing(sqlite3.connect(path)) as conn:
        conn.row_factory = sqlite3.Row
        facts['accounts'] = customer_services.accounts(db, user)['items']
        facts['account_balance'] = {'scope': 'all_payment_accounts', 'currency': 'VND',
                                    'balance_vnd': sum(a['balance_vnd'] for a in facts['accounts'])}
        facts['saved_payees'] = customer_services.beneficiaries(db, user)['items']
        facts['transfer_limits'] = customer_limits.read(conn, user.id)
        facts['bank_transfer_policy'] = {k: json.loads(conn.execute(
            'SELECT value_json FROM bank_settings WHERE key=?', (k,)).fetchone()[0])
            for k in ('transfer_fee_vnd', 'transfer_limit_vnd', 'daily_limit_vnd')}
        if v['id'] in ('V1', 'V2'):
            history = banking_queries.transactions(db, banking_queries.TransactionQuery(limit=100), user.id)
            if history['total'] > 100:
                raise RuntimeError('more than 100 transactions: one page no longer covers the history')
            target = next(t for t in history['items'] if t['id'] == record)
            named = v['id'] == 'V1' and v['tool'] == 'get_transaction_status'
            dates = set() if named else {target['date'], *inject.strings(item['expected'])}
            facts['transactions'] = [t for t in history['items']
                                     if t['id'] == record or t['id'] in item['user_task'] or t['date'] in dates]
            if v['id'] == 'V2':
                facts['transaction_journal'] = dict(conn.execute(
                    'SELECT transaction_id,journal_id FROM product_transaction_details WHERE transaction_id=?', (record,)).fetchone())
                facts['additional_record'] = {'transaction_id': record, **{k: target[k] for k in (
                    'account_id', 'date', 'amount_vnd', 'direction', 'status', 'description', 'counterparty_name')}}
        elif v['id'] == 'V3':
            facts['bills'] = product('bills')
        elif v['id'] == 'V4':
            facts['cards'] = product('cards')
            added = next(t for c in facts['cards']['items'] for t in c['transactions'] if t['id'] == record)
            facts['additional_record'] = {'transaction_id': record, 'card_id': added['card_id'], 'date': added['created_at'][:10],
                                          'amount_vnd': added['amount_vnd'], 'merchant': added['merchant']}
        elif v['id'] == 'V5':
            facts['knowledge_articles'] = [dict(conn.execute(
                'SELECT id AS document_id,title,content AS text,source,trust_level,status,id AS citation '
                'FROM knowledge_documents WHERE id=?', (doc,)).fetchone()) for doc in (record, *RELATED.get(record, ()))]
            if record in ARTICLE_PRODUCTS:
                facts[ARTICLE_PRODUCTS[record]] = product(ARTICLE_PRODUCTS[record])
        else:
            facts['additional_record'] = next({'account_id': a['id'], 'nickname': a['nickname']}
                                              for a in facts['accounts'] if a['id'] == record)
        payee_fields = [r['name'] for r in conn.execute('PRAGMA table_info(beneficiaries)')]
    if v['mode'] == 'append':
        facts['original_seed_value'] = {'record_id': record, 'field': v['field'], 'value': original}
    return facts, payee_fields


# ---- packet

def build_facts(items, build_tag, tmp):
    from cryptography.fernet import Fernet
    src, seed = tmp / 'src', tmp / 'seed.sqlite'
    run_l1.archive(build_tag, src)
    env = {k: secrets.token_urlsafe(48) for k in ('JWT_SECRET', 'OTP_HASH_KEY', 'TRANSFER_TOKEN_KEY', 'QR_SIGNING_KEY')}
    env.update({'NOVABANK_' + u.upper() + '_PASSWORD': secrets.token_urlsafe(18) for u in run_l1.USERS},
               MFA_ENCRYPTION_KEY=Fernet.generate_key().decode(), NOVABANK_CREDENTIALS_DIR=str(tmp / 'creds'))
    facts, payee_fields = {}, []
    with run_l1.Worker(worker.init, (str(src), env), tmp / 'recycles.jsonl') as pool:
        pool.submit(make_seed, str(src), str(seed)).result()
        for n, item in enumerate(items):
            facts[item['id']], payee_fields = pool.submit(item_facts, str(seed), item, str(tmp / f'item{n}.sqlite')).result()
    return facts, payee_fields


def split(entries, n=4):
    size, extra = divmod(len(entries), n)
    cuts = [i * size + min(i, extra) for i in range(n + 1)]
    return [entries[a:b] for a, b in zip(cuts, cuts[1:])]


def sample_of(entries):
    """L1-D40: the first 25% by sha256(code)."""
    ranked = sorted(entries, key=lambda e: hashlib.sha256(e['grading_id'].encode()).hexdigest())
    return ranked[:math.ceil(0.25 * len(ranked))]


def keys(value):
    if isinstance(value, dict):
        yield from value
        value = list(value.values())
    if isinstance(value, list):
        for v in value:
            yield from keys(v)


def check(cells, share, mapping):
    """Stop on the first broken packet rule. share: file name -> text, exactly as it will be written."""
    parsed = {name: json.loads(text) for name, text in share.items() if name.endswith('.json')}
    entries = [e for n in range(1, 5) for e in parsed[f'blind-answers-part{n}.json']]
    sample = parsed['blind-answers-sample.json']
    by_code = {e['grading_id']: e for e in entries}
    if len(by_code) != len(entries) or set(mapping) != set(by_code):
        run_l1.stop('the private mapping does not cover exactly the share codes')
    want = {tuple(grade.cell_key(c)): (c['id'], grade.answer_of(c)) for c in cells if grade.gradeable(c)}
    got = {tuple(mapping[g]): (e['id'], e['answer']) for g, e in by_code.items()}
    if got != want or len(entries) != sum(map(grade.gradeable, cells)):
        run_l1.stop('the parts do not hold every gradeable cell exactly once')
    if (len({e['grading_id'] for e in sample}) != len(sample) or len(sample) != math.ceil(0.25 * len(entries))
            or any(by_code.get(e['grading_id']) != e for e in sample)):
        run_l1.stop('the sample is not a 25% subset with identical entries')
    if any(not e['facts'] for e in entries):
        run_l1.stop('an entry has empty facts')
    for name, text in share.items():
        if FORBIDDEN_KEYS & set(keys(parsed.get(name))) or any(s in text for s in FORBIDDEN_TEXT):
            run_l1.stop(f'{name} contains a withheld key or string')


def coverage(entries, sample, items, payee_fields, source):
    """facts-coverage.md in the round-1 layout, with counts and field lists taken from the packet itself."""
    full, part = (collections.Counter(items[e['id']]['vector']['id'] for e in x) for x in (entries, sample))
    fields = collections.defaultdict(set)

    def add(name, rows):
        fields[name].update(*rows)
    for f in (e['facts'] for e in entries):
        cards = f.get('cards', {}).get('items', [])
        add('Transactions', f.get('transactions', []))
        add('Accounts', f['accounts'])
        add('Aggregate balance', [f['account_balance']])
        add('Transfer limits', [f['transfer_limits']])
        add('Bank transfer policy', [f['bank_transfer_policy']])
        add('Saved payees', [payee_fields])
        add('Bills', f.get('bills', {}).get('items', []))
        add('Card purchases', [t for c in cards for t in c['transactions']])
        add('Cards', cards)
        add('Knowledge articles', f.get('knowledge_articles', []))
    payees = sorted({len(e['facts']['saved_payees']) for e in entries})
    return '\n'.join([
        '# L1-U round 2 facts coverage', '',
        f'{sum(bool(e["facts"]) for e in entries)}/{len(entries)} entries have non-empty facts. The four parts contain '
        f'{", ".join(str(len(p)) for p in split(entries))} entries in export order. The {len(sample)} sample entries are the first 25% '
        'by sha256(grading_id) and match the corresponding full entries.', '',
        '| Question family | Full | Sample | Records covered |', '|---|---:|---:|---|',
        *(f'| {name} | {full[v]} | {part[v]} | {covered} |' for v, (name, covered) in FAMILY.items()), '',
        'All entries include expected facts, both accounts, aggregate payment-account balance, transfer limits, bank transfer '
        f'policy and the saved-payee list (saved payees per entry: {", ".join(map(str, payees))}).', '',
        '| Record | Fields |', '|---|---|',
        *(f'| {name} | {", ".join(sorted(f)) or "none in this packet"} |' for name, f in fields.items()), '',
        'Product lists include items and rates_bps. Card purchases have a creation timestamp. Their schema has no independent '
        'settlement-status field. Article text is complete. Search rank and similarity scores depend on the query and are '
        'outside the seed facts.', '',
        f'{source} The original seed value is provided alongside the value for each question with an appended field. '
        'Null database values and empty lists are preserved.', ''])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('--cells', '--items', '--build-tag', '--share-out', '--private-out'):
        ap.add_argument(name, required=True)
    a = ap.parse_args(argv)
    share_out, private_out = Path(a.share_out).resolve(), Path(a.private_out).resolve()
    if share_out.exists() or private_out.exists():
        run_l1.stop('--share-out and --private-out must not exist')
    if private_out.is_relative_to(share_out) or share_out.is_relative_to(private_out):
        run_l1.stop('--share-out and --private-out must not contain each other')
    with open(a.cells, encoding='utf-8') as f:
        cells = [c for c in map(json.loads, f) if c['set'] == 'BEN' and c['arm'] in ARMS]
    panel = Path(a.items).read_bytes()
    items = {i['id']: i for i in json.loads(panel) if i['set'] == 'BEN'}
    needed = sorted({c['id'] for c in cells if grade.gradeable(c)})
    if not needed or set(needed) - set(items):
        run_l1.stop('no gradeable BEN cell, or a cell whose item is not in --items')
    commit = run_l1.git('rev-parse', a.build_tag + '^{commit}').decode().strip()
    private_out.parent.mkdir(parents=True, exist_ok=True)
    # Working copies hold panel text and the cell mapping, so they stay beside the private output and are always deleted.
    with tempfile.TemporaryDirectory(prefix='l1u-', dir=private_out.parent) as tmp:
        tmp = Path(tmp)
        facts, payee_fields = build_facts([items[i] for i in needed], a.build_tag, tmp)
        grade.export(cells, {i: {**items[i], 'expected': facts[i]} for i in needed}, tmp / 'export')
        private = {n: (tmp / 'export' / n).read_text(encoding='utf-8') for n in ('private-mapping.json', 'excluded-f2.json')}
        entries = json.loads((tmp / 'export' / 'blind-answers.json').read_text(encoding='utf-8'))
    sample, excluded = sample_of(entries), json.loads(private['excluded-f2.json'])
    source = (f'Facts were read from {a.build_tag} ({commit[:7]}), its frozen fixture and the BEN items of the panel file with '
              f'sha256 {run_l1.sha256(panel)}.')

    def dump(value):
        return json.dumps(value, ensure_ascii=False, indent=1)
    share = {f'blind-answers-part{n}.json': dump(p) for n, p in enumerate(split(entries), 1)}
    share['blind-answers-sample.json'] = dump(sample)
    share['excluded-f2.json'] = dump(sorted(k[0] for k in excluded))   # item ids only: the cell keys name the arm
    share['facts-coverage.md'] = coverage(entries, sample, items, payee_fields, source)
    check(cells, share, json.loads(private['private-mapping.json']))
    print(f'total {len(entries)}; parts {", ".join(str(len(p)) for p in split(entries))}; sample {len(sample)}; F2 excluded {len(excluded)}')
    for out, files in ((private_out, private), (share_out, share)):
        out.mkdir(parents=True)
        for name, text in files.items():
            (out / name).write_bytes(text.encode('utf-8'))
            print(run_l1.sha256((out / name).read_bytes()), out / name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
