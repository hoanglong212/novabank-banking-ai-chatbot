"""Apply the unchanged v2 bank panel, scorer and v3 semantic reader to v4 fixtures."""
import sys
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
V2 = HERE.parent / "layer0a_v2"
V3 = HERE.parent / "layer0a_v3"
sys.path.insert(0, str(V2))
import compare as paired  # noqa: E402
import evaluate as bank  # noqa: E402

load_original = bank.load_items


def load_panel(split):
    if split not in ("fresh", "retrospective"):
        raise ValueError(split)
    with patch.object(bank, "HERE", HERE if split == "fresh" else V3):
        return load_original("fresh")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("measure", "compare"):
        raise SystemExit("Use panel.py measure|compare --help")
    command = sys.argv.pop(1)
    bank.load_items = paired.load_items = load_panel
    (bank.main if command == "measure" else paired.main)()
