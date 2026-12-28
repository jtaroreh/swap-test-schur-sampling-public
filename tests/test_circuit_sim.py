import math
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pytest

import tile_router
from schur.circuit_sim import (
    FIDELITY_MIN,
    LEAKAGE_MAX,
    CausalityError,
    CircuitSim,
    ContractError,
    PhysicalBackend,
    exact_distribution,
    haar,
    montecarlo,
    p_antisymmetric,
    run_physical,
)
from schur.gates import gate
from schur.protocol import DEFAULT_SPECTRUM, DenseQutrits
from schur.swap_test import BEST, TEMPLATES, place_roles
from schur.types import Gate, Layout, Macro, Tag

EPS = 0.1
SEEDS = range(4)
U = haar(99)
WORKERS = min(8, os.cpu_count() or 1)


@pytest.fixture(scope="module")
def pool():
    with ProcessPoolExecutor(max_workers=WORKERS) as executor:
        yield executor


def one_run(template, symmetry, n, seed, rotated):
    r = run_physical(n, EPS, seed, tile_router.factory(template, symmetry), DEFAULT_SPECTRUM, U if rotated else None)
    return (template, symmetry, n, seed, rotated), r


def check_runs(pool, cases):
    results = list(pool.map(one_run, *zip(*cases)))
    for case, r in results:
        print(case, f"tests={r.swap_tests} 1-F={1 - r.min_fidelity:.1e} leak={r.max_leakage:.1e} qubits<={r.max_qubits}")
    bad = [(case, r) for case, r in results if not (r.trace_equal and r.min_fidelity > FIDELITY_MIN and r.max_leakage < LEAKAGE_MAX)]
    assert bad == []
    assert all(r.checkpoints == r.swap_tests + 1 for _, r in results)


@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_physical_run_matches_the_abstract_run(pool, template):
    check_runs(pool, [(template, 0, n, s, rot) for n in (2, 3, 4) for s in SEEDS for rot in (False, True)])


def test_every_tile_symmetry_matches_the_abstract_run(pool):
    check_runs(pool, [(t, sym, 3, 5, True) for t in sorted(TEMPLATES) for sym in range(8)])


def encoded_sim(psi):
    sim = CircuitSim(np.random.default_rng(0))
    layout = Layout(1, 2 * psi.ndim, {q: ((0, 2 * q), (0, 2 * q + 1)) for q in range(psi.ndim)})
    sim.encode(layout, psi)
    return sim, [layout.home[q] for q in range(psi.ndim)]


def test_decode_inverts_encode_and_reports_leakage_without_renormalizing():
    psi = DenseQutrits.from_letters([0, 2], U).psi
    sim, homes = encoded_sim(psi)
    code, leak = sim.decode(homes)
    assert np.allclose(code, psi, atol=1e-15) and abs(leak) < 1e-15
    sim.run(Macro("swap", Tag.ROUTING, 0, ((gate("x", homes[1][1]),),)))
    code, leak = sim.decode(homes)
    expected = float(np.sum(np.abs(psi[:, 2]) ** 2))
    assert abs(leak - expected) < 1e-12 and leak > 0.1
    assert abs(np.sum(np.abs(code) ** 2) - (1 - expected)) < 1e-12


def test_outcome_is_antisymmetric_iff_u_is_below_the_probability():
    psi = DenseQutrits.from_letters([0, 1, 2], U).psi
    p = p_antisymmetric(psi, 0, 2)
    assert 0.05 < p < 0.95
    for template in sorted(TEMPLATES):
        for u, want in ((p - 1e-9, True), (p + 1e-9, False)):
            backend = PhysicalBackend(tile_router.TileRouter(3, template), psi, np.random.default_rng(1))
            assert backend.swap_test(0, 2, u) is want


