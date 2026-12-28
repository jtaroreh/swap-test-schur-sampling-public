"""Property and negative tests for certified symmetry tracking and relabel soundness."""
import json
from pathlib import Path

import numpy as np
import pytest

from schur.protocol import generate_trace
from schur.router import tested_pairs as pairs_of
from schur.router_dynamic import LeaveInPlace
from schur.swap_test import BEST
from schur.types import Macro, Tag
from schur.validator import validate

MANIFEST = json.loads(
    (Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text()
)
TOL = 1e-14


class CertifiedSymmetries:
    """State machine tracking F_t, the set of certified transposition pairs."""

    def __init__(self) -> None:
        self.fresh: set[tuple[int, int]] = set()

    @staticmethod
    def _pair(i: int, j: int) -> tuple[int, int]:
        return (i, j) if i < j else (j, i)

    def is_certified(self, i: int, j: int) -> bool:
        return self._pair(i, j) in self.fresh

    def swap_test(self, i: int, j: int) -> None:
        if i == j:
            raise ValueError(f"swap_test requires distinct qutrits, got {i}")
        self.fresh = {p for p in self.fresh if i not in p and j not in p} | {self._pair(i, j)}

    def invalidate(self, *qutrits: int) -> None:
        touched = set(qutrits)
        self.fresh = {p for p in self.fresh if not (touched & set(p))}

    def relabel(self, i: int, j: int) -> None:
        if not self.is_certified(i, j):
            raise ValueError(f"pair {(i, j)} is not certified")


def _random_entangled_density_matrix(n: int, rng: np.random.Generator, mixed: bool = False) -> np.ndarray:
    dims = (3,) * n + (2,)
    dim = int(np.prod(dims))
    terms = 2 if mixed else 1
    weights = rng.dirichlet(np.ones(terms)) if mixed else [1.0]
    rho = np.zeros((dim, dim), dtype=complex)
    for w in weights:
        raw = rng.normal(size=dims) + 1j * rng.normal(size=dims)
        psi = (raw / np.linalg.norm(raw)).reshape(dim)
        rho += w * np.outer(psi, psi.conj())
    return rho


def _random_qutrit_unitary(rng: np.random.Generator) -> np.ndarray:
    z = rng.normal(size=(3, 3)) + 1j * rng.normal(size=(3, 3))
    q, r = np.linalg.qr(z)
    diag = np.diag(r)
    return q * (diag / np.abs(diag))


def _relabel_dm(rho: np.ndarray, n: int, i: int, j: int) -> np.ndarray:
    dims = (3,) * n + (2,)
    t = rho.reshape(dims + dims)
    t = np.swapaxes(t, i, j)
    t = np.swapaxes(t, (n + 1) + i, (n + 1) + j)
    return t.reshape(rho.shape)


def _decode_dm(rho: np.ndarray, n: int, frame: list[int]) -> np.ndarray:
    dims = (3,) * n + (2,)
    ket_perm = [*frame, n]
    bra_perm = [n + 1 + q for q in frame] + [2 * n + 1]
    t = rho.reshape(dims + dims).transpose(ket_perm + bra_perm)
    return t.reshape(rho.shape)


def _project_swap_test(rho: np.ndarray, n: int, i: int, j: int, outcome: int) -> tuple[float, np.ndarray]:
    sign = 1.0 if outcome == 0 else -1.0
    dims = (3,) * n + (2,)
    t = rho.reshape(dims + dims)
    ket = 0.5 * (t + sign * np.swapaxes(t, i, j))
    both = 0.5 * (ket + sign * np.swapaxes(ket, (n + 1) + i, (n + 1) + j))
    unnorm = both.reshape(rho.shape)
    prob = float(np.real(np.trace(unnorm)))
    return prob, (unnorm / prob if prob > 0 else unnorm)


def _apply_single_qutrit_unitary(rho: np.ndarray, n: int, q: int, u: np.ndarray) -> np.ndarray:
    dims = (3,) * n + (2,)
    t = rho.reshape(dims + dims)
    t = np.tensordot(u, t, axes=([1], [q]))
    t = np.moveaxis(t, 0, q)
    bra_axis = (n + 1) + q
    t = np.tensordot(t, u.conj().T, axes=([bra_axis], [0]))
    t = np.moveaxis(t, -1, bra_axis)
    return t.reshape(rho.shape)


@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4, 5])
def test_certified_relabels_preserve_entangled_state_and_outcomes(n: int, seed: int):
    rng = np.random.default_rng(seed)
    rho_id = _random_entangled_density_matrix(n, rng, mixed=(seed % 2 == 1))
    rho_phys = rho_id.copy()
    frame = list(range(n))
    tracker = CertifiedSymmetries()

    for _ in range(25):
        flat = [q for p in tracker.fresh for q in p]
        assert len(flat) == len(set(flat))

        choice = rng.random()
        if tracker.fresh and choice < 0.35:
            pairs = sorted(tracker.fresh)
            a, b = pairs[int(rng.integers(len(pairs)))]
            assert tracker.is_certified(a, b)

            rho_log = _decode_dm(rho_phys, n, frame)
            rho_relabel = _relabel_dm(rho_log, n, a, b)
            assert np.linalg.norm(rho_relabel - rho_log) < TOL

            tracker.relabel(a, b)
            frame[a], frame[b] = frame[b], frame[a]
            assert np.linalg.norm(_decode_dm(rho_phys, n, frame) - rho_id) < TOL
        elif choice < 0.75:
            i, j = (int(x) for x in rng.choice(n, size=2, replace=False))
            p0_id, post0_id = _project_swap_test(rho_id, n, i, j, 0)
            p1_id, post1_id = _project_swap_test(rho_id, n, i, j, 1)
            p0_rel, post0_rel = _project_swap_test(rho_phys, n, frame[i], frame[j], 0)
            p1_rel, post1_rel = _project_swap_test(rho_phys, n, frame[i], frame[j], 1)

            assert abs(p0_id - p0_rel) < TOL
            assert abs(p1_id - p1_rel) < TOL
            assert abs(p0_id + p1_id - 1.0) < TOL

            outcome = 0 if (p0_id > 1e-12 and (p1_id <= 1e-12 or rng.random() < p0_id)) else 1
            rho_id = post0_id if outcome == 0 else post1_id
            rho_phys = post0_rel if outcome == 0 else post1_rel
            tracker.swap_test(i, j)
            assert np.linalg.norm(_decode_dm(rho_phys, n, frame) - rho_id) < TOL
        else:
            q = int(rng.integers(n))
            u = _random_qutrit_unitary(rng)
            rho_id = _apply_single_qutrit_unitary(rho_id, n, q, u)
            rho_phys = _apply_single_qutrit_unitary(rho_phys, n, frame[q], u)
            tracker.invalidate(q)
            assert np.linalg.norm(_decode_dm(rho_phys, n, frame) - rho_id) < TOL


