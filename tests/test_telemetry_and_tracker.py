"""Unit and property tests for FreshSymmetryTracker, RelabelTelemetry, and stage forwarding."""
from __future__ import annotations

import pytest

from schur.cost import count
from schur.protocol import generate_trace
from schur.router import replay
from schur.router_dynamic import LeaveInPlace
from schur.router_skip import SkipDetermined
from schur.swap_test import BEST
from schur.symmetry import FreshSymmetryTracker, canonical_pair
from schur.telemetry import PHASES, RelabelTelemetry, normalize_phase
from schur.types import Stage, SwapTest

TOTAL_KEYS = (
    "fresh_created_total",
    "fresh_invalidated_overlap",
    "fresh_overwritten_same_pair",
    "fresh_invalidated_external",
    "fresh_surviving_at_end",
    "relabel_opportunities_total",
    "relabel_accepted_total",
    "cost_saved_immediate_total",
    "cnot_saved_immediate_total",
    "active_fresh_sum",
    "active_fresh_steps",
    "mean_active_fresh",
    "lifetime_count",
    "lifetime_mean",
    "lifetime_median",
    "lifetime_max",
)

PHASE_BASE_KEYS = (
    "fresh_created",
    "fresh_invalidated_overlap",
    "fresh_overwritten_same_pair",
    "fresh_invalidated_external",
    "relabel_opportunities",
    "relabel_accepted",
    "cost_saved_immediate",
    "cnot_saved_immediate",
)


def _assert_disjoint(fresh: set[tuple[int, int]]) -> None:
    seen: set[int] = set()
    for a, b in fresh:
        assert a < b
        assert a not in seen and b not in seen
        seen.add(a)
        seen.add(b)


def test_canonical_pair_and_normalize_phase():
    assert canonical_pair(3, 1) == (1, 3)
    assert canonical_pair(1, 3) == (1, 3)
    assert normalize_phase(Stage.GROW_K1) == "grow_k1"
    assert normalize_phase(Stage.CERTIFY) == "certify"
    assert normalize_phase(Stage.RECOVER) == "recover"
    assert normalize_phase("certify") == "certify"
    assert normalize_phase(None) == "unknown"
    assert normalize_phase("bogus") == "unknown"


@pytest.mark.parametrize("n, seeds", [(4, range(30)), (6, range(20))])
def test_tracker_invariants_on_50_random_faithful_traces(n: int, seeds: range):
    for seed in seeds:
        _, events = generate_trace(n, 0.1, seed, mode="faithful")
        tracker = FreshSymmetryTracker()
        telemetry = RelabelTelemetry()
        for event in events:
            if not isinstance(event, SwapTest):
                continue
            i, j = event.pair
            prev_fresh = set(tracker.fresh)
            prev_size = len(prev_fresh)
            cands = tracker.candidates_for(i, j)
            assert all(len({i, j} & set(p)) == 1 for p in cands)
            stats = tracker.record_swap_test(i, j, event.stage)
            delta = len(tracker.fresh) - prev_size
            assert stats["created"] - stats["overlap_evicted"] - stats["overwritten_same"] == delta
            assert canonical_pair(i, j) in tracker.fresh
            _assert_disjoint(tracker.fresh)
            telemetry.record_swap_test(i, j, event.stage, prev_fresh, stats)
        telemetry.finalize(tracker.fresh)
        flat = telemetry.to_flat_dict()
        assert (
            flat["fresh_created_total"]
            - flat["fresh_invalidated_overlap"]
            - flat["fresh_overwritten_same_pair"]
            - flat["fresh_invalidated_external"]
            == flat["fresh_surviving_at_end"]
        )
        assert flat["lifetime_count"] == flat["fresh_created_total"]


def test_tracker_invalidate_direct():
    tracker = FreshSymmetryTracker()
    tracker.record_swap_test(0, 1)
    tracker.record_swap_test(2, 3)
    tracker.record_swap_test(4, 5)
    assert tracker.fresh == {(0, 1), (2, 3), (4, 5)}

    before = len(tracker.fresh)
    evicted = tracker.invalidate([1, 4])
    assert evicted == 2
    assert len(tracker.fresh) - before == -evicted
    assert tracker.fresh == {(2, 3)}
    _assert_disjoint(tracker.fresh)

    assert tracker.invalidate([0, 1]) == 0
    assert tracker.fresh == {(2, 3)}


@pytest.mark.parametrize("n, seed", [(4, s) for s in range(5)] + [(6, s) for s in range(5)])
@pytest.mark.parametrize("moves", [False, True])
@pytest.mark.parametrize("line_up", [False, True])
def test_exact_cnot_parity_with_and_without_telemetry(n: int, seed: int, moves: bool, line_up: bool):
    _, events = generate_trace(n, 0.1, seed, mode="faithful")
    r_plain = LeaveInPlace(n, BEST, "grid", relabel=True, moves=moves, line_up=line_up)
    r_tel = LeaveInPlace(n, BEST, "grid", relabel=True, moves=moves, line_up=line_up, telemetry=RelabelTelemetry())

    s_plain = replay(events, r_plain)
    s_tel = replay(events, r_tel)

    assert count(s_tel) == count(s_plain)
    assert s_tel.macros == s_plain.macros
    assert r_tel.fresh == r_plain.fresh

    flat = r_tel.telemetry.to_flat_dict()
    assert flat["relabel_accepted_total"] <= flat["relabel_opportunities_total"]
    assert (
        flat["fresh_created_total"]
        - flat["fresh_invalidated_overlap"]
        - flat["fresh_overwritten_same_pair"]
        - flat["fresh_invalidated_external"]
        == flat["fresh_surviving_at_end"]
    )
    assert flat["fresh_surviving_at_end"] == len(r_tel.fresh)
    assert flat["lifetime_count"] == flat["fresh_created_total"]
    assert flat["active_fresh_steps"] == sum(1 for e in events if isinstance(e, SwapTest))

    for base in PHASE_BASE_KEYS:
        total_key = f"{base}_total" if base not in ("fresh_invalidated_overlap", "fresh_overwritten_same_pair", "fresh_invalidated_external") else base
        assert sum(flat[f"{base}_{p}"] for p in PHASES) == flat[total_key]

    if not line_up:
        assert flat["cost_saved_immediate_total"] >= flat["relabel_accepted_total"]
        assert flat["cnot_saved_immediate_total"] >= 0


