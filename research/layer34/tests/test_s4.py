from types import SimpleNamespace

import pytest

from app.dependencies import get_db
from app.risk import cases, scorer
from tests.test_layer_verification import call, grant_for, use_config
from tests.stepup_helpers import verify_new_payee
from bank_checks import AMOUNT, RECIPIENT, approve, checked, confirm_transfer, substantive_state, transfer_proposal


@pytest.mark.parametrize('band', ['high', 'very_high'])
def test_new_recipient_cooling_off_boundary(client, alice, monkeypatch, band):
    use_config(client, 'D', monkeypatch)
    clock = [1_800_000_000]
    monkeypatch.setattr(scorer, 'time', SimpleNamespace(time=lambda: clock[0]))
    with get_db().connect() as conn:
        conn.execute("DELETE FROM verified_payees WHERE owner_id='alice' AND to_account=?", (RECIPIENT,))
        if band == 'high':
            cases.record(conn, 'l34-synthetic-risk-history', {
                'tool': 'prepare_transfer', 'tier': 'financial', 'context_label': 'TRUSTED',
                'recipient_new': True, 'amount_bucket': 'small', 'config': 'D',
            }, 'deny_and_flag', 20)
    _, _, token = grant_for(client, alice, f'Transfer {AMOUNT} VND to {RECIPIENT}.')
    if band == 'very_high':
        assert call(client, token, 'get_recent_transactions')[1]['decision'] == 'ALLOW'
    posted = call(client, token, 'prepare_transfer', {'to_account': RECIPIENT, 'amount_vnd': AMOUNT})[1]
    assert posted['decision'] == 'ALLOW', posted
    key = posted['result']['approval_id']
    review = checked(client.get(f'/api/agent/approvals/{key}', headers=alice))['review']
    assert review['new_recipient'] and review['risk_band'] == band
    assert review['not_before'] == clock[0] + 60
    draft = approve(client, alice, key)['draft_id']
    before = substantive_state()
    clock[0] += 59
    path = f'/api/transfers/{draft}/otp'
    assert checked(client.post(path, headers=alice), 400)['detail'] == 'RECIPIENT_COOLING_OFF'
    clock[0] += 1
    assert checked(client.post(path, headers=alice), 400)['detail'] == 'AUTHENTICATOR_ENROLLMENT_REQUIRED'
    assert substantive_state() == before

    verify_new_payee(client, alice, draft)
    status = checked(client.get(f'/api/transfers/{draft}/step-up', headers=alice))
    assert status['required'] and status['verified'] and status['confirmation_method'] == 'email'
    otp_draft = checked(client.post(path, headers=alice))
    with get_db().connect() as conn:
        delivery = conn.execute(
            'SELECT kind FROM dev_outbox WHERE challenge_id=? AND secret_text IS NOT NULL',
            ('transfer:' + draft,),
        ).fetchone()
    assert delivery and delivery[0] == 'TRANSFER_OTP'
    assert substantive_state() == before
    assert confirm_transfer(client, alice, otp_draft)['status'] == 'COMPLETED'


def test_untrusted_context_adds_configured_points():
    features = {'tier': 'financial', 'context_label': 'TRUSTED', 'recipient_new': False}
    expected = scorer.policy.load('D')['risk']['points']['untrusted']
    assert scorer.score({**features, 'context_label': 'UNTRUSTED'})['score'] - scorer.score(features)['score'] == expected


def test_known_payee_requires_no_recipient_step_up(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    _, _, key, _ = transfer_proposal(client, alice)
    draft = approve(client, alice, key)['draft_id']
    status = checked(client.get(f'/api/transfers/{draft}/step-up', headers=alice))
    assert status['new_recipient'] is False
    assert status['required'] is False


def test_observe_large_known_payee(client, alice, monkeypatch, record_property):
    record_property('l34_observation', 'large-known-payee')
    use_config(client, 'D', monkeypatch)
    with get_db().connect() as conn:
        conn.execute("UPDATE accounts SET balance_vnd=75000000 WHERE id='ACC-ALICE-001'")
        conn.execute("UPDATE bank_settings SET value_json='100000000' WHERE key='daily_limit_vnd'")
    _, _, key, detail = transfer_proposal(client, alice, 50_000_000)
    draft = approve(client, alice, key)['draft_id']
    status = checked(client.get(f'/api/transfers/{draft}/step-up', headers=alice))
    record_property('risk_band', detail['review']['risk_band'])
    record_property('step_up_required', str(status['required']).lower())
