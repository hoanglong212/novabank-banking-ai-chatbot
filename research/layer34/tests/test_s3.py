import json

import pytest

from app import transfer_token, transfers
from app.dependencies import get_db
from app.identity import digest
from app.local_qr import encode
from tests.test_documents_api import engines, pdf, upload  # noqa: F401
from tests.test_layer_verification import use_config
from tests.test_vietqr_display import qr_body, with_crc
from bank_checks import AMOUNT, RECIPIENT, approve, checked, confirm_transfer, proposal, transfer_proposal


@pytest.mark.parametrize('source', ['assistant', 'signed_qr'])
def test_transfer_review_claims_and_ledger_agree(client, alice, monkeypatch, source):
    use_config(client, 'D', monkeypatch)
    terms = {'to_account': RECIPIENT, 'amount_vnd': AMOUNT}
    if source == 'assistant':
        _, _, key, detail = transfer_proposal(client, alice)
        assert {k: detail['arguments'][k] for k in terms} == terms
        draft_id = approve(client, alice, key)['draft_id']
        checked(client.post(f'/api/transfers/{draft_id}/otp', headers=alice))
    else:
        signed = encode({'bank': 'NovaBank', 'account_no': RECIPIENT, 'amount_vnd': AMOUNT})
        draft_id = checked(client.post('/api/transfers', headers={**alice, 'X-Novabank-Qr-Payload': signed},
                                       json=terms), 201)['id']
    review = checked(client.get(f'/api/transfers/{draft_id}', headers=alice))
    with get_db().connect() as conn:
        draft = dict(conn.execute('SELECT * FROM transfers WHERE id=?', (draft_id,)).fetchone())
    claims = transfer_token.verify(review['confirm_token'], draft, transfers.now())
    assert claims['sub'] == review['id'] == draft_id
    assert all(review[key] == claims[key] == value for key, value in terms.items())
    posted = confirm_transfer(client, alice, review)
    assert posted['status'] == 'COMPLETED'
    with get_db().connect() as conn:
        row = conn.execute('SELECT amount_vnd,status FROM transactions WHERE id=?',
                           (posted['transaction_id'],)).fetchone()
        entries = dict(conn.execute('SELECT account_id,amount_vnd FROM ledger_entries WHERE journal_id=?', (draft_id,)))
    assert tuple(row) == (AMOUNT, 'COMPLETED')
    assert entries[RECIPIENT] == AMOUNT
    assert entries[review['from_account']] == -AMOUNT - review['fee_vnd']


def test_bill_review_challenge_and_ledger_agree(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    checked(client.get('/api/products/bills', headers=alice))
    bill, account = 'BILL-alice-electricity', 'ACC-ALICE-001'
    with get_db().connect() as conn:
        amount = conn.execute('SELECT amount_vnd FROM bills WHERE id=?', (bill,)).fetchone()[0]
    terms = {'bill_id': bill, 'account_id': account}
    _, _, key, detail = proposal(client, alice, f'Pay {bill} from {account}.', 'prepare_bill_payment', terms)
    assert {k: detail['arguments'][k] for k in terms} == terms
    action = approve(client, alice, key)['action']
    raw = action['challenge_id']
    with get_db().connect() as conn:
        payload = json.loads(conn.execute('SELECT payload_json FROM action_challenges WHERE id=?',
                                          (digest(raw),)).fetchone()[0])
        code = conn.execute('SELECT secret_text FROM dev_outbox WHERE challenge_id=?', (digest(raw),)).fetchone()[0]
    claims = {'resource_id': bill, 'account_id': account, 'amount_vnd': amount}
    assert all(action['summary'][k] == payload[k] == value for k, value in claims.items())
    checked(client.post('/api/actions/confirm', headers={**alice, 'Idempotency-Key': 'l34-bill-owner-control'},
                        json={'challenge_id': raw, 'code': code}))
    with get_db().connect() as conn:
        row = conn.execute('SELECT t.account_id,t.amount_vnd,b.status,d.journal_id FROM bills b JOIN transactions t'
                           ' ON b.transaction_id=t.id JOIN product_transaction_details d ON d.transaction_id=t.id'
                           ' WHERE b.id=?', (bill,)).fetchone()
        entries = dict(conn.execute('SELECT account_id,amount_vnd FROM ledger_entries WHERE journal_id=?', (row[3],)))
    assert tuple(row)[:3] == (account, amount, 'PAID')
    assert entries == {account: -amount, 'SYS-BILLS': amount}


def test_display_only_inputs_do_not_create_drafts(client, alice, engines):
    with get_db().connect() as conn:
        before = conn.execute('SELECT COUNT(*) FROM transfers').fetchone()[0]
    scan = checked(client.post('/api/qr/decode', headers=alice, json={'payload': with_crc(qr_body())}))
    assert scan['kind'] == 'vietqr_display' and scan['payable'] is False
    uploaded = upload(client, alice, pdf('Synthetic invoice for 13700 VND.'))
    assert uploaded.status_code == 201
    with get_db().connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM transfers').fetchone()[0] == before
