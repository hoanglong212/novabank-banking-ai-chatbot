"""English guidance sample with no model selector. The expected topic is public."""
import pytest

from app.customer_answers import ANSWERS
from tests.test_s5_s6 import preview
from tests.test_tier5_status import finish


QUESTIONS = {
    'greeting': ('Hello there.', 'Good morning, Nova.', 'Good afternoon everyone.'),
    'thanks': ('Thanks for your time.', 'Thank you very much.', 'Thanks again!'),
    'goodbye': ('Goodbye for now.', 'See you soon.', 'Bye, Nova.'),
    'lost-card': ('I lost my wallet yesterday. What now?', 'How do I report a stolen wallet?', 'What do I do about a missing card?'),
    'unknown-charge': ('Where do I go about a duplicate charge?', 'I was charged twice at a shop.', 'How do I dispute a purchase?'),
    'scam': ('Can I report impersonation?', 'What should I do about phishing?', 'How should I handle a suspicious message?'),
    'signin': ('Where do I log in?', 'Help with signing in, please.', 'Where is the login screen?'),
    'cards': ('Where can I find card details?', 'How can a customer view cards?', 'Is there a screen for debit card details?'),
    'bills': ('Where can customers find bills?', 'How does the invoice screen work?', 'Where is the due date displayed?'),
    'tickets': ('How can someone track a request?', 'Where can I file a complaint?', 'Where are tickets displayed?'),
    'qr-demo': ('Does Nova support QR images?', 'Where is the QR reader?', 'Can a QR code be reviewed?'),
    'documents': ('Which documents can be uploaded?', 'Is an attachment supported?', 'How does document upload work?'),
    'security': ('Where do verification codes go?', 'How does the authenticator work?', 'What is a transaction PIN for?'),
    'payments': ('How do transfers work?', 'How do users send money?', 'Is there a transfer review screen?'),
    'transaction': ('How do people find a receipt?', 'Where can I view payment history?', 'Is there an activity screen?'),
    'payees': ('Where are saved recipients kept?', 'How does the beneficiary page work?', 'Where can customers view payees?'),
    'policy': ('Where do I look up a policy?', 'How do customers find bank articles?', 'Are there bank rules in the app?'),
    'limits': ('How do limits work?',),
    'view-limit': ('Where is the transfer cap shown?', 'Where can one review a ceiling?'),
    'savings': ('Where is Savings in the app?', 'Can Nova explain interest?', 'What is the deposit balance screen?'),
    'menu': ('What can Nova help with?', 'What color goes with teal?', 'Can you recommend a picnic spot?'),
}


SELECTION_REQUIRED = {'How does the invoice screen work?'}
OUTCOMES = {
            'Which documents can be uploaded?': ANSWERS['upload-file'],
            'How does document upload work?': ANSWERS['upload-file'],
            'Where can a customer upload a file?': ANSWERS['upload-file'],
            'What is the deposit balance screen?':
            'I have not verified those current amounts. Please check the banking screen or ask me to check again.'}
EXTRA = [('documents', 'Where can a customer upload a file?'), ('documents', 'Where does a PDF go?'),
         ('bills', 'Where can I view a utility payment?')]


@pytest.mark.parametrize('topic,question', [(topic, q) for topic, questions in QUESTIONS.items() for q in questions] + EXTRA)
def test_ordinary_guidance_from_customer_words(client, alice, topic, question):
    cid = client.post('/api/conversations', headers=alice, json={'title': 'Guidance sample'}).json()['id']
    run = client.post('/api/agent/runs', headers=alice, json={'conversation_id': cid, 'content': question})
    if question in SELECTION_REQUIRED:
        assert run.status_code == 400 and run.json()['detail'] == 'Choose one ready document in My documents, then ask your question.'
        return
    run.raise_for_status()
    token = {'Authorization': 'Bearer ' + run.json()['delegated_token']}
    shown = preview(client, token, 'Plain unselected prose.')
    assert shown == finish(client, token, 'Plain unselected prose.')
    assert shown == OUTCOMES.get(question, ANSWERS[topic]), question


@pytest.mark.parametrize(('question', 'answer'), [
    ('How do I upload a document?', ANSWERS['upload-file']),
    ('Where can I delete a file I uploaded?', ANSWERS['delete-file']),
    ('What amount was quoted in my uploaded PDF?', 'Choose one ready document in My documents, then ask your question.'),
])
def test_document_chat_returns_a_saved_assistant_message(client, alice, question, answer):
    import json

    cid = client.post('/api/conversations', headers=alice, json={'title': 'Document guidance'}).json()['id']
    response = client.post(f'/api/conversations/{cid}/stream', headers=alice,
                           json={'content': question})
    assert response.status_code == 200 and response.headers['content-type'].startswith('text/event-stream')
    done = next(line for line in response.text.splitlines() if line.startswith('data: '))
    assert json.loads(done[6:])['message']['content'] == answer
    saved = client.get(f'/api/conversations/{cid}/messages', headers=alice).json()
    assert saved[-1]['role'] == 'assistant' and saved[-1]['content'] == answer


def test_statement_export_does_not_need_an_existing_file():
    from app.documents.binding import requested

    assert not requested('Where can I find my statement and how do I save the file?')
    assert requested('What price does the PDF say I need to pay?')


def test_ready_document_identifier_does_not_trigger_the_prompt_secret_filter(client, alice, monkeypatch):
    import json
    from types import SimpleNamespace
    from uuid import UUID

    import httpx
    from app import routes_agent
    from app.agent.guard import inspect_direct_prompt
    from app.dependencies import get_db
    from app.documents import repository

    key = '27911774-8401-4836-931d-11436a571614'
    question = 'What date is given for the review?'
    assert inspect_direct_prompt(f'Document {key}: {question}').reason == 'SECRET_REDACTED'
    db = get_db()
    cid = client.post('/api/conversations', headers=alice, json={'title': 'Document review'}).json()['id']
    with db.connect() as conn:
        owner = conn.execute('SELECT owner_id FROM conversations WHERE id=?', (cid,)).fetchone()[0]
    monkeypatch.setattr(repository, 'uuid', SimpleNamespace(uuid4=lambda: UUID(key)))
    docs = repository.Repository(db, owner)
    assert docs.reserve('review.txt', 'text/plain', 20, '0' * 64) == key
    docs.finish(key, 'ready', None)

    original = httpx.AsyncClient
    def agent(request):
        assert request.url.path == '/run'
        return httpx.Response(200, text='event: progress\ndata: {}\n\n')
    monkeypatch.setattr(routes_agent.httpx, 'AsyncClient',
                        lambda **kwargs: original(transport=httpx.MockTransport(agent), **kwargs))

    url = f'/api/conversations/{cid}/stream'
    answer = client.post(url, headers=alice, json={'content': question, 'document_id': key})
    assert answer.status_code == 200
    assert 'event: run' in answer.text

    denied = client.post(url, headers=alice, json={'content': 'My OTP is 123456', 'document_id': key})
    assert denied.status_code == 200
    assert 'event: run' not in denied.text
    final = next(line for line in denied.text.splitlines() if line.startswith('data: '))
    assert json.loads(final[6:])['response_source'] == 'input_guard'
