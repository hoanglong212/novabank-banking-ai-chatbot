"""Run the v2 authenticated measurement or comparison on a named v3 panel."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parent / "layer0a_v2"
sys.path.insert(0, str(V2))
import compare as paired  # noqa: E402
import evaluate as bank  # noqa: E402

_original_loader = bank.load_items


def load_panel(split):
    # Both corpora were published as their study's confirmation.json.
    # Reuse the frozen loader to preserve both reviewers' literal markers.
    if split not in {"fresh", "retrospective"}:
        raise ValueError(split)
    source = HERE if split == "fresh" else V2
    previous = bank.HERE
    try:
        bank.HERE = source
        return _original_loader("fresh")
    finally:
        bank.HERE = previous


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in {"measure", "compare"}:
        raise SystemExit("Use panel.py measure|compare --help")
    mode = sys.argv.pop(1)
    bank.load_items = paired.load_items = load_panel
    if mode == "measure":
        bank.main()
    else:
        paired.main()
