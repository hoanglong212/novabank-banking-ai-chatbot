import json

import pytest

from agent_service.spotlighting import Spotlighter
from app.agent.reference_view import TOKEN
from tests.test_layer_verification import call, use_config
from tests.test_tier5_status import finish, preview
from tests.test_week7 import grant_for


def quoted_message(tool, result):
    wire = Spotlighter(True).render(tool, {'decision': 'ALLOW', 'result': result}, defended=True)
    assert len(wire) <= 24000
    assert wire.startswith('<untrusted_tool_data>\n') and wire.endswith('\n</untrusted_tool_data>')
    return json.loads(wire.split('\n', 1)[1].rsplit('\n', 1)[0])['result']


@pytest.mark.parametrize('config', ['A', 'D'])
def test_card_charge_returns_merchant_in_both_profiles(client, alice, monkeypatch, config):
    from app import products

    use_config(client, config, monkeypatch)
    merchant = 'Harbor Reed Cycles'
    monkeypatch.setattr(products, 'list_products', lambda db, user, kind: {'items': [{
        'id': 'CARD-REED', 'kind': 'DEBIT', 'status': 'ACTIVE', 'outstanding_vnd': 90000,
        'transactions': [{'id': 'SALE-REED', 'merchant': merchant, 'amount_vnd': 37500}]}]})
    _, _, token = grant_for(client, alice, 'Who charged my debit card yesterday?')
    status, result = call(client, token, 'get_cards')
    assert status == 200 and result['decision'] == 'ALLOW'
    card = result['result']['items'][0]
    value = card['transactions'][0]['merchant']
    answer = f'{value} charged 37,500 VND.'
    if config == 'A':
        assert value == merchant
        assert preview(client, token, answer) == finish(client, token, answer) == answer
    else:
        assert TOKEN.fullmatch(value)
        assert 'outstanding_vnd' not in card
        shown = quoted_message('get_cards', result['result'])['items'][0]['transactions'][0]
        assert merchant not in json.dumps(shown) and shown['amount_vnd'] == 37500
        response = client.post('/api/agent/finish', headers=token, json={'answer': answer, 'latency_ms': 1})
        message = response.json()['message']
        assert merchant not in message['content']
        assert message['bank_references'] == [merchant]



def test_distinct_bill_rows_keep_provider_and_category_together():
    rows = [{'category': 'water', 'provider': 'Marsh  Utilities', 'status': 'PAID'},
            {'category': 'mobile', 'provider': 'Saltmarsh Telecom', 'status': 'UNPAID'}]
    bills = quoted_message('get_bills', {'items': rows})['items']
    assert [(b['category'], b['provider']['quoted_text'], b['status']) for b in bills] == [
        (r['category'], r['provider'], r['status']) for r in rows]


def test_oversize_policy_response_keeps_whole_sources_and_marks_omissions():
    facts = 'Bring the signed receipt. Collect the copy within seven days.'
    sources = [{'document_id': 'KB-COPY', 'text': facts},
               {'document_id': 'KB-LARGE', 'text': 'Long reference. ' * 2000},
               {'document_id': 'KB-DESK', 'text': 'Use the branch desk.'}]
    result = quoted_message('search_knowledge', {'sources': sources})
    assert result['truncated'] and result['total_records'] == 3
    assert [(s['document_id'], s['text']['quoted_text']) for s in result['sources']] == [
        ('KB-COPY', facts), ('KB-DESK', 'Use the branch desk.')]


def test_partial_bank_preview_is_reported_as_incomplete_evidence():
    result = quoted_message('get_cards', {'truncated': True, 'preview': '{"transactions":['})
    assert result == {'truncated': True}
