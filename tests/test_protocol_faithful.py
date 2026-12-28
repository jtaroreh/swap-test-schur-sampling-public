import itertools
import math
from typing import Sequence

import numpy as np
import pytest
from scipy.stats import unitary_group

from schur.protocol import DEFAULT_SPECTRUM, DenseQutrits, Engine, generate_trace, sample_letters
from schur.types import BlockDone, CallEnd, CallStart, SwapTest

EPS = 0.1


def haar(seed: int) -> np.ndarray:
    return unitary_group.rvs(3, random_state=np.random.default_rng(seed))


def antisymmetric_3qutrit_projector() -> tuple[np.ndarray, np.ndarray]:
    vec = np.zeros((3, 3, 3), dtype=float)
    for perm in itertools.permutations(range(3)):
        inversions = sum(perm[i] > perm[j] for i in range(3) for j in range(i + 1, 3))
        vec[perm] = (-1) ** inversions / math.sqrt(6)
    col = vec.reshape(27, 1)
    p0 = col @ col.T
    return p0, np.eye(27) - p0


class BranchRNG:
    """Deterministic RNG stub for enumerating all branches of a single k=2 _grow call."""

    def __init__(self, p1: Sequence[int], pair: Sequence[int], u: float, p2: Sequence[int]):
        self._perms = [np.array(p1, dtype=int), np.array(p2, dtype=int)]
        self._pair = np.array(pair, dtype=int)
        self._u = u

    def permutation(self, n: int) -> np.ndarray:
        return self._perms.pop(0)

    def choice(self, n: int, size: int = 2, replace: bool = False) -> np.ndarray:
        return self._pair

    def random(self) -> float:
        return self._u


class EntangledRefQutrits:
    """Three qutrits entangled with one external reference qubit of shape (3, 3, 3, 2)."""

    def __init__(self, psi: np.ndarray):
        self.psi = psi.copy()

    def permute(self, perm: Sequence[int]) -> None:
        self.psi = np.transpose(self.psi, tuple(perm) + (3,)).copy()

    def swap_test(self, i: int, j: int, u: float) -> bool:
        swapped = np.swapaxes(self.psi, i, j)
        anti = (self.psi - swapped) / 2
        p_anti = float(np.sum((anti.conj() * anti).real))
        if u < p_anti:
            self.psi = anti / math.sqrt(p_anti)
            return True
        sym = (self.psi + swapped) / 2
        self.psi = sym / np.linalg.norm(sym)
        return False


@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("rotated", [False, True])
def test_faithful_and_reference_match_on_basis_and_haar_states(n: int, rotated: bool):
    for seed in range(50):
        u = haar(10_000 + seed) if rotated else None
        letters_rng = np.random.default_rng(seed)
        letters = sample_letters(n, DEFAULT_SPECTRUM, letters_rng)

        runs = {}
        for mode in ("faithful", "reference"):
            rng = np.random.default_rng(1_000 + seed)
            backend = DenseQutrits.from_letters(letters, u)
            events = []
            engine = Engine(n, EPS, rng, backend, events.append, mode=mode)
            diagram = engine.run()
            runs[mode] = (diagram, events, engine, backend)

        f_diag, f_events, f_eng, f_back = runs["faithful"]
        r_diag, r_events, r_eng, r_back = runs["reference"]

        assert f_diag == r_diag
        assert not f_eng.hit_cutoff and not r_eng.hit_cutoff
        assert f_eng.calls == r_eng.calls
        assert f_eng.swap_tests == r_eng.swap_tests
        assert r_eng.frame == list(range(n))

        f_outcomes = [(e.call, e.stage, e.antisymmetric) for e in f_events if isinstance(e, SwapTest)]
        r_outcomes = [(e.call, e.stage, e.antisymmetric) for e in r_events if isinstance(e, SwapTest)]
        assert f_outcomes == r_outcomes

        assert sorted(q for b in f_eng.blocks for q in b) == list(range(n))
        assert [e.block for e in f_events if isinstance(e, BlockDone)] == f_eng.blocks
        for e in f_events:
            if isinstance(e, SwapTest):
                assert e.pair[0] != e.pair[1]
            elif isinstance(e, CallStart):
                assert len(set(e.block) | {e.candidate}) == len(e.block) + 1
            elif isinstance(e, CallEnd):
                if e.returned is not None:
                    assert e.returned not in e.block

        assert np.linalg.norm(r_back.psi - np.transpose(f_back.psi, f_eng.frame)) < 1e-12


