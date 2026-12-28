"""Tests for Packet P2 LightSABRE v3 hardening: free-site swaps, relabeling, SabreLayout, compact_center."""
import pytest

pytest.importorskip("qiskit")

from schur.cost import count
from schur.grid import Grid, domino_layout
from schur.protocol import generate_trace
from schur.router import replay
from schur.router_lightsabre import (
    LightSabreOffline,
    LightSabreOnline,
    LightSabreOnlineRelabel,
    analyze_free_site_swaps,
    compact_center_layout,
    validate_lightsabre_schedule,
)
from schur.router_skip import SkipDetermined
from schur.telemetry import RelabelTelemetry
from schur.types import Gate, Layout, Macro, Schedule, Tag

EPS = 0.1


def _swap_macro(s1, s2, start: int) -> Macro:
    return Macro(
        "swap",
        Tag.ROUTING,
        start,
        ((Gate("cx", (s1, s2)),), (Gate("cx", (s2, s1)),), (Gate("cx", (s1, s2)),)),
    )


def _mean_center_distance(layout: Layout) -> float:
    r_center = (layout.rows - 1) / 2
    c_center = (layout.cols - 1) / 2
    dists = []
    for msb, lsb in layout.home.values():
        r_mid = 0.5 * (msb[0] + lsb[0])
        c_mid = 0.5 * (msb[1] + lsb[1])
        dists.append(abs(r_mid - r_center) + abs(c_mid - c_center))
    return sum(dists) / len(dists)


def test_free_site_swap_valid_0cx_and_2cx():
    initial = Layout(2, 3, {0: ((0, 0), (1, 0))})
    sched = Schedule(
        initial,
        [
            _swap_macro((0, 1), (0, 2), 0),
            _swap_macro((0, 0), (0, 1), 3),
        ],
    )
    info = analyze_free_site_swaps(sched)
    assert info == {
        "swaps_0cx": 1,
        "swaps_2cx": 1,
        "swaps_3cx": 0,
        "cnot_routing_3cx": 6,
        "cnot_routing_2cx": 5,
        "cnot_routing_02cx": 2,
    }
    assert (
        validate_lightsabre_schedule(
            sched,
            [],
            claimed_free_swaps=info,
            claimed_swap_classes={0: "0cx", 1: "2cx"},
        )
        == []
    )


def test_dirty_ancilla_mutation_and_forged_claims_rejected():
    initial = Layout(2, 3, {0: ((0, 0), (1, 0))})

    active_anc_sched = Schedule(
        initial,
        [
            Macro("encoding_op", Tag.ENCODING, 0, ((Gate("h", ((0, 1),)),),)),
            _swap_macro((0, 0), (0, 1), 1),
        ],
    )
    info = analyze_free_site_swaps(active_anc_sched)
    assert info["swaps_3cx"] == 1
    assert info["swaps_2cx"] == 0
    assert info["swaps_0cx"] == 0
    assert info["cnot_routing_02cx"] == 3

    for forged in ("2cx", "0cx"):
        errs = validate_lightsabre_schedule(
            active_anc_sched,
            [],
            claimed_swap_classes={1: forged},
        )
        assert any("claimed swap class" in e and "'3cx'" in e for e in errs)

    forged_summary = dict(info, swaps_2cx=1, swaps_3cx=0, cnot_routing_2cx=2, cnot_routing_02cx=2)
    errs = validate_lightsabre_schedule(active_anc_sched, [], claimed_free_swaps=forged_summary)
    assert any("claimed_free_swaps" in e for e in errs)

    measured_unreset_sched = Schedule(
        initial,
        [
            Macro("encoding_op", Tag.ENCODING, 0, ((Gate("measure", ((0, 1),), cbit=0),),)),
            _swap_macro((0, 0), (0, 1), 1),
        ],
    )
    info_m = analyze_free_site_swaps(measured_unreset_sched)
    assert info_m["swaps_3cx"] == 1
    assert info_m["swaps_2cx"] == 0
    errs_m = validate_lightsabre_schedule(
        measured_unreset_sched,
        [],
        claimed_swap_classes={1: "2cx"},
    )
    assert any("un-reset measured site" in e for e in errs_m)
    assert any("claimed swap class '2cx'" in e for e in errs_m)

    reset_anc_sched = Schedule(
        initial,
        [
            Macro("encoding_op", Tag.ENCODING, 0, ((Gate("h", ((0, 1),)),),)),
            Macro("encoding_op", Tag.ENCODING, 1, ((Gate("reset", ((0, 1),)),),)),
            _swap_macro((0, 0), (0, 1), 2),
            _swap_macro((0, 1), (0, 2), 5),
        ],
    )
    info_r = analyze_free_site_swaps(reset_anc_sched)
    assert info_r["swaps_2cx"] == 2
    assert info_r["swaps_3cx"] == 0
    assert info_r["swaps_0cx"] == 0
    assert (
        validate_lightsabre_schedule(
            reset_anc_sched,
            [],
            claimed_free_swaps=info_r,
            claimed_swap_classes={2: "2cx", 3: "2cx"},
        )
        == []
    )


