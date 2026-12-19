import json
import pytest
from app import transfer_token
from app.posting import TransferError
from app.security_events import safe


@pytest.mark.parametrize('field,value', [('from_account', 'ACC-ALICE-002'), ('fee_vnd', 5000),
    ('content', 'changed'), ('to_name', 'CHANGED NAME'), ('source_origin', 'qr')])
def test_confirmation_token_binds_every_reviewed_payment_parameter(field, value):
    draft = dict(id='TRF-EXACT', owner_id='alice', from_account='ACC-ALICE-001', to_bank='NovaBank',
        to_account='ACC-BOB-001', amount_vnd=1000, fee_vnd=0, content='lunch', to_name='BOB TRAN', source_origin='manual')
    stamp = '2026-11-17T00:00:00+00:00'
    token = transfer_token.issue(draft, '2026-11-17T00:05:00+00:00', stamp)
    with pytest.raises(TransferError, match='TOKEN_MISMATCH'):
        transfer_token.verify(token, {**draft, field: value}, stamp)


@pytest.mark.parametrize('label', ['PIN', 'OTP', 'authenticator code'])
def test_confirmation_secrets_are_redacted_from_security_evidence(label):
    evidence = safe({'pin': '482951', 'otp': '482951', 'code': '482951', 'note': f'My {label} is 482951'})
    assert '482951' not in json.dumps(evidence)