def test_cnot_saved_immediate_matches_exact_delta():
    router_tel = LeaveInPlace(3, BEST, "line", relabel=True, moves=True, telemetry=RelabelTelemetry())
    router_tel.swap_test(0, 1)

    no_relabel = LeaveInPlace(3, BEST, "line", relabel=False, moves=True)
    no_relabel.swap_test(0, 1)
    before_no_rel = count(no_relabel.schedule)["cnot_routing"]
    no_relabel.swap_test(0, 2)
    base_routing_cnots = count(no_relabel.schedule)["cnot_routing"] - before_no_rel

    before_tel = count(router_tel.schedule)["cnot_routing"]
    router_tel.on_swap_test_stage(Stage.CERTIFY)
    router_tel.swap_test(0, 2)
    rel_routing_cnots = count(router_tel.schedule)["cnot_routing"] - before_tel
    router_tel.finish()

    assert rel_routing_cnots == 0
    assert router_tel.telemetry.cnot_saved_immediate["certify"] == base_routing_cnots
    assert router_tel.telemetry.relabel_accepted["certify"] == 1
    assert router_tel.telemetry.relabel_opportunities["certify"] == 1


def test_conservation_with_external_invalidation_and_exact_lifetimes():
    tracker = FreshSymmetryTracker()
    tel = RelabelTelemetry()

    def do_test(i: int, j: int, stage: Stage) -> None:
        prev = set(tracker.fresh)
        stats = tracker.record_swap_test(i, j, stage)
        tel.record_swap_test(i, j, stage, prev, stats)

    do_test(0, 1, Stage.GROW_K1)
    do_test(2, 3, Stage.CERTIFY)
    do_test(1, 0, Stage.CERTIFY)
    do_test(1, 2, Stage.RECOVER)
    do_test(3, 4, Stage.GROW_K1)
    evicted = [p for p in tracker.fresh if 1 in p or 2 in p]
    count_evicted = tracker.invalidate([1])
    assert count_evicted == len(evicted) == 1
    tel.record_external_invalidation(evicted, phase=Stage.RECOVER)
    tel.record_external_invalidation([(0, 1), (evicted[0][1], evicted[0][0])], phase=Stage.RECOVER)

    tel.finalize(tracker.fresh)
    tel.finalize(tracker.fresh)

    assert tel.lifetime_samples == [1, 0, 1, 1, 0]
    flat = tel.to_flat_dict(prefix="r_")
    for k in TOTAL_KEYS:
        assert f"r_{k}" in flat
    for base in PHASE_BASE_KEYS:
        for p in PHASES:
            assert f"r_{base}_{p}" in flat

    assert flat["r_fresh_created_total"] == 5
    assert flat["r_fresh_invalidated_overlap"] == 2
    assert flat["r_fresh_overwritten_same_pair"] == 1
    assert flat["r_fresh_invalidated_external"] == 1
    assert flat["r_fresh_surviving_at_end"] == 1
    assert (
        flat["r_fresh_created_total"]
        - flat["r_fresh_invalidated_overlap"]
        - flat["r_fresh_overwritten_same_pair"]
        - flat["r_fresh_invalidated_external"]
        == flat["r_fresh_surviving_at_end"]
    )
    assert flat["r_lifetime_count"] == 5
    assert flat["r_lifetime_max"] == 1
    assert flat["r_lifetime_median"] == 1


def test_router_fresh_setter_and_getter_compat():
    class NeverForgets(LeaveInPlace):
        def swap_test(self, i, j):
            stale = set(self.fresh)
            macro = super().swap_test(i, j)
            self.fresh |= stale
            return macro

    router = NeverForgets(4, BEST, "line", relabel=True)
    router.swap_test(0, 1)
    assert router.fresh == {(0, 1)}
    router.swap_test(1, 2)
    assert router.fresh == {(0, 1), (1, 2)}
    router.fresh = {(2, 3)}
    assert router.fresh == {(2, 3)}


def test_skip_determined_stage_forwarding_and_no_stale_stage():
    tel = RelabelTelemetry()
    inner = LeaveInPlace(3, BEST, "line", relabel=True, telemetry=tel)
    router = SkipDetermined(inner)

    router.on_swap_test_stage(Stage.GROW_K1)
    router.swap_test(0, 1)
    router.observe(True)

    router.on_swap_test_stage(Stage.RECOVER)
    assert router.swap_test(1, 0) is True
    router.observe(True)
    assert tel.fresh_created["grow_k1"] == 1
    assert tel.fresh_created["recover"] == 0
    assert tel.active_fresh_steps == 1

    inner.on_swap_test_stage(Stage.RECOVER)
    router.swap_test(0, 2)
    router.observe(False)
    router.finish()

    assert tel.fresh_created["recover"] == 0
    assert tel.fresh_created["unknown"] == 1
    assert tel.active_fresh_steps == 2
    assert tel.fresh_surviving_at_end == 1
    assert tel.relabel_accepted["unknown"] == 1
    assert inner._current_stage is None
    assert router._pending_stage is None