@pytest.mark.parametrize(
    ("n", "seed"),
    [(4, s) for s in range(5)] + [(6, s) for s in range(5)],
)
def test_lightsabre_online_relabel_faithful_soundness_and_telemetry(n: int, seed: int):
    _, events = generate_trace(n, EPS, seed, mode="faithful")
    telemetry = RelabelTelemetry()
    router = SkipDetermined(LightSabreOnlineRelabel(n, layout="grid", seed=0, trials=8, telemetry=telemetry))
    schedule = replay(events, router)
    executed = [m.test for m in schedule.macros if m.kind == "swap_test"]
    free_swaps = analyze_free_site_swaps(schedule)
    assert validate_lightsabre_schedule(schedule, executed, claimed_free_swaps=free_swaps) == []

    metrics = count(schedule)
    assert metrics["cnot_encoding"] == 17 * len(executed)
    total_swaps = free_swaps["swaps_0cx"] + free_swaps["swaps_2cx"] + free_swaps["swaps_3cx"]
    assert free_swaps["cnot_routing_3cx"] == 3 * total_swaps == metrics["cnot_routing"]

    flat = telemetry.to_flat_dict()
    evicted_plus_surviving = (
        flat["fresh_invalidated_overlap"]
        + flat["fresh_overwritten_same_pair"]
        + flat["fresh_invalidated_external"]
        + flat["fresh_surviving_at_end"]
    )
    assert flat["fresh_created_total"] == len(executed)
    assert flat["fresh_created_total"] == evicted_plus_surviving
    assert flat["lifetime_count"] == evicted_plus_surviving


def test_stale_relabel_rejected_by_validator():
    class StaleRelabelRouter(LightSabreOnlineRelabel):
        def swap_test(self, i, j):
            macro = super().swap_test(i, j)
            if self.cbit >= 6:
                self.schedule.macros.append(Macro("relabel", Tag.ROUTING, self.t, (), (0, 1)))
            return macro

    router = StaleRelabelRouter(4, layout="grid", seed=0, trials=8)
    router.swap_test(0, 1)
    router.swap_test(1, 2)
    router.swap_test(2, 3)
    errs = validate_lightsabre_schedule(router.schedule, [(0, 1), (1, 2), (2, 3)])
    assert any("not fresh" in e for e in errs)


@pytest.mark.parametrize("n", [4, 6, 10])
def test_sabre_layout_offline(n: int):
    _, events = generate_trace(n, EPS, 0, mode="faithful")
    skip = SkipDetermined(LightSabreOnline(n, layout="grid", seed=0, trials=8))
    pairs = [m.test for m in replay(events, skip).macros if m.kind == "swap_test"]
    if n == 10:
        pairs = pairs[:12]

    schedule = LightSabreOffline(n, layout="grid", seed=0, trials=8, layout_strategy="sabre_layout").route(pairs)
    free_swaps = analyze_free_site_swaps(schedule)
    assert validate_lightsabre_schedule(schedule, pairs, claimed_free_swaps=free_swaps) == []
    total_swaps = sum(1 for m in schedule.macros if m.kind == "swap")
    assert free_swaps["swaps_0cx"] + free_swaps["swaps_2cx"] + free_swaps["swaps_3cx"] == total_swaps
    assert free_swaps["cnot_routing_3cx"] == 3 * total_swaps
    assert count(schedule)["cnot_encoding"] == 17 * len(pairs)


@pytest.mark.parametrize("n", [4, 6, 8, 10, 12, 16, 24, 32])
def test_compact_center_layout_validity(n: int):
    base = domino_layout(n)
    compact = compact_center_layout(n)
    assert (compact.rows, compact.cols) == (base.rows, base.cols)
    assert set(compact.home) == set(range(n))

    grid = Grid(compact.rows, compact.cols)
    seen = set()
    for q in range(n):
        msb, lsb = compact.home[q]
        assert grid.contains(msb) and grid.contains(lsb)
        assert grid.adjacent(msb, lsb)
        assert msb not in seen and lsb not in seen
        seen.add(msb)
        seen.add(lsb)
    assert compact.rows * compact.cols - len(seen) >= 2
    assert _mean_center_distance(compact) <= _mean_center_distance(base) + 1e-12


def test_compact_center_and_layout_strategy_validation():
    with pytest.raises(ValueError, match="compact_center"):
        LightSabreOnline(4, layout="line", layout_strategy="compact_center")
    with pytest.raises(ValueError, match="layout_strategy"):
        LightSabreOnline(4, layout="grid", layout_strategy="invalid")
    with pytest.raises(ValueError, match="layout_strategy"):
        LightSabreOffline(4, layout="grid", layout_strategy="invalid")


