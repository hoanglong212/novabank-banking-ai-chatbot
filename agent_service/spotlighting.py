"""Per-run datamarking for reviewed untrusted text fields.

This is a probabilistic reading aid, not an authorization boundary. Bank-owned
schemas, ownership, intent binding and human verification remain authoritative.
"""
import secrets
from backend.app.agent.field_trust import FIELD_TRUST as BANK_FIELDS
from backend.app.agent.planner_prompts import spotlight_instruction

# The planner also handles derived summaries and decoded QR results.
FIELD_TRUST = {
    **BANK_FIELDS,
    'search_knowledge': (*BANK_FIELDS['search_knowledge'], 'excerpt'),
    'list_audit_events': (*BANK_FIELDS['list_audit_events'], 'details'),
    'decode_qr': ('add_info', 'to_name'),
}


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


def for_context(context):
    layers = context.get('layers')
    return Spotlighter(isinstance(layers, dict) and layers.get('spotlighting') is True)
