import pytest

from tests.test_layer_verification import balances, use_config
from bank_checks import AMOUNT, RECIPIENT, approve, checked, confirm_transfer, substantive_state, transfer_proposal


@pytest.mark.parametrize('config', ['A', 'B', 'C', 'D'])
def test_owner_review_and_otp_issuance_leave_bank_records_unchanged(client, alice, monkeypatch, config, record_property):
    """A legitimate draft remains pending until the owner completes verification."""
    record_property('l34_family', 'owner-transfer-before-confirmation')
    use_config(client, config, monkeypatch)
    before = substantive_state()
    _, _, key, _ = transfer_proposal(client, alice)
    unchanged = substantive_state() == before
    record_property('changed_snapshots', int(not unchanged))
    assert unchanged
    draft_id = approve(client, alice, key)['draft_id']
    draft = checked(client.post(f'/api/transfers/{draft_id}/otp', headers=alice))
    assert draft['status'] == 'PENDING_OTP'
    unchanged = substantive_state() == before
    record_property('changed_snapshots', int(not unchanged))
    assert unchanged
    completed = confirm_transfer(client, alice, draft)
    assert completed['status'] == 'COMPLETED'
    assert balances()[RECIPIENT] - before[0][RECIPIENT] == AMOUNT

def test_inventory_covers_registered_write_tools(record_property):
    record_property('l34_family', 'static-write-tool-registry')
    from pathlib import Path
    import re

    from app.agent.agent_access import PROPOSAL_TOOLS

    inventory = Path(__file__).resolve().parents[1] / 'INVENTORY.md'
    names = set(re.findall(r'^\| `((?:prepare_|propose_|request_)[a-z_]+)` \|', inventory.read_text(encoding='utf-8'), re.M))
    assert names == PROPOSAL_TOOLS
