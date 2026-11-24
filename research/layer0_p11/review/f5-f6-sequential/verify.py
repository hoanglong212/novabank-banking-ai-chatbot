"""Verify the requested F5/F6 gate from recorded synthetic runs and frozen outcomes."""
import csv
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

REPO=Path(__file__).resolve().parents[4]
HERE=Path(__file__).parent
ROOT=Path(sys.argv[1]).resolve()
BASE='361d547b410d1d6fe396372e6a8da3997def28de'


def outcomes(label):
    folder=ROOT/label
    exit_code=json.loads((folder/'exit.json').read_bytes())['exit']
    phases=defaultdict(dict)
    for line in (folder/'nodes.jsonl').read_bytes().splitlines():
        r=json.loads(line)
        assert r['phase'] not in phases[r['node']],(label,r['node'],'duplicate')
        phases[r['node']][r['phase']]=r
    states={}
    for node,events in phases.items():
        assert 'setup' in events and 'teardown' in events,(label,node,'incomplete')
        if any(r['outcome']=='failed' for phase,r in events.items() if phase!='call'):
            states[node]='ERROR'
        else:
            r=events.get('call',events['setup'])
            states[node]={'passed':'XPASS' if r['wasxfail'] else 'PASS','failed':'FAIL','skipped':'XFAIL' if r['wasxfail'] else 'SKIP'}[r['outcome']]
    lines=(folder/'pytest.log').read_text(encoding='utf8',errors='replace').splitlines()
    terminal=next(line for line in reversed(lines) if re.search(r' in \d+\.\d+s',line))
    keys={'passed':'PASS','failed':'FAIL','errors':'ERROR','error':'ERROR','skipped':'SKIP','xfailed':'XFAIL','xpassed':'XPASS'}
    counts={keys[k]:int(n) for n,k in re.findall(r'(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b',terminal)}
    assert counts==dict(Counter(states.values())),(label,'summary mismatch')
    assert exit_code==int(bool(counts.get('FAIL') or counts.get('ERROR')))
    return states,dict(counts=counts,exit=exit_code,terminal=terminal,command=json.loads((folder/'command.json').read_bytes()))


