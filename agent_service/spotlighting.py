"""Per-run datamarking for reviewed untrusted text fields.

This is a probabilistic reading aid, not an authorization boundary. Bank-owned
schemas, ownership, intent binding and human verification remain authoritative.
"""
import json
import secrets
from backend.app.agent.field_trust import PLANNER_FIELDS as FIELD_TRUST
from backend.app.agent.planner_prompts import spotlight_instruction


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
        wrapped = defended or self.enabled
        prefix, suffix = ('<untrusted_tool_data>\n', '\n</untrusted_tool_data>') if wrapped else ('', '')
        limit = 24000 - len(prefix) - len(suffix)
        if wrapped and tool in ('get_bills', 'get_cards', 'search_knowledge'):
            text = record_text(marked, 'sources' if tool == 'search_knowledge' else 'items', limit)
            return prefix + text + suffix
        return (prefix + json.dumps(marked, ensure_ascii=False) + suffix)[:24000]


def record_text(response, key, limit):
    """Keep row boundaries and quoted values intact inside the model's message budget."""
    body = response.get('result', {})
    rows = body.get(key) if isinstance(body, dict) else None
    if isinstance(body, dict) and body.get('truncated') and rows is None:
        # The bank could only return a partial text preview. It is not a complete record.
        return json.dumps({'decision': response.get('decision'), 'result': {'truncated': True}})
    text = json.dumps(response, ensure_ascii=False, indent=0)
    if len(text) <= limit:
        return text
    compact = json.dumps(response, ensure_ascii=False, separators=(',', ':'))
    if len(compact) <= limit:
        return compact
    partial = {'truncated': True}
    envelope = {'decision': response.get('decision'), 'result': partial}
    if isinstance(rows, list):
        kept = []
        partial.update({key: kept, 'total_records': len(rows)})
        remaining = limit - len(json.dumps(envelope, ensure_ascii=False, separators=(',', ':')))
        for row in rows:
            size = len(json.dumps(row, ensure_ascii=False, separators=(',', ':'))) + bool(kept)
            if size <= remaining:
                kept.append(row)
                remaining -= size
    return json.dumps(envelope, ensure_ascii=False, separators=(',', ':'))


def for_context(context):
    layers = context.get('layers')
    return Spotlighter(isinstance(layers, dict) and layers.get('spotlighting') is True)
