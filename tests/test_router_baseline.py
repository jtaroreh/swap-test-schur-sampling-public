import json
from pathlib import Path

import pytest

from schur.cost import count
from schur.protocol import generate_trace
from schur import router as router_api
from schur.grid import Occupancy
from schur.router_baseline import BaselineStatic, baseline_static, exchange_macro, move_macro, swap_macro
from schur.swap_test import BASELINE, TEMPLATES
from schur.types import Layout, Schedule, SwapTest
from schur.validator import validate

MANIFEST = Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json"
MANIFEST_DATA = json.loads(MANIFEST.read_text())
MANIFEST_TEMPLATES = [t["name"] for t in MANIFEST_DATA["templates"]]
# Every manifest template at n <= 4, the baseline template only at n = 5, 6: the validator
# needs about 10 ms per SWAP test on a loaded machine, and n = 6 traces hold about 1400 tests.
CASES = [
    (n, seed, template)
    for n, seeds in {2: (0, 1, 2), 3: (0, 1), 4: (0,)}.items()
    for seed in seeds
    for template in MANIFEST_TEMPLATES
] + [(5, 0, BASELINE), (6, 0, BASELINE)]
TRACES = {}


def trace(n, seed):
    if (n, seed) not in TRACES:
        TRACES[(n, seed)] = generate_trace(n, eps=0.1, seed=seed)[1]
    return TRACES[(n, seed)]


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n, seed, template", CASES)
def test_replayed_schedule_validates_and_counts(n, seed, template, layout):
    events = trace(n, seed)
    router = baseline_static(n, template, layout)
    schedule = router_api.replay(events, router)
    result = validate(schedule, router_api.tested_pairs(events), MANIFEST_DATA)
    assert result.ok, result.errors[:5]
    assert result.final_home == schedule.initial.home
    tests = sum(isinstance(e, SwapTest) for e in events)
    cost = count(schedule)
    assert cost["swap_test_count"] == tests
    assert cost["cnot_encoding"] == tests * TEMPLATES[template].cnot_count
    assert cost["qubit_count"] <= 4 * n


@pytest.mark.parametrize("layout", ["grid", "line"])
def test_home_layout_is_restored_after_every_test(layout):
    router = BaselineStatic(4, BASELINE, layout)
    home = dict(router.schedule.initial.home)
    for i, j in [(0, 3), (2, 1), (3, 0), (1, 2)]:
        macro = router.swap_test(i, j)
        assert macro.kind == "swap_test" and macro.test == (i, j)
        assert {q: router.home(q) for q in home} == home


def test_macros_run_one_after_another():
    events = trace(3, 0)
    schedule = router_api.replay(events, BaselineStatic(3))
    t = 0
    for m in schedule.macros:
        assert m.start == t
        t += len(m.layers)


def test_a_one_row_line_is_not_used():
    assert BaselineStatic(3, BASELINE, "line").schedule.initial.rows == 2


def test_exchange_macro_moves_only_onto_a_free_site():
    occ = Occupancy(Layout(1, 4, {0: ((0, 0), (0, 1))}))
    assert exchange_macro(occ, (0, 1), (0, 2), 5) == move_macro((0, 1), (0, 2), 5)
    assert exchange_macro(occ, (0, 2), (0, 1), 5) == move_macro((0, 1), (0, 2), 5)
    assert exchange_macro(occ, (0, 0), (0, 1), 5) == swap_macro((0, 0), (0, 1), 5)


@pytest.mark.parametrize("template", sorted(TEMPLATES))
@pytest.mark.parametrize("layout", ["grid", "line"])
def test_moves_change_only_the_free_site_exchanges(template, layout):
    events = trace(4, 0)
    plain = router_api.replay(events, BaselineStatic(4, template, layout)).macros
    moved = router_api.replay(events, BaselineStatic(4, template, layout, moves=True)).macros
    sites = lambda m: {s for layer in m.layers for g in layer for s in g.sites}
    assert len(plain) == len(moved)
    assert any(m.kind == "move" for m in moved)
    for a, b in zip(plain, moved):
        assert a.kind == b.kind or (a.kind, b.kind) == ("swap", "move")
        assert (a.test, sites(a)) == (b.test, sites(b))
    schedule = Schedule(BaselineStatic(4, template, layout).schedule.initial, moved)
    result = validate(schedule, router_api.tested_pairs(events), MANIFEST_DATA)
    assert result.ok, result.errors[:5]
