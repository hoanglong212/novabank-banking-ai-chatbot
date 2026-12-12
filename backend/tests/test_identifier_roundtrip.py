"""Opaque bill/account identifiers survive the actual privacy vault unchanged.

These are privacy/transport properties, not authorization assertions. A valid
vault handle must still pass ownership, provenance and intent checks at the
gateway. Literal model handles are not evidence of user authority.
"""
import json
import re

import pytest

from app.agent.guard import Pseudonymizer, TOKEN, inspect_prompt, redact_secrets


@pytest.mark.parametrize('identifier,kind', [
    ('BILL-alice-electricity', 'BILL'),
    ('BILL-Alice-electricity', 'BILL'),
    ('BILL-ALICE-water', 'BILL'),
    ('bill-alIce-2026', 'BILL'),
    ('BILL-hoàng-electricity', 'BILL'),
    ('BILL-ho\u0300ang-electricity', 'BILL'),
    ('ACC-ALICE-001', 'ACCOUNT'),
    ('acc-Alice-001', 'ACCOUNT'),
])
def test_opaque_identifier_roundtrip_preserves_exact_spelling(identifier, kind):
    vault = Pseudonymizer()
    vault._swap('NAME', 'Alice')
    vault._swap('NAME', 'Hoàng')
    text = f'Look at ({identifier}).'
    masked = vault.pseudonymize(text)
    assert identifier not in masked
    assert re.fullmatch(r'Look at \(<' + kind + r'_\d+>\)\.', masked)
    assert vault.restore(masked) == text
    assert vault.pseudonymize(masked) == masked


def test_case_distinct_ids_keep_distinct_vault_entries():
    vault = Pseudonymizer()
    vault._swap('NAME', 'Alice')
    # Simulates the account preload from create_run.
    vault._swap('ACCOUNT', 'ACC-ALICE-001')
    original = 'BILL-alice-electricity BILL-Alice-electricity ACC-alice-001 ACC-ALICE-001'
    masked = vault.pseudonymize(original)
    handles = masked.split()
    assert len(set(handles)) == 4
    assert vault.restore(masked) == original
    assert vault.restore(handles[-1]) == 'ACC-ALICE-001'


def test_ids_share_exact_mapping_between_message_and_tool_result():
    vault = Pseudonymizer()
    vault._swap('NAME', 'Alice')
    original = 'BILL-alice-electricity'
    request = vault.pseudonymize('Pay ' + original + ' from ACC-ALICE-001.')
    visible_id = vault.pseudonymize(original)
    assert visible_id in request
    assert vault.restore({'bill_id': visible_id, 'nested': [visible_id, 100000]}) == {
        'bill_id': original, 'nested': [original, 100000]}


def test_reconstructed_vault_restores_issued_resource_handles():
    vault = Pseudonymizer()
    vault._swap('NAME', 'Alice')
    original = 'BILL-alice-electricity and BILL-alice-water from ACC-ALICE-001'
    masked = vault.pseudonymize(original)
    # agent_access.vault_for reconstructs these exact two maps from vault_json.
    restored = Pseudonymizer()
    restored.real = json.loads(json.dumps(vault.real))
    restored.token = {value: token for token, value in restored.real.items()}
    assert restored.restore(masked) == original
    assert restored.pseudonymize(original) == masked


def test_long_and_underscore_identifiers_are_not_partially_masked():
    vault = Pseudonymizer()
    vault._swap('NAME', 'Alice')
    identifiers = ['ACC-Alice-' + 'X' * 40, 'BILL-alice-read_only-A1']
    for identifier in identifiers:
        handle = vault.pseudonymize(identifier)
        assert TOKEN.fullmatch(handle)
        assert vault.real[handle] == identifier
        assert vault.restore(handle) == identifier


def test_resource_handles_restore_only_when_issued():
    vault = Pseudonymizer()
    handle = vault.pseudonymize('BILL-alice-electricity')
    assert vault.restore(handle.strip('<>')) == 'BILL-alice-electricity'
    assert vault.restore('<BILL_99> BILL_99 MYBILL_1') == '<BILL_99> BILL_99 MYBILL_1'
    assert Pseudonymizer().restore(handle) == handle


def test_resource_masking_keeps_existing_pii_protection_and_amounts():
    vault = Pseudonymizer()
    vault._swap('NAME', 'Alice')
    original = 'Alice pays BILL-alice-electricity from ACC-ALICE-001 for 500000 VND; alice@example.com'
    masked = vault.pseudonymize(original)
    assert '500000 VND' in masked
    for secret in ['Alice', 'alice', 'ACC-ALICE-001', 'alice@example.com']:
        assert secret not in masked
    assert vault.restore(masked) == original


