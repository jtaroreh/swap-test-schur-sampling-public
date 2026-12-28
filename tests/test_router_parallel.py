import json
from dataclasses import replace
from pathlib import Path

import pytest

from schur.cost import count
from schur.protocol import generate_trace
from schur import router as router_api
from schur.router_baseline import BaselineStatic, swap_macro
from schur.router_parallel import Parallelized, outcome_offset
from schur.swap_test import BASELINE, BEST
from schur.validator import validate

MANIFEST = json.loads((Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())
TRACES = {}


def trace(n, seed):
    if (n, seed) not in TRACES:
        TRACES[(n, seed)] = generate_trace(n, eps=0.1, seed=seed)[1]
    return TRACES[(n, seed)]


class ObservedTimes(Parallelized):
    """Records, at each observe, the outcome time of the test and how many macros came before."""

    def __init__(self, inner):
        super().__init__(inner)
        self.observed = []

    def observe(self, antisymmetric):
        self.observed.append((self.pending_test, len(self.schedule.macros)))
        super().observe(antisymmetric)


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("template", [BASELINE, BEST])
@pytest.mark.parametrize("n, seed", [(3, 0), (4, 1)])
def test_same_gates_fewer_layers_and_validates(n, seed, template, layout):
    events = trace(n, seed)
    inner = BaselineStatic(n, template, layout)
    router = Parallelized(inner)
    schedule = router_api.replay(events, router)
    assert [replace(m, start=0) for m in schedule.macros] == [replace(m, start=0) for m in inner.schedule.macros]
    result = validate(schedule, router_api.tested_pairs(events), MANIFEST)
    assert result.ok, result.errors[:3]
    assert result.final_home == {q: router.home(q) for q in range(n)}
    serial, timed = count(inner.schedule), count(schedule)
    assert timed["cnot_total"] == serial["cnot_total"]
    assert timed["serial_cnot_depth"] == serial["cnot_depth"]
    assert timed["cnot_depth"] < serial["cnot_depth"]


@pytest.mark.parametrize("template", [BASELINE, BEST])
def test_no_macro_after_observe_starts_by_the_measurement(template):
    events = trace(4, 1)
    router = ObservedTimes(BaselineStatic(4, template))
    router_api.replay(events, router)
    macros = router.schedule.macros
    assert len(router.observed) == len(router_api.tested_pairs(events))
    for measured, emitted_before in router.observed:
        assert all(m.start > measured for m in macros[emitted_before:])


def test_restore_moves_overlap_the_next_test():
    """Macros emitted before observe(k) are not bound by test k's floor, so some run beside the next gather."""
    events = trace(4, 1)
    router = ObservedTimes(BaselineStatic(4, BEST))
    router_api.replay(events, router)
    macros = router.schedule.macros
    later_starts_before_prior_end = 0
    for (_, emitted_before), (_, next_emitted) in zip(router.observed, router.observed[1:]):
        prior_end = max(m.start + len(m.layers) for m in macros[:emitted_before])
        later_starts_before_prior_end += any(m.start < prior_end for m in macros[emitted_before:next_emitted])
    assert later_starts_before_prior_end > 0


def test_swap_test_list_order_matches_measurement_order():
    router = Parallelized(BaselineStatic(5, BEST))
    schedule = router_api.replay(trace(5, 0), router)
    times = [m.start + outcome_offset(m) for m in schedule.macros if m.kind == "swap_test"]
    assert times == sorted(times)


def test_returns_the_scheduled_macro():
    router = Parallelized(BaselineStatic(3, BEST))
    router.swap_test(0, 1)
    router.observe(False)
    macro = router.swap_test(1, 2)
    assert macro is next(m for m in router.schedule.macros if m.kind == "swap_test" and m.test == (1, 2))


class Skips(BaselineStatic):
    """An inner router that may decline a test: returns False and emits only a move."""

    def swap_test(self, i, j):
        if (i, j) == (0, 2):
            a, b = self.occ.home(0)
            self.schedule.macros.append(swap_macro(a, b, 0))
            self.occ.swap(a, b)
            return False
        return super().swap_test(i, j)


def test_bool_from_inner_passes_through_and_its_macros_are_retimed():
    router = Parallelized(Skips(3, BEST))
    router.swap_test(0, 1)
    router.observe(True)
    floor = router.floor
    assert router.swap_test(0, 2) is False
    assert router.floor == floor
    assert router.schedule.macros[-1].start >= floor
    assert len(router.schedule.macros) == len(router.inner.schedule.macros)


def test_state_key_is_translation_invariant():
    a = Parallelized(BaselineStatic(3, BEST))
    b = Parallelized(BaselineStatic(3, BEST))
    for pair in ((0, 1), (1, 0), (0, 1)):
        a.swap_test(*pair)
        a.observe(False)
    b.swap_test(0, 1)
    b.observe(False)
    assert a.floor > b.floor
    assert a.state_key() == b.state_key()


def test_feedforward_reads_a_bit_measured_earlier():
    router = Parallelized(BaselineStatic(4, BEST))
    schedule = router_api.replay(trace(4, 0), router)
    measured = {g.cbit: m.start + k for m in schedule.macros for k, L in enumerate(m.layers) for g in L if g.cbit is not None}
    for m in schedule.macros:
        for k, layer in enumerate(m.layers):
            for g in layer:
                assert all(measured[c] < m.start + k for c in g.condition)


def test_a_relabel_is_timed_after_its_test_ends():
    """A relabel has no gates, so only rule (e) keeps it after the test that makes it legal."""
    import json
    from pathlib import Path

    from schur.protocol import generate_trace
    from schur.router import replay, tested_pairs
    from schur.router_dynamic import LeaveInPlace
    from schur.router_parallel import Parallelized
    from schur.validator import validate

    manifest = json.loads(
        (Path(__file__).resolve().parent.parent / "verification/qutrit_swap_test/verified_templates.json").read_text()
    )
    relabels = 0
    for seed in range(3):
        _, trace = generate_trace(5, 0.1, seed)
        schedule = replay(trace, Parallelized(LeaveInPlace(5, "parity_mbu", "grid", relabel=True)))
        relabels += sum(m.kind == "relabel" for m in schedule.macros)
        result = validate(schedule, tested_pairs(trace), manifest)
        assert result.ok, result.errors[:3]
    assert relabels > 0
