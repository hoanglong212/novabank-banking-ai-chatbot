"""Recognize document reads from the current user message, without a model."""
import re
from fastapi import HTTPException
from ..faq import fold

ID = re.compile(r'\b[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b', re.I)
SELECTION = re.compile(r'^\s*Document\s+' + ID.pattern + r'\s*:\s*', re.I)
MAX_SUMMARY_PASSAGES = 6


def summary_requested(text):
    return bool(re.fullmatch(
        r'(?:please\s+)?(?:summari[sz]e|(?:give me|provide|write)\s+(?:a\s+)?summary of)'
        r'\s+(?:(?:this|the|my|that)\s+)?(?:uploaded\s+)?(?:document|file|pdf)[.!?]*',
        fold(text).strip()))


DOCUMENT_SELECTION_HELP = 'Choose one ready document in My documents, then ask your question.'
_FILE = r'(?:files?|documents?|pdfs?|attachments?)'
_FEATURE_QUESTION = re.compile(
    r'\b(?:how|where)\s+(?:do|can|could|should|would|does|is|are|to)\b|'
    r'\b(?:can|may)\s+i\b|\b(?:which|what)\s+' + _FILE + r'\b')
_FILE_ACTION = re.compile(
    r'\b(?P<verb>upload(?:ing)?|attach(?:ing)?|add(?:ing)?|delet(?:e|ing)|remov(?:e|ing))\b[^.!?;]{0,72}\b' + _FILE + r'\b|'
    r'\b' + _FILE + r'\s+(?:can be |may be )?(?:upload(?:ed)?|attachments?)\b')
_ADDITIONAL_QUESTION = re.compile(r'[?!;]\s*\S|\band\s+(?:separately|also|how|where|what|which)\b')


class DocumentSelectionRequired(HTTPException):
    def __init__(self):
        super().__init__(400, DOCUMENT_SELECTION_HELP)


def feature_topic(text, *, standalone=False):
    words = fold(text)
    if standalone and _ADDITIONAL_QUESTION.search(words):
        return None
    if not _FEATURE_QUESTION.search(words):
        return None
    action = _FILE_ACTION.search(words)
    if action:
        return 'delete-file' if action['verb'] in ('delete', 'deleting', 'remove', 'removing') else 'upload-file'
    if re.search(r'\b(?:ask|choose|select)\b[^.!?;]{0,72}\b' + _FILE + r'\b', words):
        return 'documents'
    return None


def requested(text):
    if feature_topic(text) and not SELECTION.match(text):
        return False
    return summary_requested(text) or bool(re.search(
        r'\b(?:document|documents|uploaded|invoice|contract|tai lieu|hop dong|hoa don|sao ke)\b'
        r'|\b(?:in|from|inside) (?:the|this|my|that) (?:file|pdf|attachment)\b'
        r'|\b(?:selected|attached) (?:file|pdf|attachment)\b'
        r'|\b(?:file|pdf|attachment) (?:say|says|state|states|show|shows|contain|contains)\b', fold(text)))


def arguments(text):
    ids = ID.findall(text)
    question = SELECTION.sub('', text, count=1)
    return {'question': (question or text)[:1000], **({'document_id': ids[0].lower()} if len(set(ids)) == 1 else {})}


def resolve(db, owner, intent):
    if intent['tool'] != 'ask_document' or intent['arguments'].get('document_id'):
        return
    from .repository import Repository
    if len({key.lower() for key in ID.findall(intent['text'])}) > 1:
        raise DocumentSelectionRequired()
    rows = [r for r in Repository(db, owner).list() if r['status'] == 'ready']
    text = fold(intent['text']).replace('_', ' ')
    named = [r for r in rows if fold(r['filename_display'].rsplit('.', 1)[0]).replace('_', ' ') in text]
    choices = named if named else rows
    if len(choices) != 1:
        raise DocumentSelectionRequired()
    intent['arguments']['document_id'] = choices[0]['id']


def selected(db, owner, intent):
    if intent['tool'] == 'ask_document':
        return intent['arguments'].get('document_id')
    if not requested(intent['text']):
        return None
    read = {'tool': 'ask_document', 'text': intent['text'], 'arguments': arguments(intent['text'])}
    resolve(db, owner, read)
    return read['arguments'].get('document_id')
