"""LeaveInPlace(relabel=True): gate-free relabels of fresh pairs, checked by the validator and the qubit simulation."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402

from schur.circuit_sim import ContractError, haar, run_physical  # noqa: E402
from schur.cost import count  # noqa: E402
from schur.protocol import DEFAULT_SPECTRUM, generate_trace  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.router import tested_pairs as pairs_of  # noqa: E402
from schur.router_dynamic import LeaveInPlace  # noqa: E402
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.swap_test import BEST  # noqa: E402
from schur.validator import validate  # noqa: E402

MANIFEST = json.loads((Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())
U = haar(99)


def test_chain_ends_become_neighbors_by_relabel():
    router = LeaveInPlace(3, BEST, "line", relabel=True)
    router.swap_test(0, 1)
    before = len(router.schedule.macros)
    router.swap_test(0, 2)
    kinds = [m.kind for m in router.schedule.macros[before:]]
    assert kinds == ["relabel", "swap_test"]
    assert router.schedule.macros[before].test == (0, 1)
    assert router.fresh == {(0, 2)}


def test_without_relabel_the_chain_ends_need_routing():
    router = LeaveInPlace(3, BEST, "line")
    router.swap_test(0, 1)
    before = len(router.schedule.macros)
    router.swap_test(0, 2)
    kinds = [m.kind for m in router.schedule.macros[before:]]
    assert "relabel" not in kinds and "swap" in kinds
    assert router.state_key() == ()


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n, seed", [(3, 0), (5, 1), (6, 0), (8, 2)])
def test_replayed_schedule_validates(n, seed, layout):
    events = generate_trace(n, 0.1, seed)[1]
    router = LeaveInPlace(n, BEST, layout, relabel=True)
    schedule = replay(events, router)
    result = validate(schedule, pairs_of(events), MANIFEST)
    assert result.ok, result.errors[:3]
    assert result.final_home == {q: router.home(q) for q in range(n)}
    assert count(schedule)["cnot_encoding"] == len(pairs_of(events)) * 16


def test_skipped_test_keeps_the_inner_fresh_record():
    inner = LeaveInPlace(3, BEST, "line", relabel=True)
    router = SkipDetermined(inner)
    router.swap_test(0, 1)
    router.observe(True)
    assert router.swap_test(1, 0) is True
    router.observe(True)
    assert inner.fresh == {(0, 1)}
    before = len(inner.schedule.macros)
    router.swap_test(0, 2)
    assert [m.kind for m in inner.schedule.macros[before:]] == ["relabel", "swap_test"]


@pytest.mark.parametrize("n, seed", [(4, 0), (6, 1)])
def test_skip_and_relabel_validate_against_the_undetermined_tests(n, seed):
    events = generate_trace(n, 0.1, seed)[1]
    schedule = replay(events, SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", "grid", relabel=True)))
    expected = [p for p, skip in zip(pairs_of(events), determined_flags(events)) if not skip]
    assert any(m.kind == "relabel" for m in schedule.macros)
    assert validate(schedule, expected, MANIFEST).ok


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n, seed", [(3, 0), (4, 2)])
def test_relabels_keep_the_physical_state(n, seed, layout):
    r = run_physical(n, 0.1, seed, lambda n: LeaveInPlace(n, BEST, layout, relabel=True), DEFAULT_SPECTRUM, U)
    assert r.ok, r


class NeverForgets(LeaveInPlace):
    """Broken: a pair stays fresh after one of its qutrits is tested with a third."""

    def swap_test(self, i, j):
        stale = set(self.fresh)
        macro = super().swap_test(i, j)
        self.fresh |= stale
        return macro


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_relabel_of_a_stale_pair_fails_the_physical_check(seed):
    events = generate_trace(4, 0.1, seed)[1]
    schedule = replay(events, NeverForgets(4, BEST, "line", relabel=True))
    assert not validate(schedule, pairs_of(events), MANIFEST).ok
    try:
        r = run_physical(4, 0.1, seed, lambda n: NeverForgets(n, BEST, "line", relabel=True), DEFAULT_SPECTRUM, U)
    except ContractError:
        return
    assert not r.ok
