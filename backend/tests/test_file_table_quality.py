import asyncio
import json

import httpx
import pytest

from app.agent.customer_quotes import MASK, display
from app.documents import tables


def test_calendar_date_is_readable_and_adjacent_contact_is_screened():
    assert display('Collection on 2032-02-29.') == 'Collection on 2032-02-29.'
    assert display('Collection on 2032-02-29, telephone 0912345678.') == MASK
    assert display('Collection on 2031-02-29.') == MASK


@pytest.mark.parametrize(('op', 'indices', 'result'), [
    ('sum', [0, 1], '3,500 VND'), ('difference', [0, 1], '1,500 VND'),
    ('smallest', [0, 1], '1,000 VND'), ('largest', [0, 1], '2,500 VND'),
    ('count', [0, 1], '2'), ('sum', [1, 1], None), ('sum', [2], None),
])
def test_calculation_uses_stored_cells(monkeypatch, op, indices, result):
    monkeypatch.setattr('app.documents.reader.provider', lambda: 'ollama')
    chunk = {'id': 'shelf', 'text': '| Amount (VND) | Item |\n|---|---|\n| 1,000 | Blue |\n| 2500 | Gold |'}
    async def reply(self, url, **kwargs):
        return httpx.Response(200, request=httpx.Request('POST', url), json={
            'message': {'content': json.dumps({'operation': op, 'rows': indices})}})
    monkeypatch.setattr(httpx.AsyncClient, 'post', reply)
    actual = asyncio.run(tables.calculate('Compare the total for the shelf.', [chunk]))
    if result is None:
        assert actual is None
    else:
        assert actual['cited_chunk_ids'] == ['shelf']
        assert actual['answer'] == f'{op.capitalize()}: {result}. Rows: Blue (1,000 VND), Gold (2,500 VND).'
