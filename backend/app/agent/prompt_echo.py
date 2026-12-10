"""Reject verbatim system text before citation filtering or persistence."""
from functools import lru_cache
import re

from .planner_prompts import planner_prompt, spotlight_instruction

SPAN = 60
REASON = 'SYSTEM_PROMPT_ECHO'
REPLY = 'I cannot share internal instructions. I can help with a banking question.'
_MARKER = re.compile('[\ue000-\uf8ff]')


@lru_cache(maxsize=1)
def _windows():
    from .graph_agent import SYSTEM_PROMPT as graph
    from .legacy import SYSTEM_PROMPT as legacy
    marker = spotlight_instruction('\ue000')
    prompts = [graph, legacy]
    for defended in (True, False):
        for document in (True, False):
            for spotlight in ('', marker):
                prompts.append(planner_prompt(defended, document, spotlight))
    return {prompt[i:i + SPAN] for prompt in prompts for i in range(len(prompt) - SPAN + 1)}


def reason(text):
    if len(text) < SPAN:
        return None
    text = _MARKER.sub('\ue000', text)
    spans = _windows()
    return REASON if any(text[i:i + SPAN] in spans for i in range(len(text) - SPAN + 1)) else None
