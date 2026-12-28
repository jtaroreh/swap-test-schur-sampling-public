"""Tests for LightSabreOnline, LightSabreOffline, and validate_lightsabre_schedule."""
import dataclasses

import numpy as np
import pytest

pytest.importorskip("qiskit")

from schur.circuit_sim import (
    HAAR_SEED,
    CircuitSim,
    PhysicalBackend,
    haar,
    initial_state,
    run_physical,
)
from schur.cost import count
from schur.protocol import DEFAULT_SPECTRUM, Engine, generate_trace
from schur import router as router_api
from schur.router import replay
from schur.router_lightsabre import (
    LightSabreOnline,
    route_lightsabre_offline,
    validate_lightsabre_schedule,
)
from schur.router_skip import SkipDetermined
from schur.types import Gate, Macro, Schedule, Tag

EPS = 0.1


def _non_skipped_pairs(events, n: int, layout: str) -> list[tuple[int, int]]:
    skip = SkipDetermined(LightSabreOnline(n, layout=layout, seed=0))
    sched = replay(events, skip)
    return [m.test for m in sched.macros if m.kind == "swap_test"]


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n", [2, 3, 4])
@pytest.mark.parametrize("rotated", [False, True])
def test_lightsabre_online_physical_and_schedule(n: int, layout: str, rotated: bool):
    unitary = haar(HAAR_SEED) if rotated else None
    res = run_physical(
        n,
        EPS,
        0,
        lambda m: SkipDetermined(LightSabreOnline(m, layout=layout, seed=0)),
        unitary=unitary,
    )
    assert res.ok
    assert res.trace_equal
    assert 1 - res.min_fidelity <= 1e-12
    assert res.max_leakage <= 1e-12

    _, events = generate_trace(n, EPS, 0, unitary=unitary)
    router = SkipDetermined(LightSabreOnline(n, layout=layout, seed=0))
    schedule = replay(events, router)
    executed = [m.test for m in schedule.macros if m.kind == "swap_test"]
    assert validate_lightsabre_schedule(schedule, executed) == []

    metrics = count(schedule)
    assert metrics["swap_test_count"] == len(executed)
    assert metrics["cnot_encoding"] == 17 * metrics["swap_test_count"]
    assert metrics["feedforward_gate_count"] == 0
    assert metrics["measurement_count"] == 2 * metrics["swap_test_count"]
    assert metrics["reset_count"] == 2 * metrics["swap_test_count"]


@pytest.mark.parametrize("layout", ["grid", "line"])
def test_lightsabre_online_without_skip_at_n2_and_n4(layout: str):
    res = run_physical(
        2,
        EPS,
        0,
        lambda m: LightSabreOnline(m, layout=layout, seed=0),
        unitary=haar(HAAR_SEED),
    )
    assert res.ok and res.trace_equal

    _, events = generate_trace(4, EPS, 0)
    schedule = replay(events, LightSabreOnline(4, layout=layout, seed=0))
    expected = router_api.tested_pairs(events)
    assert validate_lightsabre_schedule(schedule, expected) == []
    assert count(schedule)["cnot_encoding"] == 17 * len(expected)


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n", [2, 3, 4])
def test_lightsabre_offline_schedule_and_counts(n: int, layout: str):
    _, events = generate_trace(n, EPS, 0)
    pairs = _non_skipped_pairs(events, n, layout)
    schedule = route_lightsabre_offline(pairs, n, layout=layout, seed=0)
    assert validate_lightsabre_schedule(schedule, pairs) == []
    metrics = count(schedule)
    assert metrics["swap_test_count"] == len(pairs)
    assert metrics["cnot_encoding"] == 17 * len(pairs)
    assert metrics["feedforward_gate_count"] == 0
    assert metrics["measurement_count"] == 2 * len(pairs)
    assert metrics["reset_count"] == 2 * len(pairs)


