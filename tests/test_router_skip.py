"""SkipDetermined: it skips exactly the tests the benchmark's rule marks, and skipping is exact."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402

from schur.circuit_sim import ContractError, haar, run_physical  # noqa: E402
from schur.protocol import generate_trace  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.router_baseline import BaselineStatic  # noqa: E402
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.types import SwapTest  # noqa: E402


class Recording(SkipDetermined):
    def __init__(self, inner):
        super().__init__(inner)
        self.skips = []

    def swap_test(self, i, j):
        result = super().swap_test(i, j)
        self.skips.append(isinstance(result, bool))
        return result


class WrongOutcome(SkipDetermined):
    def swap_test(self, i, j):
        result = super().swap_test(i, j)
        return (not result) if isinstance(result, bool) else result


@pytest.mark.parametrize("n", [3, 4, 5, 6])
def test_skips_exactly_the_determined_tests(n):
    for seed in (0, 1, 2):
        _, events = generate_trace(n, 0.1, seed)
        router = Recording(BaselineStatic(n))
        schedule = replay(events, router)
        flags = determined_flags(events)
        assert router.skips == flags
        executed = [m.test for m in schedule.macros if m.kind == "swap_test"]
        tests = [e.pair for e in events if isinstance(e, SwapTest)]
        assert executed == [p for p, skip in zip(tests, flags) if not skip]
        assert any(flags)


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n", [2, 3, 4])
def test_physical_run_with_skips_matches_abstract_run(n, layout):
    for seed in (0, 1):
        for u in (None, haar(7)):
            run = run_physical(n, 0.1, seed, lambda m: SkipDetermined(BaselineStatic(m, layout=layout)), unitary=u)
            assert run.trace_equal
            assert run.min_fidelity > 1 - 1e-12
            assert run.max_leakage < 1e-12


def test_wrong_skipped_outcome_is_a_contract_error():
    with pytest.raises(ContractError, match="router skipped test"):
        run_physical(4, 0.1, 0, lambda m: WrongOutcome(BaselineStatic(m)), unitary=haar(7))


def test_replay_rejects_a_skipped_test_reported_with_the_wrong_outcome():
    import pytest

    from schur.protocol import generate_trace
    from schur.router import replay
    from schur.router_baseline import BaselineStatic
    from schur.router_skip import SkipDetermined

    class Inverts(SkipDetermined):
        def swap_test(self, i, j):
            result = super().swap_test(i, j)
            return (not result) if isinstance(result, bool) else result

    _, trace = generate_trace(4, 0.1, 1)
    replay(trace, SkipDetermined(BaselineStatic(4)))
    with pytest.raises(ValueError, match="reported"):
        replay(trace, Inverts(BaselineStatic(4)))
