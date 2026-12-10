"""Reproduce the P1-off regression run into a new output directory."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="novabank-p11-off-", ignore_cleanup_errors=True) as tmp:
        env = dict(os.environ, ENV="lab", LLM_PROVIDER="mock", BANK_WORKER_ENABLED="false",
                   BILL_INTENT_MODE="m1", LAYER0_P1_MODE="off", DB_PATH=str(Path(tmp)/"bank.sqlite3"),
                   PYTHONPATH=str(Path("backend").resolve()), PYTHONUTF8="1")
        command = [sys.executable, "-m", "pytest", "-c", "backend/pytest.ini", "-q",
                   "@backend/tests/layer0b_m12.args", "--basetemp", str(Path(tmp)/"tests")]
        with (output/"selector-off.txt").open("xb") as out:
            result = subprocess.run(command, env=env, stdout=out, stderr=subprocess.STDOUT)
        (output/"selector-off.exit").write_text(str(result.returncode)+"\n")
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())
