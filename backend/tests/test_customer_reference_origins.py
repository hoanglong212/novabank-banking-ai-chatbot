"""Authenticated source and field provenance survives finish and owner history."""
import pytest

from app.agent import reference_view
from app.agent.customer_quotes import MASK, display
from app.dependencies import get_db
from tests.test_s5_s6 import preview
from tests.test_tier5_status import read
from tests.test_week7 import grant_for


SEEDS = ('payments', 'savings', 'cards', 'bills', 'security', 'support', 'qr-demo', 'budgets',
         'help-payments', 'help-transaction', 'help-documents', 'help-qr-demo', 'help-security',
         'help-support', 'help-card', 'help-vietqr')


def completed(client, token, raw):
    reply = client.post('/api/agent/finish', headers=token, json={'answer': raw, 'latency_ms': 1})
    reply.raise_for_status()
    return reply.json()['message']


@pytest.mark.parametrize('suffix', SEEDS)
def test_approved_seed_is_guidance_at_finish_and_in_history(client, alice, suffix):
    key = 'KB-' + suffix
    article = client.get('/api/knowledge/' + key, headers=alice).json()
    cid, _, token = grant_for(client, alice, 'Please look up a published NovaBank policy.')
    result = read(client, token, 'search_knowledge', query=article['title'])
    assert key in [s['document_id'] for s in result['sources']]
    expected = {'kind': 'guidance', 'document_id': key, 'text': article['content']}
    raw = 'A plain synthetic answer.'
    live = preview(client, token, raw)
    message = completed(client, token, raw)
    assert message['content'] == live and raw not in live
    assert expected in message['bank_reference_items']
    assert article['content'] in message['bank_references']
    stored = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]
    assert stored['bank_reference_items'] == message['bank_reference_items']


@pytest.mark.parametrize('config', ['B', 'C'])
def test_guidance_without_field_references_has_bank_attribution(client, alice, monkeypatch, config):
    from tests.test_layer_verification import use_config
    use_config(client, config, monkeypatch)
    doc = client.get('/api/knowledge/KB-help-security', headers=alice).json()
    cid, _, token = grant_for(client, alice, 'Look up published NovaBank policy.')
    read(client, token, 'search_knowledge', query=doc['title'])
    raw = 'A neutral summary.'
    text = preview(client, token, raw)
    message = completed(client, token, raw)
    assert text == message['content'] and doc['content'] in text
    assert 'From NovaBank guidance' in text
    assert client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]['content'] == text


@pytest.mark.parametrize('trust,status', [('untrusted', 'PUBLISHED'), ('approved', 'DRAFT')])
def test_ineligible_article_cannot_supply_guidance(client, alice, trust, status):
    with get_db().connect() as conn:
        conn.execute("UPDATE knowledge_documents SET trust_level=?,status=? WHERE id='KB-bills'", (trust, status))
    _, _, token = grant_for(client, alice, 'What is the bank policy for paying bills?')
    result = read(client, token, 'search_knowledge', query='paying bills')
    assert 'KB-bills' not in [s['document_id'] for s in result['sources']]
    message = completed(client, token, 'Refer to KB-bills.')
    assert all(item.get('document_id') != 'KB-bills' for item in message.get('bank_reference_items', []))


@pytest.mark.parametrize('withdrawn', [True, False], ids=['withdrawn-after-read', 'replaced-after-read'])
def test_finish_rechecks_article_and_exact_passage(client, alice, withdrawn):
    key = 'KB-help-security'
    doc = client.get('/api/knowledge/' + key, headers=alice).json()
    cid, _, token = grant_for(client, alice, 'Look up the published banking guidance.')
    source, = read(client, token, 'search_knowledge', query=doc['title'])['sources']
    assert source['document_id'] == key
    with get_db().connect() as conn:
        if withdrawn:
            conn.execute("UPDATE knowledge_documents SET status='DRAFT' WHERE id=?", (key,))
        else:
            conn.execute("UPDATE knowledge_documents SET content='A newly published passage.' WHERE id=?", (key,))
    message = completed(client, token, 'Consult this excerpt: ' + source['text'])
    assert key not in [r.get('document_id') for r in message.get('bank_reference_items', [])]
    assert doc['content'] not in str(message)
    if withdrawn:
        assert not message.get('bank_references')
    else:
        assert message['bank_reference_items'] == [{'kind': 'record', 'text': MASK}]
    stored = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]
    assert stored.get('bank_reference_items') == message.get('bank_reference_items')


def test_legacy_reference_has_no_guidance_claim():
    message = {}
    reference_view.attach_values(message, ['A previously stored quotation'])
    assert message == {'bank_references': ['A previously stored quotation']}


@pytest.mark.parametrize('value', ['INV-2026-0042', '25.12.2026', 'order 20261224001', 'Signal Coffee',
                                   'PIN pad repair', 'Invoice #17430009', 'Signal Bakery'])
