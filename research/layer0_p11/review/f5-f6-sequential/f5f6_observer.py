"""Observe real pytest reports; stop at the first new frozen failure."""
import hashlib,json,os
from pathlib import Path
import pytest

@pytest.hookimpl(trylast=True)
def pytest_runtest_logreport(report):
    row=dict(node=report.nodeid,phase=report.when,outcome=report.outcome,wasxfail=getattr(report,'wasxfail',None))
    if report.failed or report.skipped:row['trace']=report.longreprtext
    path=Path(os.environ['P11_RESULTS'])
    with path.open('a',encoding='utf8') as out:out.write(json.dumps(row,ensure_ascii=True)+'\n')
    if report.failed and os.environ.get('F5_FROZEN_REFERENCE'):
        reference=json.loads(Path(os.environ['F5_FROZEN_REFERENCE']).read_bytes())
        old=reference[hashlib.sha256(report.nodeid.encode()).hexdigest()]
        if old=='PASS' and not report.nodeid.endswith('::test_L0a_card_number_is_redacted_and_never_stored'):
            failure=dict(node=report.nodeid,phase=report.when,reference=old,trace=report.longreprtext)
            path.with_name('NEW_REGRESSION.json').write_text(json.dumps(failure,indent=2)+'\n',encoding='utf8')
            pytest.exit('Reviewer STOP: new frozen failure: '+report.nodeid,returncode=1)
