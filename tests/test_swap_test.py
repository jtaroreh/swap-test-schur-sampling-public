import itertools
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from schur.circuit_sim import HAAR_SEED, haar, run_physical
from schur.gates import GATES
from schur.router_baseline import BaselineStatic
from schur.swap_test import BASELINE, BEST, TEMPLATES, place, place_roles
from schur.types import LEVEL_TO_BITS

ROOT = Path(__file__).resolve().parents[1]
PI_PLUS = np.zeros((9, 9))
PI_MINUS = np.zeros((9, 9))
for o, (i, j) in enumerate(itertools.product(range(3), repeat=2)):
    for k, (a, b) in enumerate(itertools.product(range(3), repeat=2)):
        PI_PLUS[o, k] = ((i, j) == (a, b)) / 2 + ((i, j) == (b, a)) / 2
        PI_MINUS[o, k] = ((i, j) == (a, b)) / 2 - ((i, j) == (b, a)) / 2


def run_gates(ops, n, state):
    """Float branch simulation of time-ordered ops. Returns [(cbits, state)] with nonzero norm."""
    branches = [({}, state)]
    bits = np.arange(2**n)
    for name, qs, cbit, cond in ops:
        nxt = []
        for rec, st in branches:
            if cond and sum(rec[c] for c in cond) % 2 == 0:
                nxt.append((rec, st))
            elif name in ("measure", "reset"):
                for v in (0, 1):
                    part = np.where((((bits >> qs[0]) & 1) == v)[:, None], st, 0)
                    if np.linalg.norm(part) < 1e-12:
                        continue
                    if name == "measure":
                        nxt.append(({**rec, cbit: v}, part))
                    else:
                        nxt.append((rec, part[bits ^ (1 << qs[0])] if v else part))
            else:
                t = st.reshape([2] * n + [-1])
                axes = [n - 1 - x for x in qs]
                U = GATES[name].num.reshape([2] * (2 * len(qs)))
                t = np.tensordot(U, t, axes=(list(range(len(qs), 2 * len(qs))), axes))
                nxt.append((rec, np.moveaxis(t, list(range(len(qs))), axes).reshape(st.shape)))
        branches = nxt
    return branches


def template_ops(t):
    sites = sorted(t.roles.values())
    idx = {s: k for k, s in enumerate(sites)}
    ops = [(g.name, [idx[s] for s in g.sites], g.cbit, g.condition) for layer in t.layers for g in layer]
    return ops, idx, len(sites)


def embed(idx, roles, n):
    """Isometry from the 9-dim encoded space into the qubit space, ancillas |0>."""
    E = np.zeros((2**n, 9))
    for k, (i, j) in enumerate(itertools.product(range(3), repeat=2)):
        x = 0
        for (m, l), lvl in ((("a_msb", "a_lsb"), i), (("b_msb", "b_lsb"), j)):
            bm, bl = LEVEL_TO_BITS[lvl]
            x |= bm << idx[roles[m]] | bl << idx[roles[l]]
        E[x, k] = 1
    return E


def random_entangled(rng, ref=3):
    psi = rng.normal(size=(9, ref)) + 1j * rng.normal(size=(9, ref))
    return psi / np.linalg.norm(psi)


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_matches_abstract_swap_test(name):
    t = TEMPLATES[name]
    ops, idx, n = template_ops(t)
    E_in, E_out = embed(idx, t.roles, n), embed(idx, t.final_roles, n)
    rng = np.random.default_rng(7)
    for _ in range(5):
        psi = random_entangled(rng)
        branches = run_gates(ops, n, E_in @ psi)
        for m, P in ((0, PI_PLUS), (1, PI_MINUS)):
            ideal = P @ psi
            p_ideal = np.linalg.norm(ideal) ** 2
            outs = [st for rec, st in branches if sum(rec[c] for c in t.outcome_cbits) % 2 == m]
            p = sum(np.linalg.norm(st) ** 2 for st in outs)
            assert p == pytest.approx(p_ideal, abs=1e-10)
            rho = sum((E_out.T @ st) @ (E_out.T @ st).conj().T for st in outs)
            assert sum(np.linalg.norm(st) ** 2 for st in outs) == pytest.approx(
                sum(np.linalg.norm(E_out.T @ st) ** 2 for st in outs), abs=1e-10
            ), "weight left the encoded subspace or the ancillas"
            assert np.allclose(rho, ideal @ ideal.conj().T, atol=1e-10)