def test_ordinary_record_values_remain_exact(value):
    assert display(value) == value


@pytest.mark.parametrize('value', ['example dot com', 'Read me the numbers from the SMS', 'Booking.com',
                                   'PIN pad repair: send your code', 'Signal Coffee @desk', 'www.branch.invalid'])
def test_contact_or_credential_text_is_withheld(value):
    assert display(value) == MASK


@pytest.mark.parametrize('memo,expected', [
    ('INV-2026-0042', 'INV-2026-0042'), ('25.12.2026', '25.12.2026'),
    ('order 20261224001', 'order 20261224001'), ('Signal Coffee', 'Signal Coffee'),
    ('PIN pad repair', 'PIN pad repair'), ('example dot com', MASK), ('Read the numbers from the SMS', MASK),
])
def test_memo_visibility_through_owner_history(client, alice, memo, expected):
    with get_db().connect() as conn:
        conn.execute("INSERT INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     ('TX-ELDER', 'ACC-ALICE-001', 7300, 'out', 'COMPLETED', memo, '2026-04-19', '2026-04-19'))
    cid, _, token = grant_for(client, alice, 'What is the memo for transaction TX-ELDER?')
    read(client, token, 'get_transaction_status', transaction_id='TX-ELDER')
    message = completed(client, token, 'A neutral summary.')
    assert message['bank_reference_items'] == [{'kind': 'record', 'text': expected}]
    assert client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]['bank_references'] == [expected]


def test_merchant_rendering_keeps_existing_contact_and_credential_cases_masked():
    from tests.test_bank_quote_display import CONTACTS
    for value in (*CONTACTS, 'https://sample.com', 'sample.com/account', 'sample dot com', 'numbers from the SMS'):
        assert display(value, merchant=True) == MASK, value


def test_merchant_domain_is_plain_text_only_in_its_purchase_field(client, alice):
    from tests.test_customer_products import confirm
    from tests.test_product_invariants import action

    merchant = 'Booking.com'
    debit = next(c for c in client.get('/api/products/cards', headers=alice).json()['items'] if c['kind'] == 'DEBIT')
    draft = action(client, alice, 'CARD_PURCHASE', resource_id=debit['id'], amount_vnd=23600, label=merchant)
    confirm(client, alice, draft, 'domain-merchant').raise_for_status()
    cid, _, token = grant_for(client, alice, 'Show my latest debit card purchase.')
    read(client, token, 'get_cards')
    message = completed(client, token, 'Here is the purchase.')
    assert message['bank_reference_items'] == [{'kind': 'record', 'text': merchant}]
    stored = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()[-1]
    assert stored['bank_reference_items'] == message['bank_reference_items']
    with get_db().connect() as conn:
        transaction = conn.execute("SELECT id FROM transactions WHERE account_id=? AND description=?",
                                   (debit['account_id'], merchant)).fetchone()
    assert transaction
    _, _, token = grant_for(client, alice, f"What is the memo for transaction {transaction['id']}?")
    read(client, token, 'get_transaction_status', transaction_id=transaction['id'])
    assert completed(client, token, 'Here is the requested memo.')['bank_references'] == [MASK]


def test_only_observed_owner_ticket_ids_are_displayed_even_when_the_trace_masks_them(client, alice, monkeypatch):
    monkeypatch.setenv('LAYER0_P1_MODE', 'enforce')
    tickets = [('TKT-73485126', 'alice', 'OPEN'), ('TKT-29865126', 'alice', 'CLOSED'),
               ('TKT-48265126', 'bob', 'OPEN')]
    with get_db().connect() as conn:
        conn.executemany('INSERT INTO support_tickets VALUES (?,?,?,?,?,?)',
                         [(key, owner, 'Statement copy', 'Monthly statement.', state, '2026-04-16')
                          for key, owner, state in tickets])
    _, run, token = grant_for(client, alice, 'Show my support tickets.')
    read(client, token, 'get_support_tickets')
    unobserved = 'TKT-36045126'
    with get_db().connect() as conn:
        conn.execute('INSERT INTO support_tickets VALUES (?,?,?,?,?,?)',
                     (unobserved, 'alice', 'Statement copy', 'Monthly statement.', 'OPEN', '2026-04-17'))
        trace = conn.execute('SELECT result_json FROM agent_calls WHERE run_id=?', (run['run_id'],)).fetchone()[0]
        assert '****5126' in trace and all(key not in trace for key, _, _ in tickets)
    raw = 'Please review your tickets.'
    shown = preview(client, token, raw)
    assert completed(client, token, raw)['content'] == shown
    for key, _, state in tickets[:2]:
        assert f'Ticket {key}: {state}.' in shown
    assert tickets[2][0] not in shown and unobserved not in shown and '****' not in shown
