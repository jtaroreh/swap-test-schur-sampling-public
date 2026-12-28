import json
from pathlib import Path

import pytest

from schur import router as router_api
from schur.cost import count
from schur.protocol import generate_trace
from schur.router_dynamic import LeaveInPlace
from schur.swap_test import BASELINE, BEST, TEMPLATES
from schur.types import SwapTest, Tag
from schur.validator import validate

MANIFEST = json.loads((Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("template", [BASELINE, BEST])
@pytest.mark.parametrize("n, seed", [(3, 0), (4, 1), (5, 0)])
def test_replayed_schedule_validates_with_unchanged_encoding(n, seed, template, layout):
    events = generate_trace(n, eps=0.1, seed=seed)[1]
    router = LeaveInPlace(n, template, layout)
    schedule = router_api.replay(events, router)
    result = validate(schedule, router_api.tested_pairs(events), MANIFEST)
    assert result.ok, result.errors[:5]
    assert result.final_home == {q: router.home(q) for q in range(n)}
    tests = sum(isinstance(e, SwapTest) for e in events)
    assert count(schedule)["cnot_encoding"] == tests * TEMPLATES[template].cnot_count


@pytest.mark.parametrize("layout", ["grid", "line"])
def test_repeated_pair_needs_no_routing(layout):
    router = LeaveInPlace(4, BEST, layout)
    router.swap_test(0, 3)
    before = len(router.schedule.macros)
    router.swap_test(3, 0)
    assert [m.tag for m in router.schedule.macros[before:]] == [Tag.ENCODING]


def test_every_qutrit_intact_after_each_test():
    router = LeaveInPlace(6, BASELINE, "grid")
    for i, j in [(0, 5), (2, 4), (1, 3), (5, 2), (0, 4)]:
        router.swap_test(i, j)
        assert all(router.occ.is_intact(q) for q in range(6))


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n, seed", [(4, 1), (6, 0)])
def test_moves_schedule_validates_and_uses_moves(n, seed, layout):
    events = generate_trace(n, eps=0.1, seed=seed)[1]
    router = LeaveInPlace(n, BEST, layout, moves=True)
    schedule = router_api.replay(events, router)
    result = validate(schedule, router_api.tested_pairs(events), MANIFEST)
    assert result.ok, result.errors[:5]
    assert result.final_home == {q: router.home(q) for q in range(n)}
    kinds = {m.kind for m in schedule.macros if m.tag == Tag.ROUTING}
    assert "move" in kinds



def test_the_prefix_check_holds_a_site_until_the_earlier_macro_ends():
    """A site with no more gates inside a running macro is still held by it, as in the validator."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "verification" / "grid_router"))
    import verify
    from schur.types import Gate, Macro, Tag

    a, b, c = (0, 0), (0, 1), (0, 2)
    long = Macro("swap_test", Tag.ENCODING, 0, ((Gate("cx", (a, b)),), (Gate("h", (c,)),), (Gate("h", (c,)),)))
    early = Macro("swap", Tag.ROUTING, 1, ((Gate("cx", (a, b)),), (Gate("cx", (b, a)),), (Gate("cx", (a, b)),)))
    late = Macro("swap", Tag.ROUTING, 3, early.layers)
    assert verify.prefix_errors([long], [early], {})
    assert not verify.prefix_errors([long], [late], {})


def test_the_prefix_check_holds_a_relabels_qutrit_sites_until_the_earlier_macro_ends():
    """A relabel names qutrits, not sites. It may not start while a prior macro holds a site of either
    qutrit, the validator's rule, though each half of the schedule validates cleanly on its own."""
    import sys
    from pathlib import Path
    from runpy import run_path

    tests = Path(__file__).resolve().parent
    sys.path.insert(0, str(tests.parent / "verification" / "grid_router"))
    import verify
    from schur.types import Schedule
    from schur.validator import validate

    t = run_path(str(tests / "test_validator.py"))
    swap, man, layout = t["swap"], t["MANIFEST"], t["two_qutrits"]()
    test = t["placed_test"]((0, 1), 0)
    end = len(test.layers)
    # Qutrit 1 steps right and back; the swaps back hold its sites until end + 6.
    prior = [test] + [swap((row, 1), (row, 2), end) for row in (0, 1)] + [swap((row, 2), (row, 1), end + 3) for row in (0, 1)]
    boundary = validate(Schedule(layout, prior), [(0, 1)], man)
    assert boundary.ok

    early = [t["relabel"]((0, 1), end + 4)]
    assert validate(Schedule(layout, early), [], man, [(0, 1)]).ok
    assert not validate(Schedule(layout, prior + early), [(0, 1)], man).ok
    assert verify.prefix_errors(prior, early, boundary.final_home)

    late = [t["relabel"]((0, 1), end + 6)]
    assert validate(Schedule(layout, prior + late), [(0, 1)], man).ok
    assert not verify.prefix_errors(prior, late, boundary.final_home)


def test_the_prefix_check_rejects_a_fragment_macro_timed_before_an_earlier_relabel():
    """A relabel emitted in an earlier transition is a barrier: no later macro may start before it.
    Here the later swaps move qutrit 1 while the relabel names it, which the validator rejects,
    though each half of the schedule validates cleanly on its own."""
    import sys
    from pathlib import Path
    from runpy import run_path

    tests = Path(__file__).resolve().parent
    sys.path.insert(0, str(tests.parent / "verification" / "grid_router"))
    import verify
    from schur.types import Schedule
    from schur.validator import validate

    t = run_path(str(tests / "test_validator.py"))
    swap, man, layout = t["swap"], t["MANIFEST"], t["two_qutrits"]()
    test = t["placed_test"]((0, 1), 0)
    end = len(test.layers)
    prior = [test, t["relabel"]((0, 1), end + 1)]
    boundary = validate(Schedule(layout, prior), [(0, 1)], man)
    assert boundary.ok

    def moves(at):
        return [swap((row, 1), (row, 2), at) for row in (0, 1)] + [swap((row, 2), (row, 1), at + 3) for row in (0, 1)]

    early = moves(end)
    at_boundary = type(layout)(layout.rows, layout.cols, boundary.final_home)
    assert validate(Schedule(at_boundary, early), [], man, [(0, 1)]).ok
    assert not validate(Schedule(layout, prior + early), [(0, 1)], man).ok
    errs = verify.prefix_errors(prior, early, boundary.final_home)
    assert f"transition macro 0 (swap) starts at t={end}, before an earlier relabel at t={end + 1}" in errs

    late = moves(end + 1)
    assert validate(Schedule(layout, prior + late), [(0, 1)], man).ok
    assert not verify.prefix_errors(prior, late, boundary.final_home)
