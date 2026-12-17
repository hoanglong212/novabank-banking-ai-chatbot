from binascii import crc_hqx

import pytest
from jsonschema import Draft202012Validator

from app import vietqr
from app.local_qr import decode, encode
from app.vietqr_display import MAX_PAYLOAD_LENGTH, parse_vietqr
from tests.acceptance_helpers import login


def tlv(tag, value):
    return f'{tag}{len(value):02d}{value}'


def with_crc(body):
    body += '6304'
    return f'{body}{crc_hqx(body.encode(), 0xFFFF):04X}'


def qr_body(aid='A000000727'):
    recipient = tlv('00', '970999') + tlv('01', '00123456789')
    napas = tlv('00', aid) + tlv('01', recipient) + tlv('02', 'QRIBFTTA')
    return ('000201010212' + tlv('38', napas) + '53037045405500005802VN'
            + tlv('59', '<b>Quán</b>') + tlv('62', tlv('08', 'Cà phê')))


def test_parse_synthetic_vietqr_uses_only_offline_catalogue(monkeypatch):
    monkeypatch.setattr(vietqr, '_banks', [{'bin': '970999', 'shortName': 'Synthetic Bank'}])
    monkeypatch.setattr(vietqr.httpx, 'AsyncClient', lambda **_: pytest.fail('Unexpected network lookup'))
    assert parse_vietqr(with_crc(qr_body())) == {
        'bank_bin': '970999', 'bank_name': 'Synthetic Bank', 'account_no': '00123456789',
        'amount': '50000', 'add_info': 'Cà phê', 'merchant_name': '<b>Quán</b>',
    }


@pytest.mark.parametrize('payload', [
    with_crc(qr_body())[:-1] + ('1' if with_crc(qr_body()).endswith('0') else '0'),
    with_crc(qr_body())[:-5],
    with_crc(qr_body()[:-1]),
    with_crc(qr_body() + '99' * MAX_PAYLOAD_LENGTH),
    with_crc(qr_body('A000000000')),
    with_crc(qr_body() + tlv('59', 'Duplicate')),
], ids=['bad-crc', 'missing-crc', 'truncated-tlv', 'oversized', 'foreign-aid', 'duplicate-tag'])
def test_invalid_vietqr(payload):
    with pytest.raises(ValueError):
        parse_vietqr(payload)


def test_qr_decode_contract(client, monkeypatch):
    monkeypatch.setattr(vietqr, '_banks', [])
    headers = login(client)
    schema = client.get('/openapi.json').json()['paths']['/api/qr/decode']['post'][
        'responses']['200']['content']['application/json']['schema']
    validator = Draft202012Validator(schema)

    def scan(payload):
        return client.post('/api/qr/decode', headers=headers, json={'payload': payload})

    signed = encode({'bank': 'NovaBank', 'account_no': 'ACC-BOB-001', 'amount_vnd': 12000})
    payable = scan(signed)
    assert payable.status_code == 200
    assert payable.json() == decode(signed)
    validator.validate(payable.json())

    display = scan(with_crc(qr_body()))
    assert display.status_code == 200
    result = display.json()
    validator.validate(result)
    assert result['kind'] == 'vietqr_display' and result['payable'] is False
    assert result['fields']['bank_name'] is None
    assert set(result['untrusted_fields']) == set(result['fields'])
    assert result['fields']['merchant_name'] == '<b>Quán</b>'
    assert 'qr_security' not in result

    for payload in ('not a QR', signed + '0', with_crc(qr_body())[:-1], with_crc(qr_body('foreign'))):
        assert scan(payload).status_code == 422