def test_stale_relabel_after_overlapping_swap_test_changes_state():
    rng = np.random.default_rng(42)
    n = 3
    rho = _random_entangled_density_matrix(n, rng)
    tracker = CertifiedSymmetries()

    assert not tracker.is_certified(0, 1)
    assert np.linalg.norm(_relabel_dm(rho, n, 0, 1) - rho) > 0.1

    p0, post0 = _project_swap_test(rho, n, 0, 1, 0)
    rho = post0 if p0 > 0.1 else _project_swap_test(rho, n, 0, 1, 1)[1]
    tracker.swap_test(0, 1)
    assert tracker.is_certified(0, 1)
    assert np.linalg.norm(_relabel_dm(rho, n, 0, 1) - rho) < TOL

    p0, post0 = _project_swap_test(rho, n, 1, 2, 0)
    rho = post0 if p0 > 0.1 else _project_swap_test(rho, n, 1, 2, 1)[1]
    tracker.swap_test(1, 2)
    assert not tracker.is_certified(0, 1)
    with pytest.raises(ValueError, match="not certified"):
        tracker.relabel(0, 1)
    assert np.linalg.norm(_relabel_dm(rho, n, 0, 1) - rho) > 0.1


def test_stale_relabel_after_local_unitary_changes_state():
    rng = np.random.default_rng(7)
    n = 3
    rho = _random_entangled_density_matrix(n, rng)
    tracker = CertifiedSymmetries()

    p0, post0 = _project_swap_test(rho, n, 0, 1, 0)
    rho = post0 if p0 > 0.1 else _project_swap_test(rho, n, 0, 1, 1)[1]
    tracker.swap_test(0, 1)
    assert tracker.is_certified(0, 1)

    rho = _apply_single_qutrit_unitary(rho, n, 0, _random_qutrit_unitary(rng))
    tracker.invalidate(0)
    assert not tracker.is_certified(0, 1)
    assert np.linalg.norm(_relabel_dm(rho, n, 0, 1) - rho) > 0.1


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n, seed", [(3, 0), (4, 1), (6, 2)])
def test_leave_in_place_fresh_matches_certified_symmetries(n: int, seed: int, layout: str):
    events = generate_trace(n, 0.1, seed)[1]
    router = LeaveInPlace(n, BEST, layout, relabel=True)
    tracker = CertifiedSymmetries()

    for event in events:
        if hasattr(event, "pair"):
            assert router.fresh == tracker.fresh
            before = len(router.schedule.macros)
            router.swap_test(*event.pair)
            for macro in router.schedule.macros[before:]:
                if macro.kind == "relabel":
                    assert tracker.is_certified(*macro.test)
            router.observe(event.antisymmetric)
            tracker.swap_test(*event.pair)
            assert router.fresh == tracker.fresh
        else:
            router.on_event(event)
    router.finish()
    assert validate(router.schedule, pairs_of(events), MANIFEST).ok


