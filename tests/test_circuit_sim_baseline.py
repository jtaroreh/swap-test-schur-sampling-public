"""The physical simulator against the real baseline router.

baseline_static appends its restore moves inside swap_test(), so home() already describes
the restored layout while the simulator is still executing the test. This is the case
that the simulator's reference probability must survive.
"""
import pytest

from schur.circuit_sim import run_physical
from schur.router_baseline import BaselineStatic, move_macro
from schur.swap_test import TEMPLATES


@pytest.mark.parametrize("template", sorted(TEMPLATES))
@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n", [2, 3, 4])
def test_baseline_router_matches_abstract_run(n, layout, template):
    for seed in (0, 1):
        run = run_physical(n, 0.1, seed, lambda m: BaselineStatic(m, template, layout))
        assert run.trace_equal
        assert run.min_fidelity > 1 - 1e-12
        assert run.max_leakage < 1e-12


@pytest.mark.parametrize("template", sorted(TEMPLATES))
@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n", [2, 3, 4])
def test_moves_router_matches_abstract_run(n, layout, template):
    for seed in (0, 1):
        run = run_physical(n, 0.1, seed, lambda m: BaselineStatic(m, template, layout, moves=True))
        assert run.trace_equal
        assert run.min_fidelity > 1 - 1e-12
        assert run.max_leakage < 1e-12


class MoveOntoOccupied(BaselineStatic):
    """Uses a 2-CNOT move for every exchange, so some land on a site that holds data, not |0>."""

    def _swap(self, a, b):
        src, dst = (b, a) if self.occ.is_free(a) else (a, b)
        self.occ.swap(a, b)
        self._emit(move_macro(src, dst, self.t))


def test_move_onto_a_site_not_in_zero_breaks_the_state():
    run = run_physical(3, 0.1, 0, lambda m: MoveOntoOccupied(m), check=False)
    assert not run.ok
    assert run.min_fidelity < 0.5 and run.max_leakage > 0.5