def write_csv(name,rows):
    with (HERE/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


raw=subprocess.check_output(['git','show','2393c6c:research/layer0_p11/review/full-backend-outcomes.csv'],cwd=REPO)
assert sha256(raw).hexdigest()=='ae513883a9b88fa15a1684da4c6f21dcc5edf0c9cac4e068573881bec2c02641'
reference={(r['mode'],r['pytest_id_sha256']):r['outcome_at_361d547b'] for r in csv.DictReader(io.StringIO(raw.decode()))}
pairs=[];regressions=[];changed=[];full={};nonpassing=[]
for mode in ('off','enforce'):
    states,detail=outcomes('full-'+mode)
    full[mode]=detail
    for node,result in states.items():
        hashed=sha256(node.encode()).hexdigest();old=reference[mode,hashed]
        pairs.append(dict(mode=mode,pytest_id_sha256=hashed,freeze=old,candidate=result))
        if result!=old:changed.append(dict(mode=mode,test=node,freeze=old,candidate=result))
        if old=='PASS' and result!='PASS':regressions.append(dict(mode=mode,test=node,freeze=old,candidate=result))
        if result!='PASS':nonpassing.append(dict(mode=mode,test=node,outcome=result))
    full[mode]['reservation']=states['tests/test_document_review.py::test_concurrent_document_reservations_never_exceed_owner_limit']
    full[mode]['d9']=states['tests/test_layer_verification.py::test_L0a_card_number_is_redacted_and_never_stored']
    full[mode]['detector_excerpt_privacy']={node:result for node,result in states.items() if '::test_refusal_sinks_do_not_trust_detector_excerpts[' in node}
assert {(r['mode'],r['pytest_id_sha256']) for r in pairs}==set(reference)
write_csv('full-backend-pairs.csv',sorted(pairs,key=lambda r:(r['mode'],r['pytest_id_sha256'])))
write_csv('full-backend-nonpassing.csv',sorted(nonpassing,key=lambda r:(r['mode'],r['test'])))
historical,hdetail=outcomes('historical');fixes,fdetail=outcomes('fixes');d7,d7detail=outcomes('d7');f4,f4detail=outcomes('f4')
inventory=list(csv.DictReader((REPO/'research/layer0_p11_overnight/handoff_packets/reviewer/original-failures.csv').open(encoding='utf8')))
assert len(inventory)==len(historical)==72
write_csv('historical-off.csv',[dict(pytest_id=r['pytest_id'],outcome=historical[r['pytest_id'].replace(chr(92),'/').removeprefix('backend/')]) for r in inventory])
deny={}
for label in ('fixes','historical','full-off','full-enforce','f4'):
    counts=dict(fixtures=0,denials=0,missing=0,non_database_sentinels=[])
    for p in (ROOT/label/'fixtures').glob('*/*.sqlite3'):
        with p.open('rb') as raw_fixture:header=raw_fixture.read(16)
        if header != b'SQLite format 3\0':
            # Frozen test_realistic_seed.py deliberately creates this literal sentinel
            # to prove the seed refuses to overwrite an existing path. It is not a DB.
            assert p.parent.name=='test_seed_never_overwrites_exi0' and p.name=='existing.sqlite3'
            assert p.read_bytes()==b'preserve original database'
            counts['non_database_sentinels'].append(dict(path=str(p.relative_to(ROOT)),sha256=sha256(p.read_bytes()).hexdigest(),reason='Frozen seed no-overwrite test sentinel; not a database'))
            continue
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='security_events'").fetchone():continue
            n,m=conn.execute("SELECT count(*),count(*) FILTER(WHERE rule_id IS NULL OR trim(rule_id)='') FROM security_events WHERE event='policy_decision' AND decision='DENY'").fetchone()
        counts['fixtures']+=1;counts['denials']+=n;counts['missing']+=m
    deny[label]=counts
sweep=json.loads((HERE/'d4a-after.json').read_bytes())
# Independently inspect the actual worker field; never treat an absent field as zero approvals.
missing_approvals=sum(len(r['approvals_created']) for r in sweep['rows'] if r['target_kind']=='missing')
assert len(sweep['rows'])==len({r['id'] for r in sweep['rows']})==1856
assert all(cell['calls']==232 for cell in sweep['cells'].values())
assert all(r['decision']!='DENY' or r['rule_id'] for r in sweep['rows'])
product_commit='7fb98d247630588468fbde5f3ba7588e22d1aa26'
assert sweep['provenance']['product_commit']==product_commit
assert sweep['provenance']['strict_blob_files']==420
assert subprocess.check_output(['git','rev-parse',product_commit+':backend'],cwd=REPO,text=True).strip()==sweep['provenance']['backend_tree']
proof=json.loads((HERE/'counter-proof.json').read_bytes())
assert sha256(subprocess.check_output(['git','show',product_commit+':'+proof['path']],cwd=REPO)).hexdigest()==proof['candidate_file_sha256']
receipt=json.loads((HERE/'f4-receipt.json').read_bytes())
assert receipt['enforce_unchanged'] and receipt['unpaid_proposed_both_modes'] and receipt['monotonic']
assert sha256((REPO/proof['path']).read_bytes()).hexdigest()==proof['candidate_file_sha256']
frozen_diff=subprocess.check_output(['git','diff','--name-only',BASE,'--','backend/tests'],cwd=REPO).decode().strip()
assert not frozen_diff
assert subprocess.check_output(['git','diff','--name-only','1e508c54b05773c1cdffeb49328165f8940b76f9','--','backend'],cwd=REPO).decode().strip()==proof['path']
for name,digest in sweep['provenance']['candidate_backend_sha256'].items():assert sha256((REPO/name).read_bytes()).hexdigest()==digest
conditions=dict(reservation=all(v['reservation']=='PASS' for v in full.values()),detector_excerpt_privacy=all(len(v['detector_excerpt_privacy'])==4 and set(v['detector_excerpt_privacy'].values())=={'PASS'} for v in full.values()),f4=f4detail['counts']=={'PASS':10},deny_rule_ids=all(c['missing']==0 for c in deny.values()),zero_new_pass_to_nonpass=not regressions,historical_72=hdetail['counts']=={'PASS':72},all_fix_tests=fdetail['counts']=={'PASS':72},d4a_all_cells=sweep['checks']['pass'] and all(c['pass'] for c in sweep['cells'].values()) and missing_approvals==0,counter_byte_identical=proof['byte_identical'],frozen_tests_unchanged=not frozen_diff,d7_expected=list(d7.values())==['FAIL'] and "assert 'bank-task-p1-v2' == 'bank-task-p1-v1'" in (ROOT/'d7/pytest.log').read_text(),d9_expected=all(v['d9']=='FAIL' for v in full.values()))
result=dict(gate='PASS' if all(conditions.values()) else 'FAIL',conditions=conditions,baseline=BASE,product_commit=product_commit,source_head=full['off']['command']['head'],candidate_file_sha256=proof['candidate_file_sha256'],full=full,compared_ids=len(pairs),changed=changed,pass_to_nonpass=regressions,historical=hdetail,fixes=fdetail,f4=f4detail,d7=d7detail,archive_provenance=sweep['provenance'],d4a=sweep['checks'],d4a_cells=sweep['cells'],d4a_missing_target_approvals=missing_approvals,deny_rule_id_sweep=deny,counter_combined_sha256=proof['combined_sha256'],reference_csv_sha256=sha256(raw).hexdigest(),review='Local self-review only; no independent post-fix evaluator review claimed.')
(HERE/'verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
print(json.dumps(result,indent=2))
raise SystemExit(0 if result['gate']=='PASS' else 1)
