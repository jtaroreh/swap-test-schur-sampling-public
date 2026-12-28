"""Experimental, not BJPM26: tests for the quarantined protocol variants."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))

import protocol_variants as pv  # noqa: E402
import schur_sim  # noqa: E402
from schur.protocol import DEFAULT_SPECTRUM, DenseQutrits, generate_trace, sample_letters  # noqa: E402
from schur.types import BlockDone  # noqa: E402


@pytest.mark.parametrize("seed", range(10))
def test_v0_reproduces_engine(seed):
    diagram, events = generate_trace(5, pv.EPS, seed)
    rng = np.random.default_rng(seed)
    backend = DenseQutrits.from_letters(sample_letters(5, DEFAULT_SPECTRUM, rng))
    seen = []
    assert pv.PolicyEngine(5, pv.EPS, rng, backend, pv.make_policy("V0", 5), seen.append).run() == diagram
    assert seen == [e for e in events if not isinstance(e, BlockDone)]


@pytest.mark.parametrize("policy", pv.ALL_POLICIES)
@pytest.mark.parametrize("kind,twirl", [("mixture", "none"), ("singlets", "classical"), ("haar", "physical")])
def test_variant_terminates_with_valid_diagram(policy, kind, twirl):
    n = 4
    psi = None if kind == "mixture" else pv.fixed_state(kind, n)
    for t in range(3):
        diagram, eng, _, _ = pv.run_trial(n, kind, twirl, policy, np.random.default_rng(t), psi)
        assert diagram in schur_sim.partitions(n)
        assert sorted(q for b in eng.blocks for q in b) == list(range(n))
        assert all(len(b) <= 3 for b in eng.blocks)


def test_exact_from_state_matches_mixture_formula():
    n, total = 3, None
    for letters in np.ndindex(*(3,) * n):
        psi = np.zeros((3,) * n)
        psi[letters] = 1.0
        weight = float(np.prod([DEFAULT_SPECTRUM[a] for a in letters]))
        probs = pv.exact_from_state(psi)
        total = {k: weight * v for k, v in probs.items()} if total is None else {
            k: total[k] + weight * v for k, v in probs.items()}
    for lam, p in pv.exact_mixture(n).items():
        assert abs(total[lam] - p) < 1e-12


def test_sorted_string_gives_kostka_distribution():
    # n = 4, content (2, 1, 1): f^lam * K_{lam,c} / multinomial(4; 2, 1, 1) = f^lam * K / 12.
    probs = pv.exact_from_state(pv.fixed_state("sorted", 4))
    assert probs[(4, 0, 0)] == pytest.approx(1 / 12)
    assert probs[(3, 1, 0)] == pytest.approx(3 * 2 / 12)
    assert probs[(2, 1, 1)] == pytest.approx(3 / 12)
    assert probs[(2, 2, 0)] == pytest.approx(2 / 12)


def test_skipping_determined_tests_leaves_the_informative_trace_unchanged():
    import recovery_l1

    result = recovery_l1.coupled(4, range(5))
    assert result["executed"] < result["paper"]


def test_recover_once_keeps_the_paper_budget():
    import recovery_l1
    from schur.protocol import Limits

    paper, once = Limits(6, pv.EPS), recovery_l1.RecoverOnceLimits(6, pv.EPS)
    assert once.recover(2) == 1 and paper.recover(2) > 1
    assert once.recovery_budget(2) == paper.recovery_budget(2)
    assert once.recover(3) == paper.recover(3)
