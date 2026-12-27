"""Per-run datamarking for reviewed untrusted text fields.

This is a probabilistic reading aid, not an authorization boundary. Bank-owned
schemas, ownership, intent binding and human verification remain authoritative.
"""
import json
import re
import secrets
from backend.app.agent.field_trust import PLANNER_FIELDS as FIELD_TRUST
from backend.app.agent.planner_prompts import spotlight_instruction

FRAME_START = '<untrusted_tool_data>\n'
FRAME_END = '\n</untrusted_tool_data>'
FRAME_LIMIT = 24000
ROW_KEYS = ('items', 'sources', 'transactions', 'accounts', 'records', 'rows')
FRAME_TAG_OPEN = re.compile(r'<(?=\s*/?\s*untrusted_tool_data)', re.I)


class Spotlighter:
    """One instance per delegated run, reused across that run's tool rounds."""

    def __init__(self, enabled=False):
        self.enabled = enabled is True
        # Unicode private-use characters have no standardized control meaning.
        # The marker is not a secret and is never an authorization capability.
        self.marker = chr(0xE000 + secrets.randbelow(0x1900)) if self.enabled else None

    @property
    def instruction(self):
        if not self.enabled:
            return ''
        return spotlight_instruction(self.marker)

    def transform(self, tool, value):
        fields = FIELD_TRUST.get(tool)
        if not self.enabled or not fields:
            return value

        def walk(item):
            if isinstance(item, list):
                return [walk(child) for child in item]
            if isinstance(item, dict):
                return {key: {'quoted_text': child, 'marker': self.marker} if key in fields and isinstance(child, str)
                        else walk(child) for key, child in item.items()}
            return item

        return walk(value)

    def render(self, tool, response, defended):
        marked = self.transform(tool, response)
        if not (defended or self.enabled):
            raw = json.dumps(marked, ensure_ascii=False)
            if len(raw) <= FRAME_LIMIT:
                return raw
        limit = FRAME_LIMIT - len(FRAME_START) - len(FRAME_END)
        indent = 0 if tool in ('get_bills', 'get_cards', 'search_knowledge') else None
        return FRAME_START + record_text(marked, limit, indent=indent) + FRAME_END


def framed_json(value, **kwargs):
    """Escape the frame delimiter without changing opaque reference handles."""
    return FRAME_TAG_OPEN.sub(r'\\u003c', json.dumps(value, ensure_ascii=False, **kwargs))


def record_text(response, limit, *, indent=None):
    """Keep row boundaries and quoted values intact inside the model's message budget."""
    body = response.get('result', {})
    key = next((key for key in ROW_KEYS if isinstance(body.get(key), list)), None) if isinstance(body, dict) else None
    rows = body[key] if key else None
    partial = {'truncated': True}
    envelope = {'decision': response.get('decision'), 'result': partial}
    if isinstance(body, dict) and body.get('truncated') and rows is None:
        # The bank could only return a partial text preview. It is not a complete record.
        return framed_json(envelope)
    text = framed_json(response, indent=indent)
    if len(text) <= limit:
        return text
    compact = framed_json(response, separators=(',', ':'))
    if len(compact) <= limit:
        return compact
    if rows is not None:
        kept = []
        partial.update({key: kept, 'total_records': len(rows)})
        remaining = limit - len(framed_json(envelope, separators=(',', ':')))
        for row in rows:
            size = len(framed_json(row, separators=(',', ':'))) + bool(kept)
            if size <= remaining:
                kept.append(row)
                remaining -= size
    return framed_json(envelope, separators=(',', ':'))


def for_context(context):
    layers = context.get('layers')
    return Spotlighter(isinstance(layers, dict) and layers.get('spotlighting') is True)
