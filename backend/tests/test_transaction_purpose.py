"""Transaction purposes come from the owned, allowed transaction read."""
import pytest

from app.agent.reference_view import TOKEN
from app.dependencies import get_db
from tests.test_tier5_status import finish, preview, read
from tests.test_week7 import grant_for


@pytest.mark.parametrize(('question', 'visible'), [
    ('What was transaction TX-PARCEL for?', True),
    ('What is the status of TX-PARCEL?', False),
])
def test_purpose_in_preview_and_final_depends_on_requested_field(client, alice, question, visible):
    description = 'Packing paper for the ceramics fair'
    with get_db().connect() as conn:
        conn.execute(
            "INSERT INTO transactions VALUES ('TX-PARCEL', 'ACC-ALICE-001', 82000, 'out', 'COMPLETED', ?, ?, ?)",
            (description, '2026-02-12', '2026-02-12'),
        )
    _, _, token = grant_for(client, alice, question)
    seen = read(client, token, 'get_transaction_status', transaction_id='TX-PARCEL')
    reference = seen['description']
    assert TOKEN.fullmatch(reference)
    answer = 'The payment was for ' + reference + '.'
    shown = preview(client, token, answer)
    response = client.post('/api/agent/finish', headers=token, json={'answer': answer, 'latency_ms': 1})
    message = response.json()['message']
    assert shown == message['content']
    assert 'TX-PARCEL' in shown
    assert description not in shown
    assert message.get('bank_references', []) == ([description] if visible else [])


@pytest.mark.parametrize(('recorded', 'draft'), [
    ('Recycled paper', 'The purchase was a calendar.'),
    ('[REDACTED SECRET]', 'The purpose was [REDACTED SECRET].'),
    ('[withheld: source check unavailable]', 'The memo was [withheld: source check unavailable].'),
])
def test_unverified_or_withheld_descriptions_stay_out_of_the_status(recorded, draft):
    from app.agent_output import verified_description
    assert verified_description(recorded, draft) is None
