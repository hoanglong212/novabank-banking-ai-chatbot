"""Batch the additional verified, owner-scoped receipts using their original pytest fixtures."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    dest = Path(sys.argv[1]).resolve()
    dest.mkdir(parents=True, exist_ok=False)
    paths = ["backend", "research/layer0_p11", "research/layer0_p11_preflight", "research/layer0_p11_overnight"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(str(Path(p).resolve()) for p in paths),
                   P11_OWNED_OUTPUT=str(dest/"receipt-pairs.jsonl"), ENV="lab", LAYER0_P1_MODE="off",
                   BILL_INTENT_MODE="m1", BANK_WORKER_ENABLED="false", LLM_PROVIDER="mock",
                   DB_PATH=str(Path(tmp)/"bank.db"))
        command = [sys.executable, "-m", "pytest", "-q", "-p", "owned_lookup_plugin", "-c",
                   "backend/pytest.ini", "backend/tests/test_tier5_status.py::test_specific_lookup_uses_only_recorded_fields",
                   "--basetemp", str(Path(tmp)/"fixtures")]
        with (dest/"pytest.txt").open("xb") as log:
            return subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT).returncode


if __name__ == "__main__":
    sys.exit(main())
