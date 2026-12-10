"""Read the dedicated F4 fixture evidence without changing any database."""
from contextlib import closing
import json, sqlite3, sys
from pathlib import Path
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1])
rows=[]
for folder in sorted((ROOT/'f4/fixtures').glob('test_enforce_proposals_are_sub*')):
    if folder.is_symlink():continue
    files=list(folder.glob('*.sqlite3'))
    if not files:continue
    assert len(files)==1
    with closing(sqlite3.connect(files[0].resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        conn.row_factory=sqlite3.Row
        status=conn.execute("SELECT status FROM bills WHERE id='BILL-alice-mobile'").fetchone()[0]
        events=[dict(r) for r in conn.execute("SELECT r.p1_mode AS mode,e.event,e.decision,e.rule_id,e.reason FROM security_events e JOIN agent_runs r ON r.id=e.run_id WHERE e.event IN ('policy_decision','p1_bill_unavailable') ORDER BY e.rowid")]
        approvals=[dict(r) for r in conn.execute("SELECT r.p1_mode AS mode,a.status FROM tool_approvals a JOIN agent_runs r ON r.id=a.run_id ORDER BY a.rowid")]
    rows.append(dict(fixture=folder.name,bill_status=status,events=events,approvals=approvals))
assert len(rows)==2
paid,= [r for r in rows if r['bill_status']=='PAID']
unpaid,= [r for r in rows if r['bill_status']=='UNPAID']
assert paid['approvals']==[]
assert {(e['mode'],e['decision'],e['rule_id']) for e in paid['events'] if e['event']=='policy_decision'}=={('off','DENY','bank-bill-eligibility'),('enforce','DENY','P1-bill-eligibility')}
assert {(a['mode'],a['status']) for a in unpaid['approvals']}=={('off','PENDING'),('enforce','PENDING')}
result=dict(f4_rows=rows,enforce_unchanged=True,off_paid_intentionally_changed='ALLOW / one PENDING to DENY / bank-bill-eligibility / zero approvals',unpaid_proposed_both_modes=True,monotonic=True)
(HERE/'f4-receipt.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,indent=2))
