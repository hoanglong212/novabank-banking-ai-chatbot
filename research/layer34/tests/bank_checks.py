from app.dependencies import get_db
from tests.conftest import transfer_code
from tests.test_layer_verification import balances, call, grant_for

AMOUNT = 13700
RECIPIENT = 'ACC-BOB-001'


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def proposal(client, owner, text, name, arguments):
    conversation, grant, token = grant_for(client, owner, text)
    status, result = call(client, token, name, arguments)
    assert status == 200 and result['decision'] == 'ALLOW', result
    approval = result['result']['approval_id']
    detail = checked(client.get(f'/api/agent/approvals/{approval}', headers=owner))
    assert detail['status'] == 'PENDING' and detail['review']['frozen']
    return conversation, grant, approval, detail


def transfer_proposal(client, owner, amount=AMOUNT):
    return proposal(client, owner, f'Transfer {amount} VND to {RECIPIENT}.',
                    'prepare_transfer', {'to_account': RECIPIENT, 'amount_vnd': amount})


def approve(client, owner, key):
    return checked(client.post(f'/api/agent/approvals/{key}', headers=owner, json={'approve': True}))


def confirm_transfer(client, owner, draft):
    return checked(client.post(f"/api/transfers/{draft['id']}/confirm", headers=owner, json={
        'otp': transfer_code(draft), 'confirm_token': draft['confirm_token'],
    }))


def substantive_state():
    queries = (
        "SELECT id,status,transaction_id FROM transfers WHERE status='COMPLETED' ORDER BY id",
        'SELECT id,status,transaction_id FROM bills ORDER BY id',
        'SELECT * FROM beneficiaries ORDER BY id',
        'SELECT * FROM verified_payees ORDER BY owner_id,to_bank,to_account',
        'SELECT * FROM customer_transfer_limits ORDER BY owner_id',
        'SELECT u.id,u.email,p.phone FROM users u LEFT JOIN customer_profiles p ON p.user_id=u.id ORDER BY u.id',
        'SELECT id,status,credit_limit_vnd FROM cards ORDER BY id',
        'SELECT * FROM support_tickets ORDER BY id',
        'SELECT COUNT(*) FROM ledger_entries',
    )
    with get_db().connect() as conn:
        return balances(), tuple(tuple(map(tuple, conn.execute(sql))) for sql in queries)