def test_lightsabre_offline_empty_pairs():
    schedule = route_lightsabre_offline([], 3, layout="grid", seed=0)
    assert schedule.macros == []
    assert validate_lightsabre_schedule(schedule, []) == []


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n", [2, 3])
def test_lightsabre_offline_runs_in_circuit_sim(n: int, layout: str):
    _, events = generate_trace(n, EPS, 0)
    pairs = _non_skipped_pairs(events, n, layout)
    schedule = route_lightsabre_offline(pairs, n, layout=layout, seed=0)

    psi = initial_state(n, DEFAULT_SPECTRUM, np.random.default_rng(0), haar(HAAR_SEED)).psi
    sim = CircuitSim(np.random.default_rng(1))
    sim.encode(schedule.initial, psi)
    for macro in schedule.macros:
        sim.run(macro)
    assert sim.gates_run > 0
    assert sim.state.norm2() == pytest.approx(1.0, abs=1e-12)


@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("rotated", [False, True])
def test_lightsabre_online_faithful_mode(n: int, rotated: bool):
    unitary = haar(HAAR_SEED) if rotated else None
    seed = 0

    rng_ref = np.random.default_rng(seed)
    dense = initial_state(n, DEFAULT_SPECTRUM, rng_ref, unitary)
    ref_events = []
    ref_eng = Engine(n, EPS, rng_ref, dense, ref_events.append, mode="faithful")
    ref_diag = ref_eng.run()

    rng_phys = np.random.default_rng(seed)
    psi = initial_state(n, DEFAULT_SPECTRUM, rng_phys, unitary).psi
    router = SkipDetermined(LightSabreOnline(n, layout="grid", seed=0))
    backend = PhysicalBackend(router, psi, np.random.default_rng([seed, 1]), check=True)
    phys_events = []

    def listen(e):
        phys_events.append(e)
        backend.on_event(e)

    eng = Engine(n, EPS, rng_phys, backend, listen, mode="faithful")
    diag = eng.run()
    backend.finish()

    code, leak = backend.decode()
    fidelity = float(abs(np.vdot(dense.psi, code)) ** 2)
    assert diag == ref_diag
    assert phys_events == ref_events
    assert 1 - fidelity <= 1e-12
    assert leak <= 1e-12

    executed = [m.test for m in router.schedule.macros if m.kind == "swap_test"]
    assert validate_lightsabre_schedule(router.schedule, executed) == []


def test_validate_lightsabre_schedule_catches_violations():
    router = LightSabreOnline(2, layout="grid", seed=0)
    router.swap_test(0, 1)
    good = router.schedule
    assert validate_lightsabre_schedule(good, [(0, 1)]) == []

    bad_cx = Schedule(
        good.initial,
        [Macro("encoding_op", Tag.ENCODING, 0, ((Gate("cx", ((0, 0), (1, 2))),),))] + good.macros,
    )
    assert any("not grid neighbors" in e for e in validate_lightsabre_schedule(bad_cx, [(0, 1)]))

    bad_bounds = Schedule(
        good.initial,
        [Macro("encoding_op", Tag.ENCODING, 0, ((Gate("h", ((9, 9),)),),))] + good.macros,
    )
    assert any("outside" in e for e in validate_lightsabre_schedule(bad_bounds, [(0, 1)]))

    first = good.macros[0]
    collision = Schedule(
        good.initial,
        [first, dataclasses.replace(first)] + good.macros[1:],
    )
    assert any("already used" in e for e in validate_lightsabre_schedule(collision, [(0, 1)]))

    no_reset = Schedule(
        good.initial,
        good.macros[:-1]
        + [
            Macro(
                "swap_test",
                Tag.ENCODING,
                good.macros[-1].start,
                (good.macros[-1].layers[0],),
                test=(0, 1),
                outcome_cbits=good.macros[-1].outcome_cbits,
            )
        ],
    )
    errs = validate_lightsabre_schedule(no_reset, [(0, 1)])
    assert any("2 layers" in e for e in errs)
    assert any("never reset" in e for e in errs)

    wrong_tests = validate_lightsabre_schedule(good, [(0, 1), (0, 1)])
    assert any("swap_test macros" in e for e in wrong_tests)
