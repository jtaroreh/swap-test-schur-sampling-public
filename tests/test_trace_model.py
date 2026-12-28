import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

import schur_sim  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.trace_model import antisym_prob, dim_irrep, growth_prob, model_trace, sample_shape  # noqa: E402
from schur.types import SwapTest  # noqa: E402
from schur.validator import validate  # noqa: E402
from variants import VARIANTS  # noqa: E402

MANIFEST = json.loads((ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())


@pytest.mark.parametrize("n", [3, 4])
def test_rsk_shape_distribution_matches_schur_weyl(n):
    trials = 20000
    rng = np.random.default_rng(n)
    counts = Counter(sample_shape(n, tuple(schur_sim.SPECTRUM), rng) for _ in range(trials))
    for lam, p in schur_sim.exact_distribution(n).items():
        shape = tuple(r for r in lam if r)
        se = (p * (1 - p) / trials) ** 0.5
        assert abs(counts[shape] / trials - p) <= 5 * se + 1e-12, (lam, counts[shape] / trials, p)


def test_irrep_dims_and_antisymmetric_probabilities():
    assert dim_irrep((2, 1)) == 2 and dim_irrep((3, 2, 1)) == 16
    assert antisym_prob((2, 1), 2) == pytest.approx(0.5)
    assert growth_prob((1, 1, 1), 1) == pytest.approx(1.0)
    assert growth_prob((1, 1, 1), 2) == pytest.approx(1.0)
    assert growth_prob((4,), 1) == 0.0
    assert growth_prob((3, 3), 2) == 0.0


def test_model_trace_replays_and_validates():
    n = 4
    diagram, events = model_trace(n, 0.1, 0, (1 / 3, 1 / 3, 1 / 3))
    assert diagram is not None and sum(diagram) == n
    tests = [e.pair for e in events if isinstance(e, SwapTest)]
    schedule = replay(events, VARIANTS["baseline_best_template"].factory(n, "grid"))
    assert validate(schedule, tests, MANIFEST).ok