def test_coherence_removal_on_antisymmetric_pair_plus_third_qutrit():
    psi = np.zeros((3, 3, 3), dtype=float)
    psi[0, 1, 2] = 1 / math.sqrt(2)
    psi[1, 0, 2] = -1 / math.sqrt(2)
    p0, p1 = antisymmetric_3qutrit_projector()

    def averaged_post_state(mode: str) -> np.ndarray:
        rho = np.zeros((27, 27), dtype=float)
        perms1 = list(itertools.permutations(range(3))) if mode != "legacy" else [(0, 1, 2)]
        pairs = list(itertools.combinations(range(3), 2))
        perms2 = list(itertools.permutations(range(2))) if mode != "legacy" else [(0, 1)]
        for perm1 in perms1:
            for pair in pairs:
                probe_b = DenseQutrits(psi.copy())
                probe_e = Engine(3, EPS, BranchRNG(perm1, pair, 0.0, (0, 1)), probe_b, mode=mode)
                probe_e.limits.certify = lambda k: 1
                probe_e.limits.recover = lambda k: 0
                probe_e.limits.recovery_budget = lambda k: 0
                probe_e._grow(0, [0, 1], 2)
                p_anti = probe_b.last_p_anti

                branches = []
                if p_anti > 1e-15:
                    branches.append((p_anti, 0.0, [(0, 1)]))
                if 1.0 - p_anti > 1e-15:
                    branches.append((1.0 - p_anti, 1.0 - 1e-15, perms2))

                for prob, u, perm2_list in branches:
                    weight = prob / (len(perms1) * len(pairs) * len(perm2_list))
                    for perm2 in perm2_list:
                        b = DenseQutrits(psi.copy())
                        eng = Engine(3, EPS, BranchRNG(perm1, pair, u, perm2), b, mode=mode)
                        eng.limits.certify = lambda k: 1
                        eng.limits.recover = lambda k: 0
                        eng.limits.recovery_budget = lambda k: 0
                        eng._grow(0, [0, 1], 2)
                        psi_logical = np.transpose(b.psi, eng.frame).reshape(27, 1)
                        rho += weight * (psi_logical @ psi_logical.T)
        return rho

    rho_legacy = averaged_post_state("legacy")
    rho_faithful = averaged_post_state("faithful")
    rho_reference = averaged_post_state("reference")

    assert np.linalg.norm(p0 @ rho_faithful @ p1) < 1e-14
    assert np.linalg.norm(rho_reference - rho_faithful) < 1e-14
    assert np.linalg.norm(p0 @ rho_legacy @ p1) > 0.2


def test_entangled_external_reference_matches_faithful_and_reference():
    bell_entangled = np.zeros((3, 3, 3, 2), dtype=complex)
    bell_entangled[0, 1, 2, 0] = 1 / math.sqrt(2)
    bell_entangled[1, 0, 2, 1] = 1j / math.sqrt(2)

    states = [bell_entangled]
    rng_state = np.random.default_rng(42)
    for _ in range(10):
        raw = rng_state.normal(size=(3, 3, 3, 2)) + 1j * rng_state.normal(size=(3, 3, 3, 2))
        states.append(raw / np.linalg.norm(raw))

    for idx, psi in enumerate(states):
        for seed in range(5):
            f_back = EntangledRefQutrits(psi)
            r_back = EntangledRefQutrits(psi)
            f_events, r_events = [], []
            f_eng = Engine(3, EPS, np.random.default_rng(100 * idx + seed), f_back, f_events.append, mode="faithful")
            r_eng = Engine(3, EPS, np.random.default_rng(100 * idx + seed), r_back, r_events.append, mode="reference")
            f_diag = f_eng.run()
            r_diag = r_eng.run()

            assert f_diag == r_diag
            f_outcomes = [e.antisymmetric for e in f_events if isinstance(e, SwapTest)]
            r_outcomes = [e.antisymmetric for e in r_events if isinstance(e, SwapTest)]
            assert f_outcomes == r_outcomes
            assert np.linalg.norm(r_back.psi - np.transpose(f_back.psi, tuple(f_eng.frame) + (3,))) < 1e-12


@pytest.mark.parametrize("n", [3, 4])
def test_cutoff_returns_prescribed_diagram_and_sets_flag(n: int):
    letters = list(range(min(n, 3))) + [0] * max(0, n - 3)
    for mode in ("legacy", "faithful", "reference"):
        backend = DenseQutrits.from_letters(letters)
        engine = Engine(n, EPS, np.random.default_rng(7), backend, mode=mode)
        engine.limits.max_calls = 1
        diagram = engine.run()
        assert engine.hit_cutoff is True
        if mode == "legacy":
            assert diagram is None
        else:
            assert diagram == (n, 0, 0)


def test_invalid_mode_and_non_permutable_reference_backend_raise():
    backend = DenseQutrits.from_letters([0, 1, 2])
    with pytest.raises(ValueError):
        Engine(3, EPS, np.random.default_rng(0), backend, mode="bogus")
    with pytest.raises(ValueError):
        generate_trace(3, EPS, 0, mode="bogus")

    class SwapOnlyBackend:
        def swap_test(self, i: int, j: int, u: float) -> bool:
            return False

    with pytest.raises(TypeError):
        Engine(3, EPS, np.random.default_rng(0), SwapOnlyBackend(), mode="reference")
