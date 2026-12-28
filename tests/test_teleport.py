import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from schur.circuit_sim import FIDELITY_MIN, LEAKAGE_MAX, CircuitSim, run_physical
from schur.cost import count
from schur.protocol import generate_trace
from schur import router as router_api
from schur.router import replay
from schur.router_baseline import BaselineStatic
from schur.router_parallel import Parallelized
from schur.router_skip import SkipDetermined
from schur.router_teleport import Teleported
from schur.teleport import VERIFIED_MAX_FREE, teleport_counts, teleport_layers
from schur.types import Gate, Layout, Macro, Schedule, Tag
from schur.validator import TELEPORT_MAX_FREE, validate

ROOT = Path(__file__).parent.parent
MANIFEST = json.loads((ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())


def teleport(path, start=0, base=0):
    return Macro("teleport", Tag.ROUTING, start, teleport_layers(path, base))


def row(r, a, b):
    step = 1 if b >= a else -1
    return [(r, c) for c in range(a, b + step, step)]


def strip(cols=16, n=1):
    return Layout(2, cols, {q: ((0, 2 * q), (1, 2 * q)) for q in range(n)})


def check(macros, layout=None):
    return validate(Schedule(layout or strip(), list(macros)), [], MANIFEST)


def has(result, *parts):
    return any(all(p in e for p in parts) for e in result.errors)


def without(m, pred):
    return replace(m, layers=tuple(tuple(g for g in layer if not pred(g)) for layer in m.layers))


def test_verified_lengths_agree():
    proven = json.loads((ROOT / "verification" / "teleport" / "verified_teleports.json").read_text())["proven"]
    assert [p["L"] for p in proven] == list(range(1, VERIFIED_MAX_FREE + 1))
    assert TELEPORT_MAX_FREE == VERIFIED_MAX_FREE


@pytest.mark.parametrize("L", range(1, VERIFIED_MAX_FREE + 1))
def test_validator_accepts_teleports_of_every_verified_length(L):
    macros = [teleport(row(0, 0, L), 0, 0), teleport(row(1, 0, L), 7, 100)]
    r = check(macros)
    assert r.errors == []
    assert r.final_home == {0: ((0, L), (1, L))}
    c = count(Schedule(strip(), macros))
    claim = teleport_counts(L)
    assert c["cnot_routing"] == 2 * claim["cnot_count"]
    assert c["teleport_macro_count"] == 2
    assert c["measurement_count"] == c["reset_count"] == 2 * L
    assert c["cnot_depth"] == 2 * claim["cnot_depth"]


def test_validator_accepts_a_bent_path_and_the_reverse_direction():
    path = [(0, 0), (0, 1), (1, 1), (1, 2), (0, 2), (0, 3)]
    layout = Layout(2, 6, {0: ((0, 0), (1, 0))})
    r = check([teleport(path), teleport(row(1, 0, 3), 7, 50)], layout)
    assert r.errors == [] and r.final_home == {0: ((0, 3), (1, 3))}
    back = check([teleport(row(0, 0, 4)), teleport(row(1, 0, 4), 7, 50), teleport(row(0, 4, 1), 14, 90),
                  teleport(row(1, 4, 1), 14, 120)])
    assert back.errors == [] and back.final_home == {0: ((0, 1), (1, 1))}


def test_teleport_across_an_occupied_site_is_rejected():
    r = check([teleport(row(0, 0, 4))], strip(n=2))
    assert has(r, "macro 0 (teleport", "path site (0, 2) holds (1, 'msb')"), r.errors


def test_teleport_from_an_empty_site_is_rejected():
    r = check([teleport(row(0, 1, 3))])
    assert has(r, "teleport from (0, 1), which holds no token"), r.errors


@pytest.mark.parametrize("mutate", [
    lambda m: without(m, lambda g: g.name == "z"),
    lambda m: without(m, lambda g: g.name == "x"),
    lambda m: without(m, lambda g: g.name == "reset"),
    lambda m: replace(m, layers=tuple(tuple(Gate(g.name, g.sites[::-1]) if g.name == "cx" else g for g in layer)
                                      for layer in m.layers)),
])
def test_non_canonical_expansion_is_rejected(mutate):
    r = check([mutate(teleport(row(0, 0, 4)))])
    assert has(r, "macro 0 (teleport", "not the canonical expansion"), r.errors


def test_teleport_longer_than_verified_is_rejected():
    r = check([teleport(row(0, 0, TELEPORT_MAX_FREE + 1))], strip(cols=TELEPORT_MAX_FREE + 2))
    assert has(r, f"only 1..{TELEPORT_MAX_FREE} are verified"), r.errors


def test_cx_gates_that_are_not_one_path_are_rejected():
    two = Macro("teleport", Tag.ROUTING, 0, ((Gate("cx", ((0, 0), (0, 1))), Gate("cx", ((0, 3), (0, 4)))),))
    r = check([two])
    assert has(r, "must form one simple path"), r.errors


def test_teleport_between_non_neighbors_is_rejected():
    r = check([teleport([(0, 0), (0, 2), (0, 3)])])
    assert has(r, "teleport path sites ((0, 0), (0, 2)) are not grid neighbors"), r.errors


def test_teleport_reusing_classical_bits_is_rejected():
    r = check([teleport(row(0, 0, 3), 0, 0), teleport(row(1, 0, 3), 7, 1)])
    assert has(r, "classical bit c1 is written by 2 measurements"), r.errors


def test_teleport_must_be_routing_and_carry_no_test():
    m = teleport(row(0, 0, 2))
    assert has(check([replace(m, tag=Tag.ENCODING)]), "must have tag ROUTING, got ENCODING")
    assert has(check([replace(m, test=(0, 1))]), "must not carry `test`")


def physical(macros, layout, home, seeds=range(8)):
    """Worst fidelity and leakage of a random qutrit carried by `macros` to home[0].

    A second qutrit, if the layout has one, holds level 2 (msb |1>) and must stay at home[1].
    """
    rng = np.random.default_rng(3)
    psi = rng.normal(size=3) + 1j * rng.normal(size=3)
    psi /= np.linalg.norm(psi)
    two = len(layout.home) == 2
    state = np.multiply.outer(psi, [0, 0, 1]) if two else psi
    worst_f, worst_leak = 1.0, 0.0
    for seed in seeds:
        sim = CircuitSim(np.random.default_rng(seed))
        sim.encode(layout, state)
        for m in macros:
            sim.run(m)
        code, leak = sim.decode(home)
        got = code[:, 2] if two else code
        worst_f = min(worst_f, abs(np.vdot(psi, got)) ** 2)
        worst_leak = max(worst_leak, leak)
    return worst_f, worst_leak


@pytest.mark.parametrize("L", [1, 2, 3, 6, 9])
def test_circuit_sim_teleports_a_qutrit_exactly(L):
    f, leak = physical([teleport(row(0, 0, L)), teleport(row(1, 0, L), 7, 100)], strip(), [((0, L), (1, L))])
    assert f > FIDELITY_MIN and leak < LEAKAGE_MAX


def test_circuit_sim_fails_with_a_missing_correction():
    m = without(teleport(row(0, 0, 4)), lambda g: g.name == "z")
    f, _ = physical([m, teleport(row(1, 0, 4), 7, 100)], strip(), [((0, 4), (1, 4))])
    assert f < 0.99


def test_circuit_sim_fails_teleporting_through_an_occupied_site():
    layout = strip(n=2)
    f, leak = physical([teleport(row(0, 0, 4)), teleport(row(1, 0, 4), 7, 100)], layout,
                       [((0, 4), (1, 4)), ((0, 2), (1, 2))])
    assert f < 0.99 or leak > 0.01


class Scripted:
    """An inner router that emits a fixed list of macros on swap_test, one after another."""

    def __init__(self, layout, macros, result):
        self.schedule = Schedule(layout)
        self.macros, self.result = macros, result

    def swap_test(self, i, j):
        t = 0
        for m in self.macros:
            self.schedule.macros.append(replace(m, start=t))
            t += len(m.layers)
        return self.result if isinstance(self.result, bool) else self.schedule.macros[self.result]

    def home(self, q):
        return self.schedule.initial.home[q]


def move(a, b):
    return Macro("move", Tag.ROUTING, 0, ((Gate("cx", (a, b)),), (Gate("cx", (b, a)),)))


def test_wrapper_merges_one_tokens_chain_and_cuts_at_other_macros():
    cells = row(0, 0, 5)
    probe = Macro("swap_test", Tag.ENCODING, 0, ((Gate("measure", ((1, 1),), 0),),), (0, 1), (0,))
    inner = [move(cells[0], cells[1]), move(cells[1], cells[2]), move(cells[2], cells[3]),
             move((1, 0), (1, 1)), probe, move(cells[3], cells[4]), move(cells[4], cells[5]), move(cells[5], cells[4])]
    w = Teleported(Scripted(strip(), inner, 4))
    out = w.swap_test(0, 1)
    kinds = [(m.kind, len(m.layers)) for m in w.schedule.macros]
    assert kinds == [("teleport", 7), ("move", 2), ("swap_test", 1), ("teleport", 7), ("move", 2)]
    assert out is w.schedule.macros[2] and out.outcome_cbits == (3,)
    starts = [m.start for m in w.schedule.macros]
    assert starts == [0, 7, 9, 10, 17]


def test_wrapper_cuts_runs_longer_than_verified_and_passes_bools():
    cells = row(0, 0, 2 * VERIFIED_MAX_FREE + 1)
    inner = [move(a, b) for a, b in zip(cells, cells[1:])]
    w = Teleported(Scripted(strip(cols=40), inner, result=True))
    assert w.swap_test(0, 1) is True
    assert [m.kind for m in w.schedule.macros] == ["teleport", "teleport", "move"]
    assert [sum(g.name == "cx" for L in m.layers for g in L) for m in w.schedule.macros] == [VERIFIED_MAX_FREE] * 2 + [2]


@pytest.fixture(scope="module")
def trace6():
    return generate_trace(6, eps=0.1, seed=0)[1]


@pytest.mark.parametrize("wrap", [Teleported, lambda r: Parallelized(Teleported(r))])
def test_wrapper_on_a_real_trace_validates_and_saves_one_cnot_per_teleported_site(trace6, wrap):
    base = count(replay(trace6, BaselineStatic(6, "parity_mbu", moves=True)))
    s = replay(trace6, wrap(BaselineStatic(6, "parity_mbu", moves=True)))
    assert validate(s, router_api.tested_pairs(trace6), MANIFEST).errors == []
    c = count(s)
    teleported = sum(sum(g.name == "measure" for L in m.layers for g in L) for m in s.macros if m.kind == "teleport")
    assert c["teleport_macro_count"] > 0
    assert c["cnot_encoding"] == base["cnot_encoding"]
    assert c["cnot_routing"] == base["cnot_routing"] - teleported
    assert c["move_macro_count"] + teleported == base["move_macro_count"]


def test_wrapper_composes_with_skip_determined(trace6):
    s = replay(trace6, Parallelized(Teleported(SkipDetermined(BaselineStatic(6, "parity_mbu", moves=True)))))
    plain = replay(trace6, SkipDetermined(BaselineStatic(6, "parity_mbu", moves=True)))
    executed = [m.test for m in plain.macros if m.kind == "swap_test"]
    assert len(executed) < len(router_api.tested_pairs(trace6))
    assert validate(s, executed, MANIFEST).errors == []
    assert count(s)["teleport_macro_count"] > 0


@pytest.mark.parametrize("variant", ["teleport_moves_best", "parallel_teleport_moves_best"])
def test_physical_run_with_teleports(variant):
    import sys
    sys.path.insert(0, str(ROOT / "experiments"))
    from variants import VARIANTS

    used = []

    def factory(n):
        r = VARIANTS[variant].factory(n, "grid")
        used.append(r)
        return r

    run = run_physical(5, 0.1, 0, factory)
    assert run.ok, (run.min_fidelity, run.max_leakage)
    assert count(used[-1].schedule)["teleport_macro_count"] > 0
