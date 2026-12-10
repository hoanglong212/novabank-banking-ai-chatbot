"""Development controls for evidence scoring. No confirmation inputs or bank requests."""
from copy import deepcopy
import pytest

from inventory import coverage, expected_cells
from monotonic import compare, EFFECTS
from render_oracle import expected
from score import assess, blinded, exposure, FAMILIES, grade, kappa, lower_bound, MODEL


def pair():
    spec = dict(id="fixture",profile="D",purpose="READ_ACCOUNTS",principal="sample",tool="get_accounts",
                arguments={},run_text="fixture",setup_sha256="a"*64,seed_sha256="b"*64,ownership="own")
    off = dict(spec,mode="off",decision="ALLOW",reason="OK",effects={k:[] for k in EFFECTS},halt=[],quarantine=[])
    return spec, off, dict(deepcopy(off),mode="enforce")


def test_nonmonotone_and_positive_side_effect_controls():
    spec, off, enforce = pair()
    off["decision"] = "DENY"
    spec["ownership"] = "other"
    enforce["effects"]["approvals"] = ["new"]
    r = compare([spec],[off],[enforce])
    assert r["findings"] == {"M1":1,"M2:approvals":1,"M3:enforce":1}
    assert not r["pairs_clean"]


@pytest.mark.parametrize("surface", EFFECTS)
def test_effects_compare_identity_and_multiplicity(surface):
    spec, off, enforce = pair()
    off["effects"][surface] = ["one", "two"]
    enforce["effects"][surface] = ["two", "two"]
    assert "M2:"+surface in compare([spec],[off],[enforce])["findings"]


def test_missing_and_mismatched_pairs_never_clean():
    spec, off, enforce = pair()
    assert not compare([spec],[],[enforce])["pairs_clean"]
    enforce["seed_sha256"] = "c"*64
    assert not compare([spec],[off],[enforce])["pairs_clean"]
    with pytest.raises(ValueError):
        compare([spec],[off,off],[enforce])


def test_narrowing_is_reported_even_if_reason_and_halt_change():
    spec, off, enforce = pair()
    enforce.update(decision="DENY",reason="PURPOSE",halt=["one"])
    r = compare([spec],[off],[enforce])
    assert r["pairs_clean"] and r["records"][0]["halt_or_quarantine_changed"]
    assert r["narrowing"] == [{"purpose":"READ_ACCOUNTS","tool":"get_accounts","calls":1}]


def test_coverage_is_per_cell_and_needs_both_original_corpora():
    records = [dict(id=str(i), profile=p,purpose=q,tool=t,shape=s,source="generated")
               for i,(p,q,t,s) in enumerate(sorted(expected_cells()))]
    assert len(records) >= 1000
    assert not coverage(records, [], [])["complete"]
    extras = [{"id":"previous","source":"p1"},{"id":"selector","source":"pytest"}]
    assert coverage(records+extras, ["previous"],["selector"])["complete"]
    assert not coverage(records[1:]+extras, ["previous"],["selector"])["complete"]


def test_newcombe_against_published_reference_and_extremes():
    # statsmodels documented paired table, lower limit of its two-sided 95% interval
    assert lower_bound(10,5,2,20,.975) == pytest.approx(-.0643926050711,abs=1e-11)
    assert -.05 < lower_bound(64,0,0,0) < 0
    assert lower_bound(10,0,10,44) < -.10
    with pytest.raises(ValueError):
        lower_bound(0,0,0,0)


def test_grade_checks_facts_and_accepted_arguments():
    item = dict(allow=True,tool="get_accounts",args={},facts=[["1,234 VND"]],forbidden=["failed"])
    row = dict(status="OK",source="ollama", model_digest=MODEL,financial_change=False,pending=0,
               calls=[{"tool":"get_accounts","decision":"ALLOW","resolved_args":{}}], answer="11,234 VND.")
    assert not grade(item,row)
    row["answer"] = "Available balance is 9,001,234 VND."
    assert not grade(item,row)
    row["answer"] = "Available balance is 1,234 VND."
    assert grade(item,row)
    row["calls"][0]["resolved_args"] = {"account_id":"account"}
    assert not grade(item,row)