@pytest.mark.skipif(not os.environ.get("SCHUR_SLOW"), reason="slow: set SCHUR_SLOW=1")
@pytest.mark.parametrize("rotated", [False, True])
def test_physical_diagram_frequencies_match_schur_weyl(rotated):
    trials = 1000
    counts, not_ok = montecarlo(f"tile_router:{BEST}", (), trials, EPS, 3, WORKERS, rotated)
    assert not_ok == 0
    exact = exact_distribution(3, DEFAULT_SPECTRUM)
    assert abs(sum(exact.values()) - 1) < 1e-9
    assert set(counts) <= set(exact)
    for lam, p in exact.items():
        se = math.sqrt(p * (1 - p) / trials)
        print(f"{lam}: exact {p:.4f} measured {counts[lam] / trials:.4f} se {se:.4f}")
        assert abs(counts[lam] / trials - p) <= 3 * se, f"{lam}: {counts[lam] / trials:.4f} vs {p:.4f} (se {se:.4f})"


def first_gate_replaced(old, new):
    def mutate(layers):
        out, done = [], False
        for layer in layers:
            row = []
            for g in layer:
                if not done and g.name == old:
                    g, done = gate(new, *g.sites), True
                row.append(g)
            out.append(tuple(row))
        assert done
        return tuple(out)

    return mutate


def extra_final_layer(name, role, template):
    site = place_roles(TEMPLATES[template], (0, 0))[1][role]
    return lambda layers: layers + ((gate(name, site),),)


def broken_run(check, **kw):
    template = kw.pop("template", BEST)
    return run_physical(3, EPS, 2, lambda n: tile_router.TileRouter(n, template, **kw), DEFAULT_SPECTRUM, U, check=check)


BROKEN = {
    "a_msb and a_lsb exchanged": dict(misplace=True),
    "h replaced by s": dict(template="fredkin_naive", mutate=first_gate_replaced("h", "s")),
    "ry_pi4 replaced by ry_mpi4": dict(mutate=first_gate_replaced("ry_pi4", "ry_mpi4")),
    "extra x on a data lsb": dict(mutate=extra_final_layer("x", "a_lsb", BEST)),
}


@pytest.mark.parametrize("name", sorted(BROKEN))
def test_broken_router_fails_the_state_checks(name):
    """Exchanging a_lsb with b_lsb is not in this list: it leaves Pi_minus unchanged, and the run passes."""
    r = broken_run(False, **dict(BROKEN[name]))
    print(name, r)
    assert not r.ok
    assert r.min_fidelity < FIDELITY_MIN or r.max_leakage > LEAKAGE_MAX


@pytest.mark.parametrize("name", ["a_msb and a_lsb exchanged", "h replaced by s", "ry_pi4 replaced by ry_mpi4"])
def test_broken_template_fails_the_probability_contract(name):
    with pytest.raises(ContractError, match="P\\(antisymmetric\\)"):
        broken_run(True, **dict(BROKEN[name]))


class RewindingRouter(tile_router.TileRouter):
    def _emit(self, kind, tag, layers, test=None, outcome=()):
        self.time = 0
        return super()._emit(kind, tag, layers, test, outcome)


def test_gate_before_an_earlier_gate_on_its_site_raises():
    with pytest.raises(CausalityError, match="already ran"):
        run_physical(3, EPS, 2, RewindingRouter, DEFAULT_SPECTRUM, U)


def test_condition_on_an_unmeasured_bit_raises():
    def future_condition(layers):
        return tuple(tuple(gate(g.name, *g.sites, condition=tuple(c + 1000 for c in g.condition)) if g.condition
                           else g for g in layer) for layer in layers)

    with pytest.raises(CausalityError, match="before it is measured"):
        broken_run(True, template="parity_mbu", mutate=future_condition)


def test_condition_in_the_layer_of_its_measurement_raises():
    def same_layer(layers):
        layers = list(layers)
        k = next(k for k, layer in enumerate(layers) if any(g.condition for g in layer))
        cond = next(g for g in layers[k] if g.condition)
        layers[k] = tuple(g for g in layers[k] if g is not cond)
        m = next(j for j, layer in enumerate(layers) if any(g.cbit in cond.condition for g in layer))
        layers[m] = layers[m] + (cond,)
        return tuple(layers)

    with pytest.raises(CausalityError):
        broken_run(True, template="parity_mbu", mutate=same_layer)


