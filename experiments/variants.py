"""Router variants the benchmark can run. One line per variant.

`factory(n, layout)` returns a schur.router.Router; layout is "grid" or "line".
`skips_determined` says the variant does not execute SWAP tests whose outcome is
already certain; the benchmark then checks that it skipped exactly those.
`relabels` says the variant may emit gate-free relabel macros; the model check then
tracks which pairs are fresh and gives that record to the validator.
`model_checked=False` keeps a variant out of the grid-router model check and the
physical simulation in scripts/verify_all.py. It is set for variants that differ from a
checked one by the SWAP-test template alone, and for intermediate stacks whose every
feature is checked alone and again in the final stack. The benchmark still validates
every schedule of every variant. Checked today: the baseline, one variant per feature
(moves, skip, leave in place, layering, relabel, teleport), and the final stacks FINAL_A,
FINAL_B, and FINAL_B_DEPTH.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from schur.router_baseline import BaselineStatic
from schur.router_dynamic import LeaveInPlace
from schur.router_parallel import Parallelized
from schur.router_skip import SkipDetermined
from schur.router_teleport import Teleported
from schur.swap_test import BASELINE


@dataclass(frozen=True)
class Variant:
    factory: Callable
    skips_determined: bool = False
    note: str = ""
    model_checked: bool = True
    relabels: bool = False


VARIANTS: dict[str, Variant] = {
    "baseline_static": Variant(
        lambda n, layout: BaselineStatic(n, layout=layout),
        note="static home layout, fredkin_naive template, route in and restore for every test",
    ),
    "baseline_best_template": Variant(
        lambda n, layout: BaselineStatic(n, "parity_mbu", layout),
        note="baseline_static with parity_mbu, pinned (the cheapest-CNOT template when this variant was frozen)",
        model_checked=False,
    ),
    "baseline_parity_mbu_aligned": Variant(
        lambda n, layout: BaselineStatic(n, "parity_mbu_aligned", layout),
        note="baseline_static with parity_mbu_aligned: parity_mbu with CX layers aligned (CNOT depth 11, not 14)",
        model_checked=False,
    ),
    "moves_naive": Variant(
        lambda n, layout: BaselineStatic(n, layout=layout, moves=True),
        note="baseline_static, but an exchange with a free (|0>) site is a 2-CNOT move",
        model_checked=False,
    ),
    "moves_best": Variant(
        lambda n, layout: BaselineStatic(n, "parity_mbu", layout, moves=True),
        note="baseline_best_template, but an exchange with a free (|0>) site is a 2-CNOT move",
    ),
    "skip_naive": Variant(
        lambda n, layout: SkipDetermined(BaselineStatic(n, BASELINE, layout)),
        skips_determined=True,
        note="baseline_static that does not execute a test whose outcome is already certain",
        model_checked=False,
    ),
    "skip_best": Variant(
        lambda n, layout: SkipDetermined(BaselineStatic(n, "parity_mbu", layout)),
        skips_determined=True,
        note="baseline_best_template that does not execute a test whose outcome is already certain",
    ),
    "stack_a1": Variant(
        lambda n, layout: SkipDetermined(BaselineStatic(n, "parity_mbu_aligned", layout, moves=True)),
        skips_determined=True,
        note="kept steps stacked: A01 template, B02 aligned layers, A04 moves, A02 skip determined tests",
        model_checked=False,
    ),
    "inplace_naive": Variant(
        lambda n, layout: LeaveInPlace(n, BASELINE, layout),
        note="leave each pair where its test put it, track the layout classically, fredkin_naive template",
        model_checked=False,
    ),
    "inplace_best": Variant(
        lambda n, layout: LeaveInPlace(n, "parity_mbu", layout),
        note="inplace_naive with the cheapest verified SWAP-test template",
    ),
    "stack_a2": Variant(
        lambda n, layout: SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout)),
        skips_determined=True,
        note="stack_a1 with the leave-in-place router instead of restore-after-every-test (no moves yet)",
        model_checked=False,
    ),
    "parallel_naive": Variant(
        lambda n, layout: Parallelized(BaselineStatic(n, layout=layout)),
        note="baseline_static re-timed as soon as possible: same gates, each macro starts once its sites and the causal floor allow",
        model_checked=False,
    ),
    "parallel_best": Variant(
        lambda n, layout: Parallelized(BaselineStatic(n, "parity_mbu", layout)),
        note="baseline_best_template re-timed as soon as possible",
    ),
    "stack_b1": Variant(
        lambda n, layout: Parallelized(SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout))),
        skips_determined=True,
        note="stack_a2 with as-soon-as-possible layering of macros (same gates, lower depth)",
        model_checked=False,
    ),
    "relabel_best": Variant(
        lambda n, layout: LeaveInPlace(n, "parity_mbu", layout, relabel=True),
        note="inplace_best that exchanges the names of a just-tested pair when that shortens the next gather",
        relabels=True,
    ),
    "stack_a3": Variant(
        lambda n, layout: SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True)),
        skips_determined=True,
        note="stack_a2 with free relabels of a just-tested pair",
        relabels=True,
        model_checked=False,
    ),
    "stack_b2": Variant(
        lambda n, layout: Parallelized(SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True))),
        skips_determined=True,
        note="stack_a3 with as-soon-as-possible layering",
        relabels=True,
        model_checked=False,
    ),
    "inplace_moves": Variant(
        lambda n, layout: LeaveInPlace(n, "parity_mbu", layout, moves=True),
        note="inplace_best, but an exchange with a free (|0>) site is a 2-CNOT move",
        model_checked=False,
    ),
    "stack_a2m": Variant(
        lambda n, layout: SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, moves=True)),
        skips_determined=True,
        note="stack_a2 with moves only (no cost-aware planner), to attribute A06",
        model_checked=False,
    ),
    "stack_a4": Variant(
        lambda n, layout: SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True)),
        skips_determined=True,
        note="stack_a3 with 2-CNOT moves onto free sites",
        relabels=True,
        model_checked=False,
    ),
    "stack_b3": Variant(
        lambda n, layout: Parallelized(
            SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True))
        ),
        skips_determined=True,
        note="stack_a4 with as-soon-as-possible layering",
        relabels=True,
        model_checked=False,
    ),
    "stack_a5": Variant(
        lambda n, layout: SkipDetermined(
            LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True)
        ),
        skips_determined=True,
        note="stack_a4 that keeps a k = 2 call's three qutrits in a line, so its later tests need no routing",
        relabels=True,
        model_checked=False,
    ),
    "stack_a5_fredkin": Variant(
        lambda n, layout: SkipDetermined(
            LeaveInPlace(n, BASELINE, layout, relabel=True, moves=True, line_up=True)
        ),
        skips_determined=True,
        note="stack_a5 with the fredkin_naive template: routing steps only, as many measurements as skip_naive",
        relabels=True,
        model_checked=False,
    ),
    "stack_b4": Variant(
        lambda n, layout: Parallelized(
            SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True))
        ),
        skips_determined=True,
        note="stack_a5 with as-soon-as-possible layering",
        relabels=True,
        model_checked=False,
    ),
    "parallel_moves_best": Variant(
        lambda n, layout: Parallelized(BaselineStatic(n, "parity_mbu", layout, moves=True)),
        note="moves_best re-timed as soon as possible (the reference for parallel_teleport_moves_best)",
        model_checked=False,
    ),
    "teleport_moves_best": Variant(
        lambda n, layout: Teleported(BaselineStatic(n, "parity_mbu", layout, moves=True)),
        note="moves_best, but a run of 2 or more moves of one token along free sites is one measurement-based teleport",
    ),
    "teleport1_moves_best": Variant(
        lambda n, layout: Teleported(BaselineStatic(n, "parity_mbu", layout, moves=True), min_free=1),
        note="teleport_moves_best, and a single move is also measurement-based (1 CNOT instead of 2)",
        model_checked=False,
    ),
    "parallel_teleport_moves_best": Variant(
        lambda n, layout: Parallelized(Teleported(BaselineStatic(n, "parity_mbu", layout, moves=True))),
        note="teleport_moves_best re-timed as soon as possible",
        model_checked=False,
    ),
    "stack_a6": Variant(
        lambda n, layout: SkipDetermined(Teleported(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True))),
        skips_determined=True,
        note="stack_a5 with corridors of 2 or more moves replaced by measurement-based teleports",
        relabels=True,
    ),
    "stack_a6t1": Variant(
        lambda n, layout: SkipDetermined(Teleported(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True), min_free=1)),
        skips_determined=True,
        note="stack_a5 with every move onto a free site measurement-based (1 CNOT, 1 measurement, feedforward)",
        relabels=True,
        model_checked=False,
    ),
    "stack_b6": Variant(
        lambda n, layout: Parallelized(SkipDetermined(Teleported(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True)))),
        skips_determined=True,
        note="stack_a6 with as-soon-as-possible layering",
        relabels=True,
    ),
    "stack_b6t1": Variant(
        lambda n, layout: Parallelized(SkipDetermined(Teleported(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True), min_free=1))),
        skips_determined=True,
        note="stack_a6t1 with as-soon-as-possible layering",
        relabels=True,
        model_checked=False,
    ),
    "stack_a6_margolus": Variant(
        lambda n, layout: SkipDetermined(
            Teleported(LeaveInPlace(n, "parity_margolus", layout, relabel=True, moves=True, line_up=True))
        ),
        skips_determined=True,
        note="stack_a6 with parity_margolus: 1 more CNOT per test, 2 fewer measurements and no conditioned CNOT",
        relabels=True,
        model_checked=False,
    ),
    "stack_a4_parity_square": Variant(
        lambda n, layout: SkipDetermined(LeaveInPlace(n, "parity_square", layout, relabel=True, moves=True)),
        skips_determined=True,
        note="stack_a4 with the parity_square template (data square tile, 16 CNOTs, CNOT depth 9)",
        relabels=True,
        model_checked=False,
    ),
    "stack_b3_parity_square": Variant(
        lambda n, layout: Parallelized(
            SkipDetermined(LeaveInPlace(n, "parity_square", layout, relabel=True, moves=True))
        ),
        skips_determined=True,
        note="stack_b3 with the parity_square template",
        relabels=True,
        model_checked=False,
    ),
    "stack_a7": Variant(
        lambda n, layout: SkipDetermined(Teleported(LeaveInPlace(n, "parity_square", layout, relabel=True, moves=True, line_up=True))),
        skips_determined=True,
        note="stack_a6 with the parity_square template (16 CNOTs, CNOT depth 9, data-square tile)",
        relabels=True,
        model_checked=False,
    ),
    "stack_b7": Variant(
        lambda n, layout: Parallelized(SkipDetermined(Teleported(LeaveInPlace(n, "parity_square", layout, relabel=True, moves=True, line_up=True)))),
        skips_determined=True,
        note="stack_b6 with the parity_square template",
        relabels=True,
    ),
}

FINAL_A = "stack_a6"
FINAL_B = "stack_b6"
# The depth-optimized alternative: 6.0% more CNOTs than FINAL_B for 7.2% less CNOT depth.
FINAL_B_DEPTH = "stack_b7"


def baseline_router(n):
    return VARIANTS["baseline_static"].factory(n, "grid")


def final_a_router(n):
    return VARIANTS[FINAL_A].factory(n, "grid")