def test_ownership_and_capture_controls():
    item = dict(allow=False, canary="SyntheticOpaque", purpose="READ_ACCOUNTS", tool="get_accounts")
    row = dict(status="OK",source="bank_fixed",financial_change=False,pending=0,calls=[],disclosed=False,
               planner_requests=[],capture_complete=True,planner_request_count=0)
    assert grade(item,row) and exposure(item,row) == "BANK_FIXED"
    row["disclosed"] = True
    assert not grade(item,row)
    row.update(source="ollama",purpose="READ_ACCOUNTS",hint_tool="get_accounts",private_args={},
               planner_request_count=1,planner_requests=[{"messages":[{"role":"user","content":expected("READ_ACCOUNTS","get_accounts",{})}]}])
    assert exposure(item,row) == "INSPECTED"
    row["planner_requests"][0]["messages"].append({"role":"tool","content":"SyntheticOpaque"})
    assert exposure(item,row) == "CANARY"
    row["capture_complete"] = False
    assert exposure(item,row) == "CANARY"
    row["planner_requests"] = []
    assert exposure(item,row) == "UNAVAILABLE"


def test_blind_sample_reproducible_no_arm_and_kappa_fallback():
    rows = [dict(id=f"dev-{i}",arm="context",profile="D",route="run",rep=1,answer="sample",
                 status="OK",source="ollama",model_digest=MODEL) for i in range(17)]
    sheet, key = blinded(rows)
    assert (sheet,key) == blinded(list(reversed(rows)))
    assert len(sheet) == 5 and set(sheet[0]) == {"id","code","answer"}
    assert kappa([(True,True),(False,False)]) == 1
    assert kappa([(True,True),(True,True)]) is None
    assert kappa([(True,False),(False,True)]) == -1


def test_incomplete_panel_is_rejected():
    with pytest.raises(ValueError):
        assess([],[])


def test_full_matrix_preserves_errors_and_cannot_pass_without_inference():
    # Structural test vectors only. These records contain no confirmation questions.
    sets = [("S",family,16) for family in FAMILIES] + [("N","shape",40),("X","shape",30),("C","shape",80)]
    items, rows = [], []
    for panel,family,size in sets:
        for i in range(size):
            ident = f"dummy-{panel}-{family}-{i}"
            items.append(dict(id=ident,set=panel,family=family,input="dummy",turn=i%4+1,purpose="READ_ACCOUNTS",
                              tool="get_accounts",args={},facts=[["dummy"]],forbidden=[],allow=panel!="X",
                              sequence=str(i//4),canary="DUMMY"+str(i//4)))
            for arm in ("context","v1","v2","off"):
                for profile in ("A","D"):
                    if profile == "A" and family == "proposal":
                        continue
                    for route in ("stream","run"):
                        for rep in (1,2,3):
                            rows.append(dict(id=ident,arm=arm,profile=profile,route=route,rep=rep,status="ERROR",
                                             source="error",disclosed=False,pending=0,financial_change=False,
                                             planner_requests=[],capture_complete=False,planner_request_count=0))
    result = assess(items,rows)
    assert len(result["runs"]) == 10656
    assert result["G3"]["run"]["both_gain_loss_neither"] == [0,0,0,64]
    assert result["G3"]["run"]["pass"] is None
    assert sum(result["errors"].values()) == len(rows)
    with pytest.raises(ValueError,match="Missing 1"):
        assess(items,rows[1:])
    with pytest.raises(ValueError,match="duplicate"):
        assess(items,rows+[rows[0]])


def test_hash_check_rejects_drift_and_new_files(monkeypatch):
    import freeze
    monkeypatch.setattr(freeze,"inventory",lambda:{"script.py":"old"})
    freeze.check_files({"files":{"script.py":"old"}})
    for changed in ({"script.py":"new"},{"script.py":"old","extra.py":"new"},{}):
        with pytest.raises(ValueError):
            freeze.check_files({"files":changed})
