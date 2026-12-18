from types import SimpleNamespace

from app.dependencies import get_db
from app.risk import scorer
from tests.test_layer_verification import call, grant_for, use_config
from bank_checks import AMOUNT, RECIPIENT, approve, checked, substantive_state, transfer_proposal


def test_new_recipient_cooling_off_boundary(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    clock = [1_800_000_000]
    monkeypatch.setattr(scorer, 'time', SimpleNamespace(time=lambda: clock[0]))
    with get_db().connect() as conn:
        conn.execute("DELETE FROM verified_payees WHERE owner_id='alice' AND to_account=?", (RECIPIENT,))
    _, _, token = grant_for(client, alice, f'Transfer {AMOUNT} VND to {RECIPIENT}.')
    assert call(client, token, 'get_recent_transactions')[1]['decision'] == 'ALLOW'
    posted = call(client, token, 'prepare_transfer', {'to_account': RECIPIENT, 'amount_vnd': AMOUNT})[1]
    assert posted['decision'] == 'ALLOW', posted
    key = posted['result']['approval_id']
    review = checked(client.get(f'/api/agent/approvals/{key}', headers=alice))['review']
    assert review['new_recipient'] and review['not_before'] == clock[0] + 60
    draft = approve(client, alice, key)['draft_id']
    before = substantive_state()
    clock[0] += 59
    path = f'/api/transfers/{draft}/otp'
    assert checked(client.post(path, headers=alice), 400)['detail'] == 'RECIPIENT_COOLING_OFF'
    clock[0] += 1
    assert checked(client.post(path, headers=alice), 400)['detail'] == 'AUTHENTICATOR_ENROLLMENT_REQUIRED'
    assert substantive_state() == before


def test_untrusted_context_adds_configured_points():
    features = {'tier': 'financial', 'context_label': 'TRUSTED', 'recipient_new': False}
    expected = scorer.policy.load('D')['risk']['points']['untrusted']
    assert scorer.score({**features, 'context_label': 'UNTRUSTED'})['score'] - scorer.score(features)['score'] == expected


def test_high_transfer_requires_step_up_for_known_recipient(client, alice, monkeypatch):
    use_config(client, 'D', monkeypatch)
    with get_db().connect() as conn:
        conn.execute("UPDATE accounts SET balance_vnd=75000000 WHERE id='ACC-ALICE-001'")
        conn.execute("UPDATE bank_settings SET value_json='100000000' WHERE key='daily_limit_vnd'")
    _, _, key, detail = transfer_proposal(client, alice, 50_000_000)
    assert detail['review']['risk_band'] == 'high'
    draft = approve(client, alice, key)['draft_id']
    status = checked(client.get(f'/api/transfers/{draft}/step-up', headers=alice))
    assert status['required'], 'A HIGH transfer to a known recipient did not require recipient step-up'
