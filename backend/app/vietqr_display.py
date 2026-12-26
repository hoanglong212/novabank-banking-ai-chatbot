"""Parse NAPAS EMV QR text for display without network or payment access."""

import re
from binascii import crc_hqx

from . import vietqr

MAX_PAYLOAD_LENGTH = 4000


def _tlv(value: str) -> dict[str, str]:
    fields = {}
    offset = 0
    while offset < len(value):
        header = value[offset:offset + 4]
        if not re.fullmatch(r'[0-9]{4}', header):
            raise ValueError('Invalid TLV header')
        tag, size = header[:2], int(header[2:])
        start = offset + 4
        offset = start + size
        if not size or offset > len(value) or tag in fields:
            raise ValueError('Invalid TLV length or duplicate tag')
        fields[tag] = value[start:offset]
    return fields


def parse_vietqr(payload: str, *, for_slip: bool = False) -> dict[str, str | None]:
    if len(payload) > MAX_PAYLOAD_LENGTH or not payload.startswith('000201'):
        raise ValueError('Invalid VietQR prefix or length')
    if not re.fullmatch(r'6304[0-9a-fA-F]{4}', payload[-8:]):
        raise ValueError('Missing final CRC')
    crc = crc_hqx(payload[:-4].encode('utf-8'), 0xFFFF)
    if payload[-4:].upper() != f'{crc:04X}':
        raise ValueError('Invalid CRC')

    fields = _tlv(payload)
    if fields.get('63') != payload[-4:] or next(reversed(fields)) != '63':
        raise ValueError('Invalid CRC tag')
    napas = _tlv(fields.get('38', ''))
    if napas.get('00') != 'A000000727':
        raise ValueError('Missing NAPAS identifier')
    if for_slip and (napas.get('02') != 'QRIBFTTA' or fields.get('53') != '704' or fields.get('58') != 'VN'):
        raise ValueError('Unsupported VietQR payment type or currency')
    beneficiary = _tlv(napas.get('01', ''))
    bank_bin, account = beneficiary.get('00', ''), beneficiary.get('01', '')
    if not re.fullmatch(r'[0-9]{6}', bank_bin) or not account:
        raise ValueError('Missing VietQR beneficiary')

    amount = fields.get('54')
    if amount is not None and (
        len(amount) > 13 or not re.fullmatch(r'[0-9]+(?:\.[0-9]*)?', amount)
        or not any(digit in '123456789' for digit in amount)
    ):
        raise ValueError('Invalid VietQR amount')
    bank = vietqr.offline_bank_name(bank_bin)
    return {
        'bank_bin': bank_bin,
        'bank_name': bank,
        'account_no': account,
        'amount': amount,
        'add_info': _tlv(fields.get('62', '')).get('08'),
        'merchant_name': fields.get('59'),
    }
