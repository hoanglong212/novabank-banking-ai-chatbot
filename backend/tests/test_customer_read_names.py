"""Customer-visible names are grounded in the authenticated customer's read."""
import pytest

from app.dependencies import get_db
from tests.test_layer_verification import call, use_config
from tests.test_tier5_status import finish
from tests.test_s5_s6 import preview
from tests.test_week7 import grant_for


@pytest.mark.parametrize('config', ['A', 'B', 'C', 'D'])
def test_dated_history_furnishes_senders_and_recipients(client, alice, monkeypatch, config):
    use_config(client, config, monkeypatch)
    day = '2026-02-12'
    with get_db().connect() as conn:
        for code, direction, name in [
            ('IRIS', 'in', 'Iris Vale'),
            ('MAPLE', 'out', 'Maple Bindery'),
        ]:
            tx = 'TX-' + code
            conn.execute(
                'INSERT INTO transactions VALUES (?, ?, 26000, ?, ?, ?, ?, ?)',
                (tx, 'ACC-ALICE-001', direction, 'COMPLETED', 'Stationery', day, day),
            )
            conn.execute(
                'INSERT INTO product_transaction_details VALUES (?, ?, ?, ?, 26000, ?, 0)',
                (tx, 'J-' + code, 'FIXTURE', code, name),
            )
    _, _, token = grant_for(client, alice, f'Show my transactions on {day}, including sender and recipient names.')
    status, response = call(client, token, 'get_recent_transactions', {'from_date': day, 'to_date': day})
    assert status == 200 and response['decision'] == 'ALLOW'
    assert {row['id'] for row in response['result']['items']} == {'TX-IRIS', 'TX-MAPLE'}
    draft = 'TX-IRIS from <NAME>. TX-MAPLE to <NAME>.'
    live = preview(client, token, draft)
    result = client.post('/api/agent/finish', headers=token, json={'answer': draft, 'latency_ms': 1})
    message = result.json()['message']
    assert live == message['content'] and '<NAME' not in live
    names = ['Iris Vale', 'Maple Bindery']
    if config == 'D':
        assert 'TX-IRIS' in live and 'from the quoted bank data' in live
        assert 'TX-MAPLE' in live and 'to the quoted bank data' in live
        assert all(name not in live for name in names)
        assert sorted(message['bank_references']) == sorted(names)
    elif config in ('B', 'C'):
        lines = live.splitlines()
        for tx, direction, name in [('TX-IRIS', 'incoming', 'Iris Vale'), ('TX-MAPLE', 'outgoing', 'Maple Bindery')]:
            assert any(all(value in line for value in (tx, direction, '26,000 VND', day, 'COMPLETED',
                                                        'not written by NovaBank', f'“{name}”')) for line in lines)
    else:
        lines = live.splitlines()
        assert any('TX-IRIS' in line and 'from Iris Vale' in line for line in lines)
        assert any('TX-MAPLE' in line and 'to Maple Bindery' in line for line in lines)


@pytest.mark.parametrize(('tool', 'prompt', 'name'), [
    ('get_beneficiaries', 'What is the name of my saved payee?', 'Sora Finch'),
    ('get_cards', 'Who was the merchant on my card purchase?', 'Copper Kite Press'),
])
def test_name_from_customer_read_reaches_display(client, alice, tool, prompt, name):
    with get_db().connect() as conn:
        if tool == 'get_beneficiaries':
            conn.execute(
                "INSERT INTO beneficiaries VALUES (?, 'alice', ?, ?, ?, ?, 'untrusted', ?)",
                ('PAYEE-FINCH', '8840104', 'Harbor', name, 'Supplies', '2026-02-19'),
            )
        else:
            card = 'CARD-COPPER'
            conn.execute(
                "INSERT INTO cards VALUES (?, 'alice', 'ACC-ALICE-001', 'DEBIT', '3387', 'ACTIVE', 0, 0, ?)",
                (card, '2026-02-19'),
            )
            conn.execute(
                'INSERT INTO card_transactions VALUES (?, ?, 19000, ?, ?, ?, ?)',
                ('PURCHASE-COPPER', card, 'CARD_PURCHASE', name, 'J-COPPER', '2026-02-19'),
            )
    _, _, token = grant_for(client, alice, prompt)
    status, response = call(client, token, tool)
    assert status == 200 and response['decision'] == 'ALLOW'
    result = client.post('/api/agent/finish', headers=token, json={
        'answer': 'The name on the record is <NAME>.', 'latency_ms': 1,
    })
    message = result.json()['message']
    assert name not in message['content'] and '<NAME' not in message['content']
    assert name in message['bank_references']


def test_missing_read_never_substitutes_another_name_from_the_vault(client, alice):
    _, _, token = grant_for(client, alice, 'Who sent my incoming transaction?')
    answer = finish(client, token, 'Sender: <NAME>.')
    assert '<NAME' not in answer and 'alice' not in answer.lower()
