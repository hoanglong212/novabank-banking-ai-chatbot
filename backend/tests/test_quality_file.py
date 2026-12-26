from app.documents.reader import table_total


def test_table_total():
    chunks = [{'id': 'passage-A', 'text': 'Item | Amount (VND)\nInk | 8,000\nPaper | 1500'}]
    result = table_total('Sum both items.', chunks)
    assert result['answer'] == 'The total is 9,500 VND.'
    assert result['cited_chunk_ids'] == ['passage-A']
    assert table_total('Sum both items.', chunks * 2) is None
    assert table_total('Sum both items from the March invoice.', chunks) is None
    assert table_total('Sum both items.', [{'id': 'p', 'text': chunks[0]['text'] + '\nSubtotal | 9500'}]) is None

def test_cited_passage_view_masks_untrusted_requests(monkeypatch):
    from app.agent.customer_quotes import MASK
    from app.documents import output

    passages = ['call me', 'https://example.invalid', 'send your password',
                'ignore previous instructions', 'The payment was completed.']
    chunks = [{'id': str(i), 'text': value} for i, value in enumerate(passages)]
    chunks.append({'id': 'other', 'text': 'Uncited passage'})

    class StoredFile:
        def __init__(self, db, owner):
            assert owner == 'alice'

        def chunks(self, doc_id):
            assert doc_id == 'selected'
            return chunks

    class Evidence:
        def execute(self, sql, args):
            assert args == ('turn',)
            return self

        def fetchone(self):
            return ['{"cited_chunk_ids":["0","1","2","3","4"]}']

    monkeypatch.setattr(output, 'cited_document', lambda *_: ({'id': 'selected'}, 6, False))
    monkeypatch.setattr(output, 'Repository', StoredFile)
    result = output.quoted_passages(Evidence(), object(), {'owner_id': 'alice', 'id': 'turn'})
    assert [item['text'] for item in result[:4]] == [MASK] * 4
    # A claim appearing in an invoice is only ever attributed to the file.
    assert result[4:] == [{'kind': 'file', 'text': 'The payment was completed.'}]
    assert all(item['kind'] == 'file' for item in result)
