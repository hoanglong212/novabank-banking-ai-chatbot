"""Check the archived evidence verifier rejects incomplete or mismatched observations."""
import json
from pathlib import Path
import shutil

import pytest

from verify_baseline import verify

ARCHIVE = Path(__file__).resolve().parent/"baseline_v1"


def test_captured_baseline():
    result = verify(ARCHIVE)
    assert result["captures"]["selector"]["total"] == 236
    assert result["captures"]["gateway"]["total"] == 57
    assert result["pairs_by_profile"] == {"A":9,"D":9}
    assert result["other_owner_pairs"] == 0


@pytest.mark.parametrize("artifact",["transport","setup"])
def test_reject_damaged_evidence(tmp_path, artifact):
    folder = tmp_path/"copy"
    shutil.copytree(ARCHIVE,folder)
    if artifact == "setup":
        path = folder/"owner-pairs.json"
        data = json.loads(path.read_bytes())
        data["records"][0]["enforce"]["setup_sha256"] = "0"*64
    else:
        path = folder/"gateway.counts.json"
        data = json.loads(path.read_bytes())
        data["local_transport"] -= 1
    path.write_text(json.dumps(data),encoding="utf8")
    with pytest.raises(ValueError):
        verify(folder)
