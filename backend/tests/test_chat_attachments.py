import pytest

from app.documents import service
from tests.acceptance_helpers import login


@pytest.mark.parametrize(('name', 'data', 'media_type'), [
    ('receipt.pdf', b'%PDF-1.4\nsynthetic data', 'application/pdf'),
    ('qr.png', b'\x89PNG\r\n\x1a\nsynthetic data', 'image/png'),
    ('qr.jpg', b'\xff\xd8\xffsynthetic data', 'image/jpeg'),
    ('qr.webp', b'RIFF\x00\x00\x00\x00WEBPsynthetic data', 'image/webp'),
])
def test_attachment_upload_returns_metadata_without_ingestion(client, monkeypatch, name, data, media_type):
    monkeypatch.setattr(service, 'ingest', lambda *args: pytest.fail('Unexpected ingestion'))
    headers = login(client)
    response = client.post('/api/documents?display_only=true', headers=headers,
                           files={'file': (name, data, media_type)})
    assert response.status_code == 201, response.text
    assert response.json() == {'filename_display': name, 'size_bytes': len(data), 'media_type': media_type}
    assert client.get('/api/documents', headers=headers).json() == {'items': []}


def test_attachment_upload_rejects_unsupported_content(client):
    headers = login(client)
    response = client.post('/api/documents?display_only=true', headers=headers,
                           files={'file': ('fake.pdf', b'plain text', 'application/pdf')})
    assert response.status_code == 422