def test_verifier_passes():
    res = subprocess.run(
        [sys.executable, str(ROOT / "verification/qutrit_swap_test/verify.py"), "--no-manifest"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stdout + res.stderr


def test_best_beats_baseline():
    assert BEST != BASELINE
    assert TEMPLATES[BEST].cnot_count < TEMPLATES[BASELINE].cnot_count


@pytest.mark.parametrize("sym", range(8))
def test_place_keeps_cnots_local_and_shifts_cbits(sym):
    t = TEMPLATES[BEST]
    layers, out = place(t, (5, 7), sym, cbit_base=10)
    for layer in layers:
        for g in layer:
            if g.name == "cx":
                (r1, c1), (r2, c2) = g.sites
                assert abs(r1 - r2) + abs(c1 - c2) == 1
            assert g.cbit is None or g.cbit >= 10
            assert all(c >= 10 for c in g.condition)
    assert out == tuple(c + 10 for c in t.outcome_cbits)
    roles, final = place_roles(t, (5, 7), sym)
    assert set(roles.values()) == {s for layer in layers for g in layer for s in g.sites} | set(roles.values())
    assert set(final.values()) == set(roles.values())


def test_one_hot_via_binary_conversion():
    """One-hot qutrits (001, 010, 100): convert each to binary in place, run BEST, convert back.

    The lowest bit of each one-hot qutrit becomes |0> after conversion and serves as an ancilla.
    """
    t = TEMPLATES[BEST]
    ops, idx, n = template_ops(t)
    hot = {"a": ("a_msb", "a_lsb", "anc0"), "b": ("b_msb", "b_lsb", "anc1")}
    conv = []
    for h2, h1, h0 in hot.values():
        conv += [("cx", [idx[t.roles[h2]], idx[t.roles[h0]]], None, ()), ("cx", [idx[t.roles[h1]], idx[t.roles[h0]]], None, ()), ("x", [idx[t.roles[h0]]], None, ())]
    back = []
    for h2, h1, h0 in hot.values():
        back += [("x", [idx[t.final_roles[h0]]], None, ()), ("cx", [idx[t.final_roles[h1]], idx[t.final_roles[h0]]], None, ()), ("cx", [idx[t.final_roles[h2]], idx[t.final_roles[h0]]], None, ())]
    onehot = {0: (0, 0, 1), 1: (0, 1, 0), 2: (1, 0, 0)}

    def emb(roles):
        E = np.zeros((2**n, 9))
        for k, (i, j) in enumerate(itertools.product(range(3), repeat=2)):
            x = 0
            for q, lvl in (("a", i), ("b", j)):
                for role, bit in zip(hot[q], onehot[lvl]):
                    x |= bit << idx[roles[role]]
            E[x, k] = 1
        return E

    E_in, E_out = emb(t.roles), emb(t.final_roles)
    rng = np.random.default_rng(3)
    psi = random_entangled(rng)
    branches = run_gates(conv + ops + back, n, E_in @ psi)
    for m, P in ((0, PI_PLUS), (1, PI_MINUS)):
        outs = [E_out.T @ st for rec, st in branches if sum(rec[c] for c in t.outcome_cbits) % 2 == m]
        rho = sum(s @ s.conj().T for s in outs)
        ideal = P @ psi
        assert np.allclose(rho, ideal @ ideal.conj().T, atol=1e-10)
    assert sum(op[0] == "cx" for op in conv + back) == 8


def test_aligned_template_is_parity_mbu_reordered_into_fewer_cx_layers():
    """Same gates in the same per-qubit order, only regrouped: CNOT depth 14 -> 11."""
    base, aligned = TEMPLATES["parity_mbu"], TEMPLATES["parity_mbu_aligned"]

    def per_site(t):
        seq = {}
        for layer in t.layers:
            for g in layer:
                for s in g.sites:
                    seq.setdefault(s, []).append((g.name, g.sites, g.cbit, g.condition))
        return seq

    assert per_site(aligned) == per_site(base)
    assert (aligned.cnot_count, aligned.cnot_depth) == (16, 11)
    assert (base.cnot_count, base.cnot_depth) == (16, 14)


def test_parity_square_keeps_16_cnots_at_depth_9_and_ends_in_place():
    t = TEMPLATES["parity_square"]
    assert (t.cnot_count, t.cnot_depth) == (16, 9)
    assert t.final_roles == t.roles
    assert sorted(t.roles.values()) == [(r, c) for r in range(2) for c in range(3)]


@pytest.mark.parametrize("n", [2, 3])
@pytest.mark.parametrize("rotated", [False, True])
def test_cruz_murta_bell_circuit_sim(n, rotated):
    assert len(TEMPLATES["cruz_murta_bell"].outcome_cbits) == 2
    u = haar(HAAR_SEED) if rotated else None
    for seed in (0, 1):
        res = run_physical(
            n,
            0.1,
            seed,
            lambda m: BaselineStatic(m, template="cruz_murta_bell"),
            unitary=u,
        )
        assert res.ok
        assert res.trace_equal
