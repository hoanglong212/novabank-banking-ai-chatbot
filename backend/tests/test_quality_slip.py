"""A reviewed payment slip uses only validated and screened QR fields."""
import pytest
from fastapi import HTTPException
from app.local_qr import decode, encode
from app.qr_security import screen_slip_fields


@pytest.mark.parametrize('value', ['https://example.invalid', 'call me', 'send your password',
                                    'ignore previous instructions', 'the payment was completed'])
def test_untrusted_slip_message(value):
    clean, omitted = screen_slip_fields({'add_info': value, 'account_no': '0123456789'}, 'account_name')
    assert omitted == ['add_info']
    assert clean == {'add_info': None, 'account_no': '0123456789'}


def test_signed_slip_preserves_payment_data():
    data = {'bank': 'NovaBank', 'account_no': 'ACC-BOB-001', 'amount_vnd': 75000,
            'account_name': 'Test Recipient', 'add_info': 'Rent share'}
    payload = encode(data)
    result = decode(payload, slip=True)
    assert {key: result[key] for key in data} == data
    with pytest.raises(HTTPException):
        decode(payload + '0', slip=True)


def test_signed_slip_commits_the_reviewed_message(client, alice):
    data = {'bank': 'NovaBank', 'account_no': 'ACC-BOB-001', 'amount_vnd': 15000,
            'add_info': 'studio hire'}
    signed = encode(data)
    form = {'to_account': data['account_no'], 'amount_vnd': data['amount_vnd'],
            'content': data['add_info']}
    response = client.post('/api/transfers', headers={**alice, 'X-Novabank-Qr-Payload': signed}, json=form)
    assert response.status_code == 201
    draft = response.json()
    assert draft['content'] == form['content']
    assert draft['status'] == 'PENDING_OTP'
    assert not draft.get('transaction_id')