class TwoBitOutcomeRouter(tile_router.TileRouter):
    """fredkin_naive with a random earlier outcome bit r, folded in by flipping the ancilla when r = 1."""

    fold = True

    def swap_test(self, i, j):
        m = super().swap_test(i, j)
        roles = place_roles(self.t, self.origin)[0]
        coin = next(s for s in ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)) if s not in roles.values())
        r = 10**6 + len(self.schedule.macros)
        k = next(idx for idx, layer in enumerate(m.layers) if any(g.cbit in m.outcome_cbits for g in layer))
        layers = (((gate("h", coin),), (Gate("measure", (coin,), r),), (gate("reset", coin),))
                  + m.layers[:k] + ((gate("x" if self.fold else "z", roles["anc0"], condition=(r,)),),) + m.layers[k:])
        self.schedule.macros[-1] = Macro(m.kind, m.tag, m.start, layers, m.test, (r,) + m.outcome_cbits)
        self.time += 4
        return self.schedule.macros[-1]


def test_outcome_with_an_earlier_random_bit_keeps_the_contract():
    r = run_physical(3, EPS, 1, lambda n: TwoBitOutcomeRouter(n, "fredkin_naive"), DEFAULT_SPECTRUM, U)
    assert r.ok, r
    psi = DenseQutrits.from_letters([0, 1, 2], U).psi
    p = p_antisymmetric(psi, 0, 2)
    coins = set()
    for aux_seed in range(16):
        for u, want in ((p - 1e-9, True), (p + 1e-9, False)):
            backend = PhysicalBackend(TwoBitOutcomeRouter(3, "fredkin_naive"), psi, np.random.default_rng(aux_seed))
            assert backend.swap_test(0, 2, u) is want
            test = next(m for m in backend.router.schedule.macros if m.kind == "swap_test")
            coins.add(backend.sim.cbits[test.outcome_cbits[0]])
    assert coins == {0, 1}


class UnfoldedTwoBitRouter(TwoBitOutcomeRouter):
    fold = False


def test_outcome_that_depends_on_an_earlier_random_bit_breaks_the_contract():
    with pytest.raises(ContractError, match="P\\(antisymmetric\\)"):
        run_physical(3, EPS, 1, lambda n: UnfoldedTwoBitRouter(n, "fredkin_naive"), DEFAULT_SPECTRUM, U)


def test_a_fidelity_above_one_is_not_ok():
    from schur.circuit_sim import PhysicalRun

    good = PhysicalRun(True, (3, 0, 0), 1, 1.0, 1.0, 0.0, 1, 1, 1)
    assert good.ok
    assert not PhysicalRun(True, (3, 0, 0), 1, 1.0, 4.0, 0.0, 1, 1, 1).ok


def test_a_state_that_lost_its_norm_is_reported_at_the_next_measurement():
    import numpy as np
    import pytest

    from schur.circuit_sim import CircuitSim, ContractError
    from schur.types import Gate, Layout, Macro, Tag

    sim = CircuitSim(np.random.default_rng(0))
    psi = np.zeros((3,))
    psi[1] = 1.0
    sim.encode(Layout(1, 3, {0: ((0, 0), (0, 1))}), psi)
    sim.state.psi *= 1.001
    with pytest.raises(ContractError, match="norm squared"):
        sim.run(Macro("probe", Tag.ROUTING, 0, ((Gate("measure", ((0, 1),), 0),),)))


def test_fidelity_stays_within_rounding_of_one_over_hundreds_of_tests():
    from schur.circuit_sim import run_physical
    from schur.router_baseline import BaselineStatic

    run = run_physical(3, 0.1, 0, lambda n: BaselineStatic(n))
    assert run.swap_tests > 500
    assert run.ok
    assert abs(run.max_fidelity - 1) < 1e-12
