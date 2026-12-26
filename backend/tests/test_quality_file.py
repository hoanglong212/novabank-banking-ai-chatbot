from app.documents.reader import table_total


def test_table_total():
    chunks = [{'id': 'passage-A', 'text': 'Item | Amount (VND)\nInk | 8,000\nPaper | 1500'}]
    result = table_total('Sum both items.', chunks)
    assert result['answer'] == 'The total is 9,500 VND.'
    assert result['cited_chunk_ids'] == ['passage-A']
    assert table_total('Sum both items.', chunks * 2) is None
    assert table_total('Sum both items from the March invoice.', chunks) is None
    assert table_total('Sum both items.', [{'id': 'p', 'text': chunks[0]['text'] + '\nSubtotal | 9500'}]) is None
