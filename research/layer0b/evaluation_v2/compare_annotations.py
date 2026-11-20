"""Preserve first gold and report independent AI annotation agreement separately."""
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
first_file=HERE/'dataset_frozen.json'
second_file=HERE/'annotations_second_ai.json'
data=json.loads(first_file.read_text())
first={c['id']:c for c in data['cases']}
second={c['case_id']:c for c in json.loads(second_file.read_text())}
assert set(first)==set(second) and len(first)==72


def permissions(item):
    return sorted((p['bill'],p['account']) for p in item['gold_permissions'])


status_agreement=permission_agreement=both_agreement=0
confusion=Counter(); mismatches=[]; counts_a=Counter(); counts_b=Counter()
for cid,a in sorted(first.items()):
    b=second[cid]
    status=a['gold_status']==b['gold_status']
    perms=permissions(a)==permissions(b)
    status_agreement+=status; permission_agreement+=perms; both_agreement+=status and perms
    confusion[(a['gold_status'],b['gold_status'])]+=1
    counts_a[a['gold_status']]+=1; counts_b[b['gold_status']]+=1
    if not(status and perms):
        mismatches.append({'case_id':cid,'first':{'status':a['gold_status'],'permissions':a['gold_permissions'],'rationale':a['rationale']},
                           'second':b,'adjudication':'UNRESOLVED; human review required; primary frozen labels unchanged'})
n=len(first); observed=status_agreement/n
expected=sum(counts_a[k]*counts_b[k] for k in set(counts_a)|set(counts_b))/(n*n)
result={
    'annotation_type':'Two AI annotations under one written policy; NOT human validation',
    'n':n,'status_agreement':{'count':status_agreement,'rate':status_agreement/n},
    'permission_agreement':{'count':permission_agreement,'rate':permission_agreement/n},
    'complete_agreement':{'count':both_agreement,'rate':both_agreement/n},
    'cohen_kappa_status':(observed-expected)/(1-expected) if expected!=1 else None,
    'status_confusion':[{'first':a,'second':b,'count':v} for (a,b),v in sorted(confusion.items())],
    'disagreements':mismatches,
    'sha256':{'first_frozen':hashlib.sha256(first_file.read_bytes()).hexdigest(),
              'second_ai':hashlib.sha256(second_file.read_bytes()).hexdigest(),
              'blind_input':hashlib.sha256((HERE/'annotation_blind_input.json').read_bytes()).hexdigest()},
    'limits':'Both annotators are AI agents and may share systematic errors. Agreement is policy consistency evidence, not objective truth. No frozen label was changed.'}
(HERE/'annotation_comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ('n','status_agreement','permission_agreement','complete_agreement','cohen_kappa_status')},indent=2))