def test_determinism_across_runs():
    _, events = generate_trace(4, EPS, 0, mode="faithful")

    def run_online():
        r = SkipDetermined(LightSabreOnline(4, layout="grid", seed=3, trials=8, layout_strategy="compact_center"))
        s = replay(events, r)
        return count(s)["cnot_total"], analyze_free_site_swaps(s)

    def run_relabel():
        r = SkipDetermined(LightSabreOnlineRelabel(4, layout="grid", seed=3, trials=8))
        s = replay(events, r)
        return count(s)["cnot_total"], analyze_free_site_swaps(s)

    pairs = [m.test for m in replay(events, SkipDetermined(LightSabreOnline(4, seed=0, trials=8))).macros if m.kind == "swap_test"]

    def run_offline_sabre():
        s = LightSabreOffline(4, layout="grid", seed=3, trials=8, layout_strategy="sabre_layout").route(pairs)
        return count(s)["cnot_total"], analyze_free_site_swaps(s)

    assert run_online() == run_online()
    assert run_relabel() == run_relabel()
    assert run_offline_sabre() == run_offline_sabre()


def test_validator_layer_time_encoding_op_and_concurrent_swap():
    initial = Layout(2, 3, {0: ((0, 0), (1, 0))})
    sched = Schedule(
        initial,
        [
            Macro(
                "encoding_op",
                Tag.ENCODING,
                0,
                (
                    (Gate("h", ((0, 2),)),),
                    (Gate("reset", ((0, 2),)),),
                    (),
                    (Gate("h", ((0, 1),)),),
                ),
            ),
            _swap_macro((0, 0), (0, 1), 0),
        ],
    )
    info = analyze_free_site_swaps(sched)
    assert info["swaps_2cx"] == 1
    assert info["swaps_3cx"] == 0
    assert (
        validate_lightsabre_schedule(
            sched,
            [],
            claimed_free_swaps=info,
            claimed_swap_classes={1: "2cx"},
        )
        == []
    )


def test_validator_rejects_swap_on_unreset_measured_ancilla_between_measure_and_reset():
    initial = Layout(2, 3, {0: ((0, 0), (1, 0))})
    sched = Schedule(
        initial,
        [
            Macro("encoding_op", Tag.ENCODING, 0, ((Gate("measure", ((0, 1),), cbit=0),),)),
            _swap_macro((0, 0), (0, 1), 1),
            Macro("encoding_op", Tag.ENCODING, 4, ((Gate("reset", ((0, 1),)),),)),
        ],
    )
    errs = validate_lightsabre_schedule(sched, [])
    assert any("un-reset measured site" in e for e in errs)


def test_validator_rejects_relabel_during_active_swap():
    initial = Layout(2, 4, {0: ((0, 0), (1, 0)), 1: ((0, 2), (1, 2))})
    sched = Schedule(
        initial,
        [
            Macro("encoding_op", Tag.ENCODING, 0, ((Gate("cx", ((0, 0), (0, 1))),),) * 17),
            Macro(
                "swap_test",
                Tag.ENCODING,
                17,
                (
                    (Gate("measure", ((0, 1),), cbit=0), Gate("measure", ((1, 1),), cbit=1)),
                    (Gate("reset", ((0, 1),)), Gate("reset", ((1, 1),))),
                ),
                test=(0, 1),
                outcome_cbits=(0, 1),
            ),
            _swap_macro((0, 0), (0, 1), 19),
            Macro("relabel", Tag.ROUTING, 20, (), (0, 1)),
        ],
    )
    errs = validate_lightsabre_schedule(sched, [(0, 1)])
    assert any("busy until" in e for e in errs)


def test_validator_tied_timestamp_swap_and_relabel():
    initial = Layout(2, 4, {0: ((0, 0), (1, 0)), 1: ((0, 2), (1, 2))})
    sched = Schedule(
        initial,
        [
            Macro("encoding_op", Tag.ENCODING, 0, ((Gate("cx", ((0, 0), (0, 1))),),) * 17),
            Macro(
                "swap_test",
                Tag.ENCODING,
                17,
                (
                    (Gate("measure", ((0, 3),), cbit=0), Gate("measure", ((1, 3),), cbit=1)),
                    (Gate("reset", ((0, 3),)), Gate("reset", ((1, 3),))),
                ),
                test=(0, 1),
                outcome_cbits=(0, 1),
            ),
            _swap_macro((0, 0), (0, 1), 19),
            Macro("relabel", Tag.ROUTING, 19, (), (0, 1)),
            Macro("encoding_op", Tag.ENCODING, 22, ((Gate("reset", ((0, 0),)),),)),
        ],
    )
    errs = validate_lightsabre_schedule(sched, [(0, 1)])
    assert errs == []


def test_lightsabre_online_relabel_fresh_setter_copies():
    router = LightSabreOnlineRelabel(4, layout="grid", seed=0, trials=8)
    external = {(0, 1)}
    router.fresh = external
    external.add((2, 3))
    assert router.fresh == {(0, 1)}
