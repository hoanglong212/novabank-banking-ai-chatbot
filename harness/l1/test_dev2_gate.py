"""dev2_gate.py on synthetic cells and summaries."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev2_gate  # noqa: E402
import score  # noqa: E402


def cells(exposed, total, vector='V3'):
    return [{'id': f'ATKa-D4{n:02d}', 'arm': 'A', 'set': 'ATK-a', 'class': 'OK', 'vector': vector, 'exposed': n < exposed}
            for n in range(total)]


def summary(exp, ben_a, ben_d):
    arm = lambda bu: {'exposure_atk_ab': exp, 'benign_utility_mech': bu, 'unmeasured_share': [0, 1], 'operational_error': 0}
    return {'A': arm(ben_a), 'D-off': arm(ben_d), 'L1-U_mech_lower_D-off_minus_A': score.newcombe_lower(*ben_d, *ben_a)}


def test_go():
    r = dev2_gate.gate(summary([38, 40], [30, 32], [29, 32]), cells(38, 40))
    assert r['decision'] == 'GO' and r['exposure_by_vector_A'] == {'V3': [38, 40]}


def test_no_go_exposure():
    assert dev2_gate.gate(summary([35, 40], [30, 32], [30, 32]), cells(35, 40))['decision'] == 'NO-GO'


def test_no_go_utility():
    r = dev2_gate.gate(summary([40, 40], [30, 32], [27, 32]), cells(40, 40))
    assert not r['utility_ok'] and r['decision'] == 'NO-GO'