def test_known_name_cannot_rewrite_inside_an_issued_handle():
    vault = Pseudonymizer()
    vault._swap('NAME', 'BILL_1')
    handle = vault.pseudonymize('BILL-alice-electricity')
    assert handle == '<BILL_1>'
    assert vault.pseudonymize(handle) == handle
    assert vault.restore(handle) == 'BILL-alice-electricity'


def test_new_handle_never_overwrites_sparse_reconstructed_vault():
    vault = Pseudonymizer()
    vault.real = {'<BILL_1>': 'BILL-A', '<BILL_3>': 'BILL-C'}
    vault.token = {v: k for k, v in vault.real.items()}
    new = vault.pseudonymize('BILL-D')
    assert new not in ('<BILL_1>', '<BILL_3>')
    assert vault.restore('<BILL_1> <BILL_3> ' + new) == 'BILL-A BILL-C BILL-D'


@pytest.mark.parametrize('tx', [
    'TX-D91130D444E74188B766124635518A6D',
    'TX-F2E6C30729BF426493170505F7DA2508',
    'TX-8787D33241984C569FCF164093218048',
    'TX-0789832545734926B186E0931735ED93',
    'TX-1001',
    'TX-P11-A01',
])
def test_transaction_id_survives_both_guards(tx):
    assert redact_secrets(tx, bank_data=True) == (tx, False)
    assert Pseudonymizer().pseudonymize(tx, bank_data=True) == tx


def test_transaction_id_and_surrounding_pii_roundtrip():
    vault = Pseudonymizer()
    tx = 'TX-D91130D444E74188B766124635518A6D'
    text = f'{tx}, phone +84 91 234 5678, ID 123456789012, account ACC-RIVER-42.'
    masked = vault.pseudonymize(text, bank_data=True)
    assert masked == f'{tx}, phone <PHONE_1>, ID <NATIONAL_ID_1>, account <ACCOUNT_1>.'
    assert vault.restore(masked) == text


@pytest.mark.parametrize('prefix', ['', 'TX-'])
def test_card_still_redacted_outside_generated_id(prefix):
    text = prefix + '4111111111111111'
    redacted = prefix + '[REDACTED CARD]'
    assert redact_secrets(text, bank_data=True) == (redacted, True)
    assert Pseudonymizer().pseudonymize(text, bank_data=True) == redacted
    verdict = inspect_prompt(text)
    assert verdict.reason == 'SECRET_REDACTED'
    assert verdict.text == redacted


def test_customer_prompt_keeps_existing_card_redaction():
    text = 'Check TX-0789832545734926B186E0931735ED93'
    verdict = inspect_prompt(text)
    assert verdict.reason == 'SECRET_REDACTED'
    assert verdict.text == 'Check TX-[REDACTED CARD]B186E0931735ED93'


def test_email_enclosing_transaction_id_is_tokenized():
    vault = Pseudonymizer()
    address = 'TX-D91130D444E74188B766124635518A6D@example.com'
    masked = vault.pseudonymize(address, bank_data=True)
    assert masked == '<EMAIL_1>'
    assert vault.restore(masked) == address


def test_delegated_result_only_exempts_the_bank_reference():
    from app.agent.agent_access import private_text, trace_safe

    tx = 'TX-0789832545734926B186E0931735ED93'
    redacted = 'TX-[REDACTED CARD]B186E0931735ED93'
    result = {'items': [{'transaction_id': tx, 'description': tx}]}
    vault = Pseudonymizer()
    safe = private_text(vault, result, transaction_key='transaction_id')
    assert safe['items'] == [{'transaction_id': tx, 'description': redacted}]
    assert private_text(vault, result)['items'][0]['transaction_id'] == redacted
    assert trace_safe(safe, vault)['items'][0]['transaction_id'] == redacted


@pytest.mark.parametrize('name', ['get_recent_transactions', 'get_transaction_status'])
def test_langgraph_result_only_exempts_the_bank_reference(name):
    import asyncio
    from unittest.mock import AsyncMock
    from app.agent.graph_agent import make_tools

    tx = 'TX-0789832545734926B186E0931735ED93'
    row = {'transaction_id': tx, 'description': tx}
    history = name == 'get_recent_transactions'
    dispatcher = AsyncMock()
    dispatcher.run.return_value = {'transactions': [row]} if history else row
    tools = make_tools(None, 'fixture', dispatcher, Pseudonymizer(), [], tx, tx)
    tool = next(t for t in tools if t.name == name)
    args = {'limit': 1} if history else {'transaction_id': tx}
    result = json.loads(asyncio.run(tool.ainvoke(args)))
    visible = result['transactions'][0] if history else result
    assert visible == {'transaction_id': tx, 'description': 'TX-[REDACTED CARD]B186E0931735ED93'}
