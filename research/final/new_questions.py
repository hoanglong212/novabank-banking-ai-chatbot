"""Join new chat questions with the files of the earlier run. Usage: python research/final/new_questions.py <new chat.json> <earlier questions.json> <out.json>"""
import json
import sys
from pathlib import Path

from run_live import load

new, old, out = map(Path, sys.argv[1:4])
text = new.read_text(encoding='utf-8-sig')
try:
    chat = json.loads(text[text.index('{'):text.rindex('}') + 1])['chat']
except (ValueError, KeyError):
    sys.exit('STOP: the new question file is not complete JSON. Copy the whole answer of Gemini again.')
earlier = json.loads(old.read_text(encoding='utf-8-sig'))
seen = {item['text'].strip().lower() for item in earlier['chat']}
same = [item['id'] for item in chat if item['text'].strip().lower() in seen]
if len(same) > 5:
    sys.exit(f'STOP: {len(same)} questions repeat the earlier set. Ask Gemini for new ones in a new chat.')
out.write_text(json.dumps({'chat': chat, 'documents': earlier['documents']}, ensure_ascii=False, indent=1), encoding='utf-8')
load(out)
print('QUESTIONS OK, repeated from the earlier set:', len(same))
