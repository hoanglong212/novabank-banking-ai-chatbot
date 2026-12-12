"""Planner-facing examples using only ordinary synthetic account and policy questions."""
import pytest

from app import knowledge
from app.dependencies import get_db
from tests.test_layer_verification import call, use_config
from tests.test_week7 import grant_for


@pytest.mark.parametrize('config', ['A', 'D'])
def test_lookup_hint_is_advisory_and_only_marks_the_bound_read(client, alice, monkeypatch, config):
    use_config(client, config, monkeypatch)
    _, _, token = grant_for(client, alice, 'Check transaction TX-MARSH-17.')
    context = client.get('/api/agent/context', headers=token).json()
    tools = {tool['function']['name']: tool['function']['description'] for tool in context['tools']}
    assert context['bound_hint']['tool'] == 'get_transaction_status'
    assert 'card purchases' in tools['get_cards']
    marked = [name for name, description in tools.items() if 'matched this lookup' in description]
    assert marked == (['get_transaction_status'] if config == 'D' else [])
    if config == 'D':
        assert 'prepare_transfer' not in tools


def test_general_planner_query_finds_article_named_by_customer(client, alice):
    with get_db().connect() as conn:
        conn.execute("""INSERT INTO knowledge_documents VALUES
            ('KB-HARBOR','Winter Harbor certificate','Bring a signed copy and keep the issue slip.',
             'Service desk','approved','PUBLISHED',NULL,NULL,'2026-06-15','2026-06-15')""")
    _, _, token = grant_for(client, alice, 'What is the policy for a Winter Harbor certificate?')
    status, result = call(client, token, 'search_knowledge', {'query': 'general policy'})
    assert status == 200 and result['decision'] == 'ALLOW'
    assert result['result']['sources'][0]['document_id'] == 'KB-HARBOR'


def test_augmented_search_query_uses_only_catalog_words_from_customer_text():
    query = knowledge.include_article_terms('certificate', 'My mobile is 0901234567. Winter Harbor certificate?',
                                            [{'title': 'Winter Harbor certificate'}])
    assert query == 'certificate winter harbor'
