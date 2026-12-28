"""LeaveInPlace(line_up=True): a k = 2 call's three qutrits end in a line, so its later tests need no routing."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402

from schur.cost import count  # noqa: E402
from schur.protocol import generate_trace  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.router import tested_pairs as pairs_of  # noqa: E402
from schur.router_dynamic import LeaveInPlace  # noqa: E402
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.types import CallStart  # noqa: E402
from schur.validator import validate  # noqa: E402

MANIFEST = json.loads((Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())


def stack(n, layout, line_up):
    return SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=line_up))


def test_line_up_charges_a_k2_call_for_its_third_qutrit():
    events = generate_trace(8, 0.1, 2)[1]
    on, off = (count(replay(events, stack(8, "grid", flag)))["cnot_routing"] for flag in (True, False))
    assert on < off


def test_hints_enter_the_state_key_only_with_line_up():
    for flag in (True, False):
        router = LeaveInPlace(4, "parity_mbu_aligned", "grid", line_up=flag)
        router.on_event(CallStart(0, (0, 1), 2))
        assert (router.state_key() == ((), (0, 1, 2))) == flag


@pytest.mark.parametrize("layout", ["grid", "line"])
@pytest.mark.parametrize("n, seed", [(4, 0), (6, 1), (8, 2)])
def test_replayed_schedule_validates(n, seed, layout):
    events = generate_trace(n, 0.1, seed)[1]
    router = stack(n, layout, True)
    schedule = replay(events, router)
    expected = [p for p, skip in zip(pairs_of(events), determined_flags(events)) if not skip]
    result = validate(schedule, expected, MANIFEST)
    assert result.ok, result.errors[:3]
    assert result.final_home == {q: router.home(q) for q in range(n)}
