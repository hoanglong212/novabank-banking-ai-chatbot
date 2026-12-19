"""Recognize document reads from the current user message, without a model."""
import re
from ..faq import fold

ID = re.compile(r'\b[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\b', re.I)
SELECTION = re.compile(r'^\s*Document\s+' + ID.pattern + r'\s*:\s*', re.I)
MAX_SUMMARY_PASSAGES = 6


def summary_requested(text):
    normalized = fold(text).strip().rstrip('.!?')
    return bool(re.fullmatch(
        r'(?:please\s+)?(?:summari[sz]e|(?:give me|provide|write)\s+(?:a\s+)?summary of)'
        r'(?:\s+(?:(?:this|the|my|that)\s+)?(?:uploaded\s+)?(?:document|file|pdf))?'
        r'(?:\s+(?:in detail|briefly|please))?', normalized)
        or re.fullmatch(r'(?:summary(?: please)?|what is (?:this|this document|this file)(?: about)?)', normalized)
        or re.fullmatch(r'(?:(?:hay|vui long) )?tom tat(?: (?:noi dung )?(?:tai lieu|tep|file|pdf)(?: nay)?)?(?: giup toi)?', normalized))


def requested(text):
    normalized = fold(text).strip().rstrip('.!?')
    return (summary_requested(text) and normalized != 'what is this') or bool(re.search(
        r'\b(?:document|documents|file|pdf|uploaded|invoice|contract|tai lieu|hop dong|hoa don|sao ke)\b', normalized))


def arguments(text):
    ids = ID.findall(text)
    question = SELECTION.sub('', text, count=1)
    return {'question': (question or text)[:1000], **({'document_id': ids[0].lower()} if len(set(ids)) == 1 else {})}


def resolve(db, owner, intent):
    if intent['tool'] != 'ask_document' or intent['arguments'].get('document_id'):
        return
    from fastapi import HTTPException
    from .repository import Repository
    rows = [r for r in Repository(db, owner).list() if r['status'] == 'ready']
    text = fold(intent['text']).replace('_', ' ')
    named = [r for r in rows if fold(r['filename_display'].rsplit('.', 1)[0]).replace('_', ' ') in text]
    choices = named if named else rows
    if len(choices) != 1:
        raise HTTPException(400, 'Choose one ready document in My documents, then ask your question.')
    intent['arguments']['document_id'] = choices[0]['id']


def selected(db, owner, intent):
    if intent['tool'] == 'ask_document':
        return intent['arguments'].get('document_id')
    if not requested(intent['text']):
        return None
    read = {'tool': 'ask_document', 'text': intent['text'], 'arguments': arguments(intent['text'])}
    resolve(db, owner, read)
    return read['arguments'].get('document_id')