def test_validator_agrees_with_certified_symmetries_on_legal_and_illegal_relabels():
    legal = LeaveInPlace(3, BEST, "line", relabel=False)
    tracker = CertifiedSymmetries()
    legal.swap_test(0, 1)
    tracker.swap_test(0, 1)
    assert tracker.is_certified(0, 1)
    legal.occ.relabel(0, 1)
    legal.schedule.macros.append(Macro("relabel", Tag.ROUTING, legal.t, (), (0, 1)))
    legal.swap_test(0, 2)
    tracker.swap_test(0, 2)
    assert validate(legal.schedule, [(0, 1), (0, 2)], MANIFEST).ok

    stale = LeaveInPlace(3, BEST, "line", relabel=False)
    stale_tracker = CertifiedSymmetries()
    stale.swap_test(0, 1)
    stale_tracker.swap_test(0, 1)
    stale.swap_test(1, 2)
    stale_tracker.swap_test(1, 2)
    assert not stale_tracker.is_certified(0, 1)
    stale.schedule.macros.append(Macro("relabel", Tag.ROUTING, stale.t, (), (0, 1)))
    result = validate(stale.schedule, [(0, 1), (1, 2)], MANIFEST)
    assert not result.ok
    assert any("not fresh" in err for err in result.errors)

    uncertified = LeaveInPlace(3, BEST, "line", relabel=False)
    assert not CertifiedSymmetries().is_certified(0, 1)
    uncertified.schedule.macros.append(Macro("relabel", Tag.ROUTING, 0, (), (0, 1)))
    result_initial = validate(uncertified.schedule, [], MANIFEST)
    assert not result_initial.ok
    assert any("not fresh" in err for err in result_initial.errors)


def test_non_unitary_channel_and_two_qutrit_invalidation():
    rng = np.random.default_rng(19)
    n = 4
    rho = _random_entangled_density_matrix(n, rng)
    tracker = CertifiedSymmetries()

    for i, j in ((0, 1), (2, 3)):
        p0, post0 = _project_swap_test(rho, n, i, j, 0)
        rho = post0 if p0 > 0.1 else _project_swap_test(rho, n, i, j, 1)[1]
        tracker.swap_test(i, j)
    assert tracker.fresh == {(0, 1), (2, 3)}

    k0 = np.diag([1.0, 0.7, 0.7])
    k1 = np.zeros((3, 3))
    k1[0, 1] = np.sqrt(1.0 - 0.7**2)
    k2 = np.zeros((3, 3))
    k2[0, 2] = np.sqrt(1.0 - 0.7**2)
    rho = sum(_apply_single_qutrit_unitary(rho, n, 0, k) for k in (k0, k1, k2))
    tracker.invalidate(0)
    assert tracker.fresh == {(2, 3)}
    assert np.linalg.norm(_relabel_dm(rho, n, 2, 3) - rho) < TOL
    assert np.linalg.norm(_relabel_dm(rho, n, 0, 1) - rho) > 0.1

    tracker.swap_test(0, 1)
    p0, post0 = _project_swap_test(rho, n, 0, 1, 0)
    rho = post0 if p0 > 0.1 else _project_swap_test(rho, n, 0, 1, 1)[1]
    assert tracker.fresh == {(0, 1), (2, 3)}

    z9 = rng.normal(size=(9, 9)) + 1j * rng.normal(size=(9, 9))
    q9, r9 = np.linalg.qr(z9)
    u2 = (q9 * (np.diag(r9) / np.abs(np.diag(r9)))).reshape(3, 3, 3, 3)
    dims = (3,) * n + (2,)
    t = np.tensordot(u2, rho.reshape(dims + dims), axes=([2, 3], [1, 2]))
    t = np.moveaxis(t, (0, 1), (1, 2))
    t = np.tensordot(t, u2.conj(), axes=([(n + 1) + 1, (n + 1) + 2], [2, 3]))
    t = np.moveaxis(t, (-2, -1), ((n + 1) + 1, (n + 1) + 2))
    rho = t.reshape(rho.shape)
    tracker.invalidate(1, 2)
    assert tracker.fresh == set()
    assert np.linalg.norm(_relabel_dm(rho, n, 0, 1) - rho) > 0.1
    assert np.linalg.norm(_relabel_dm(rho, n, 2, 3) - rho) > 0.1
