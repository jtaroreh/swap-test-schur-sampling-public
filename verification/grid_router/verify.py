"""Bounded model check and translation validation of every router in routers.ROUTERS.

Usage: .venv/bin/python verification/grid_router/verify.py
Exit 0 iff every check passes for every registered router.

(a) Breadth-first search over the layouts a router can reach, for n = 3, 4 on the grid and
    the line. A state is the router's token layout plus its optional `state_key()`. From each
    state, every request the protocol could issue is one transition, run on a deep copy of
    the real router under a step limit. Its macros must pass the independent validator as a
    schedule fragment that starts from the state's layout, must not reuse a site or a cbit
    that earlier macros still hold, and must leave every qutrit intact.
    For a router that skips determined tests, the state also holds the search's own record
    of the last pair and outcome on each qutrit. A determined test must return that outcome
    as a bool and execute nothing, only that outcome is offered for it, and every other test
    must execute. Any other router must never return a bool.
    For a router that relabels, the state also holds the search's own set of fresh pairs
    (the latest test on both qutrits is a test of that pair), and the validator starts each
    transition from it. Any other router's transitions start from no fresh pair.
(b) Translation validation: real protocol traces replayed through every router and layout
    must pass validator.validate end to end, against the requested tests minus the
    determined ones for a router that skips them.
"""
from __future__ import annotations

import ast
import copy
import itertools
import json
import sys
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from schur.protocol import generate_trace  # noqa: E402
from schur.router import replay, tested_pairs  # noqa: E402
from schur.types import BlockDone, BlockStart, CallEnd, CallStart, Layout, Schedule  # noqa: E402
from schur.validator import validate  # noqa: E402

MANIFEST = json.loads((ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())
BFS_SIZES = (3, 4)
MAX_DEPTH = 12
# A skipping router's state includes what it knows about each qutrit: 505 states at n = 4,
# each with 341 requests. Its n = 4 search is bounded at this depth; n = 3 is exhaustive.
SKIP_MAX_DEPTH = {3: MAX_DEPTH, 4: 2}
# A relabeling router's state includes its fresh pairs; its n = 4 search did not finish in 5 minutes
# exhaustively, so it is bounded like the skipping routers. n = 3 is exhaustive.
RELABEL_MAX_DEPTH = {3: MAX_DEPTH, 4: 2}
# A router that leaves qutrits in place reaches thousands of layouts at n = 4, each with 341
# requests run under a line tracer. Its exhaustive n = 4 search did not finish in 30 minutes,
# so every n = 4 search stops at this depth. A static router has one layout and is still
# exhaustive. n = 3 runs to MAX_DEPTH.
SIZE_MAX_DEPTH = {3: MAX_DEPTH, 4: 2}
# A router that both skips determined tests and relabels (the final stacks) carries the
# product of both kinds of knowledge in its state. Measured for stack_a6 on the grid at n = 3:
# 127 states at depth 2, 533 at depth 3, with CPU time growing about 7 times per level
# (11 s, then 79 s), so depth 12 is out of reach. Its search stops at this depth. Each
# feature alone is still searched to MAX_DEPTH at n = 3.
STACK_MAX_DEPTH = {3: 3, 4: 2}
STEP_LIMIT = 2_000_000
# Hint events carry a call counter that grows without bound. The search sends calls 0 and 1 only.
CALLS = (0, 1)
D = 3
TRACES = [  # (n, seed, spectrum)
    (3, 0, (0.6, 0.3, 0.1)), (3, 1, (0.4, 0.35, 0.25)),
    (4, 1, (0.6, 0.3, 0.1)),
    (5, 0, (0.4, 0.35, 0.25)),
    (6, 1, (0.6, 0.3, 0.1)),
]


class StepLimit(Exception):
    pass


@dataclass(frozen=True)
class Request:
    """`apply(r, certain, skipping)` returns (logical tests it executed, contract errors)."""

    label: str
    apply: Callable
    pair: Optional[tuple] = None
    anti: Optional[bool] = None
    terminal: bool = False


def swap_request(i: int, j: int, anti: bool) -> Request:
    def run(r, certain, skipping):
        result = r.swap_test(i, j)
        if isinstance(result, bool):
            if not skipping:
                return (), [f"swap_test({i}, {j}) returned {result} without executing, but the variant does not skip tests"]
            if certain is None:
                return (), [f"swap_test({i}, {j}) skipped a test whose outcome is not determined"]
            if result != certain:
                return (), [f"swap_test({i}, {j}) skipped with outcome {result}, but the last test of this pair gave {certain}"]
            r.observe(anti)
            return (), []
        if result not in r.schedule.macros:
            raise AssertionError("swap_test returned a macro that is not in the schedule")
        if result.kind != "swap_test" or set(result.test) != {i, j}:
            raise AssertionError(f"swap_test({i}, {j}) returned a {result.kind} macro for test {result.test}")
        r.observe(anti)
        if skipping and certain is not None:
            return ((i, j),), [f"swap_test({i}, {j}) executed a test whose outcome is determined"]
        return ((i, j),), []

    return Request(f"swap_test({i}, {j}) with outcome {'antisymmetric' if anti else 'symmetric'}", run, (i, j), anti)


def hint_request(label: str, fn: Callable, terminal: bool = False) -> Request:
    def run(r, certain, skipping):
        fn(r)
        return (), []

    return Request(label, run, terminal=terminal)


def certain_outcome(know: dict, pair) -> Optional[bool]:
    """The outcome of a test of `pair` if it is determined by the search's record, else None."""
    a, b = (know.get(q) for q in pair)
    return a[1] if a is not None and a == b and a[0] == frozenset(pair) else None


def determined(events) -> list[bool]:
    """Per tested pair: True iff the latest earlier test on each of its qutrits is one and the same test."""
    last: dict[int, int] = {}
    out = []
    for t, (i, j) in enumerate(tested_pairs(events)):
        out.append(i in last and last.get(i) == last.get(j))
        last[i] = last[j] = t
    return out


def requests(n: int) -> list[Request]:
    """Every request the protocol could send, a superset for the hint events.

    Blocks are ordered tuples of distinct qutrits of size at most d = 3 (BJPM26 Algorithm 2,
    BJPM26 (arXiv:2610.02103v1) lines 1074 to 1080). A call starts from a block of at most d - 1 qutrits.
    """
    out = [swap_request(i, j, anti) for i, j in itertools.permutations(range(n), 2) for anti in (False, True)]
    blocks = [b for k in range(1, min(n, D) + 1) for b in itertools.permutations(range(n), k)]
    events = [BlockStart(q) for q in range(n)]
    for call in CALLS:
        events += [CallStart(call, b, c) for b in blocks if len(b) < D for c in range(n) if c not in b]
        events += [CallEnd(call, b, ret) for b in blocks for ret in (None, *range(n)) if ret not in b]
    events += [BlockDone(b) for b in blocks]
    out += [hint_request(f"on_event({e})", lambda r, e=e: r.on_event(e)) for e in events]
    out.append(hint_request("finish()", lambda r: r.finish(), terminal=True))
    return out


def guarded(fn, *args):
    """Run fn under a line-count limit, so an unbounded loop becomes a StepLimit."""
    steps = 0

    def tracer(frame, event, arg):
        nonlocal steps
        steps += 1
        if steps > STEP_LIMIT:
            raise StepLimit(f"no return after {STEP_LIMIT} executed lines")
        return tracer

    sys.settrace(tracer)
    try:
        return fn(*args)
    finally:
        sys.settrace(None)


def layout_of(r, n: int) -> Layout:
    lay = r.schedule.initial
    return Layout(lay.rows, lay.cols, {q: tuple(r.home(q)) for q in range(n)})


def state_key(r, n: int):
    extra = r.state_key() if hasattr(r, "state_key") else ()
    return (tuple(sorted(layout_of(r, n).home.items())), extra)


def adjacent(a, b) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def prefix_errors(prefix, fragment, home) -> list[str]:
    """Check a transition's fragment against the earlier macros (the prefix) at the boundary.

    This is not a replay of the validator, which orders macros by start time and tracks sites at each
    event. For relabels it enforces an emission-order contract that is stricter than whole-schedule
    validation, so it rejects some schedules the validator accepts. The stock routers keep that
    contract: the serial routers emit macros at nondecreasing start times, and `Parallelized`
    preserves per-site emission order and the relabel barrier (it starts a relabel no earlier than
    the end of every earlier macro, and starts no later macro before that relabel). The check does
    not compare SWAP-test outcome times across the boundary, which the validator requires to follow
    list order. It has three parts:

    - A fragment macro holds each of its sites against the prefix: it may not start before a prefix
      macro on that site ends. A cbit the prefix writes may not be written again.
    - A fragment relabel has no gates, so it is held to the sites of its two qutrits in `home`, the
      layout at the boundary, and may not start before a prefix macro on those sites ends.
    - No fragment macro may start before the start of a relabel in the prefix.
    """
    busy, bits = {}, set()
    barrier = None
    for m in prefix:
        end = m.start + len(m.layers)
        if m.kind == "relabel" and (barrier is None or m.start > barrier):
            barrier = m.start
        for layer in m.layers:
            for g in layer:
                for s in g.sites:
                    busy[s] = max(busy.get(s, 0), end)
                if g.cbit is not None:
                    bits.add(g.cbit)
    errs = []
    for idx, m in enumerate(fragment):
        if barrier is not None and m.start < barrier:
            errs.append(f"transition macro {idx} ({m.kind}) starts at t={m.start}, "
                        f"before an earlier relabel at t={barrier}")
        sites = {s for layer in m.layers for g in layer for s in g.sites}
        if m.kind == "relabel":
            sites |= {s for q in m.test or () for s in home.get(q, ())}
        for s in sorted(sites):
            if m.start < busy.get(s, 0):
                errs.append(f"transition macro {idx} ({m.kind}) uses site {s} from t={m.start}, "
                            f"but an earlier macro holds it until t={busy[s]}")
        for layer in m.layers:
            for g in layer:
                if g.cbit in bits:
                    errs.append(f"transition macro {idx} ({m.kind}) writes cbit c{g.cbit}, already written earlier")
    return errs


def fresh_pairs(know: dict) -> frozenset:
    return frozenset(p for p, _ in know.values() if all(know.get(q, (None,))[0] == p for q in p))


def step(r, n: int, req: Request, certain: Optional[bool], skipping: bool, fresh: frozenset = frozenset()):
    """Apply one request to a copy of r. Returns (router after, errors)."""
    # Macros are frozen and hold only tuples of frozen gates, so copies may share them.
    r = copy.deepcopy(r, {id(m): m for m in r.schedule.macros})
    before = len(r.schedule.macros)
    start = layout_of(r, n)
    try:
        tests, errs = guarded(req.apply, r, certain, skipping)
    except StepLimit as e:
        return r, [f"deadlock: {e}"]
    except Exception as e:  # noqa: BLE001
        return r, [f"router raised {type(e).__name__}: {e}"]
    fragment = r.schedule.macros[before:]
    result = validate(Schedule(start, list(fragment)), list(tests), MANIFEST, [tuple(sorted(p)) for p in fresh])
    errs = errs + list(result.errors) + prefix_errors(r.schedule.macros[:before], fragment, start.home)
    after = layout_of(r, n).home
    for q, (msb, lsb) in sorted(after.items()):
        if not adjacent(msb, lsb):
            errs.append(f"qutrit {q} is split after the transition: router reports msb {msb}, lsb {lsb}")
    if result.ok and result.final_home != after:
        errs.append(f"router reports layout {after}, but its macros leave {result.final_home}")
    return r, errs


@dataclass
class SearchResult:
    states: int
    transitions: int
    depth: int
    exhaustive: bool
    finding: Optional[str]


def frozen(know: dict):
    return tuple(sorted((q, tuple(sorted(p)), anti) for q, (p, anti) in know.items()))


def explore(factory, n: int, layout: str, skipping: bool = False, relabeling: bool = False) -> SearchResult:
    root = factory(n, layout)
    init = root.schedule.initial
    errs = validate(Schedule(init, []), [], MANIFEST).errors
    if init.rows * init.cols > 4 * n:
        errs.append(f"initial layout uses {init.rows * init.cols} qubits, more than 4n = {4 * n}")
    if errs:
        return SearchResult(0, 0, 0, False, f"initial layout: {errs[0]}")
    reqs = requests(n)
    def key(r, know):
        return state_key(r, n), frozen(know) if skipping else (), fresh_pairs(know) if relabeling else ()

    seen = {key(root, {}): ()}
    frontier = deque([(root, {}, ())])
    transitions = depth = 0
    max_depth = max_depth_for(n, skipping, relabeling)
    while frontier:
        r, know, path = frontier.popleft()
        if len(path) >= max_depth:
            return SearchResult(len(seen), transitions, depth, False, None)
        for req in reqs:
            certain = certain_outcome(know, req.pair) if req.pair else None
            if skipping and certain is not None and req.anti != certain:
                continue
            after, errs = step(r, n, req, certain, skipping, fresh_pairs(know) if relabeling else frozenset())
            transitions += 1
            if errs:
                steps = " -> ".join((*path, req.label))
                return SearchResult(len(seen), transitions, depth, False, f"after {steps}: {errs[0]}"
                                    + (f" (and {len(errs) - 1} more)" if len(errs) > 1 else ""))
            if req.terminal:
                continue
            know_after = know
            if req.pair:
                know_after = {**know, **{q: (frozenset(req.pair), req.anti) for q in req.pair}}
            k = key(after, know_after)
            if k not in seen:
                seen[k] = path + (req.label,)
                depth = max(depth, len(path) + 1)
                frontier.append((after, know_after, path + (req.label,)))
    return SearchResult(len(seen), transitions, depth, True, None)


def check_independence() -> list[str]:
    """validator.py and the types.py it imports may use only the standard library."""
    errs = []
    for name in ("validator.py", "types.py"):
        tree = ast.parse((ROOT / "src" / "schur" / name).read_text())
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                mods = [("." * node.level) + (node.module or "")]
            for mod in mods:
                top = mod.split(".")[0]
                if mod in ("schur.types", ".types") and name == "validator.py":
                    continue
                if top == "__future__" or (top and top in sys.stdlib_module_names):
                    continue
                errs.append(f"src/schur/{name} imports {mod}, which is neither the standard library nor schur.types")
    return errs


def max_depth_for(n: int, skipping: bool, relabeling: bool) -> int:
    return min(
        SIZE_MAX_DEPTH[n],
        SKIP_MAX_DEPTH[n] if skipping else MAX_DEPTH,
        RELABEL_MAX_DEPTH[n] if relabeling else MAX_DEPTH,
        STACK_MAX_DEPTH[n] if skipping and relabeling else MAX_DEPTH,
    )


def main(routers: Optional[dict] = None, fail_fast: bool = False, skipping: frozenset = frozenset(),
         relabeling: frozenset = frozenset()) -> bool:
    """`skipping` names the routers that skip determined tests, `relabeling` those that relabel."""
    if routers is None:
        from routers import RELABELS as relabeling
        from routers import ROUTERS as routers
        from routers import SKIPS_DETERMINED as skipping
    from routers import LAYOUTS
    ok = True
    t0 = time.time()
    errs = check_independence()
    print(("PASS" if not errs else "FAIL") + "  validator independence: validator.py imports only the standard library and schur.types")
    for e in errs:
        print("      " + e)
    ok &= not errs
    for name, factory in routers.items():
        for layout in LAYOUTS:
            for n in BFS_SIZES:
                res = explore(factory, n, layout, name in skipping, name in relabeling)
                passed = res.finding is None
                bound = max_depth_for(n, name in skipping, name in relabeling)
                scope = "exhaustive" if res.exhaustive else f"bounded at depth {bound}" if passed else "stopped at finding"
                print(f"{'PASS' if passed else 'FAIL'}  (a) {name} {layout} n={n}: {res.states} states, "
                      f"{res.transitions} transitions, depth {res.depth}, {scope}")
                if not passed:
                    print("      " + res.finding)
                    ok = False
                    if fail_fast:
                        return False
    traces = {key: generate_trace(key[0], 0.1, key[1], key[2])[1] for key in TRACES}
    for name, factory in routers.items():
        for layout in LAYOUTS:
            tests = 0
            for (n, seed, spectrum), events in traces.items():
                pairs = tested_pairs(events)
                if name in skipping:
                    pairs = [p for p, skip in zip(pairs, determined(events)) if not skip]
                try:
                    schedule = replay(events, factory(n, layout))
                    errs = validate(schedule, pairs, MANIFEST).errors
                except Exception as e:  # noqa: BLE001
                    errs = [f"router raised {type(e).__name__}: {e}"]
                tests += len(pairs)
                if errs:
                    print(f"FAIL  (b) {name} {layout} n={n} seed={seed} spectrum={spectrum}: {errs[0]}")
                    ok = False
                    if fail_fast:
                        return False
                    break
            else:
                print(f"PASS  (b) {name} {layout}: {len(traces)} traces, {tests} SWAP tests, every schedule validates")
    print(f"{'ALL PASS' if ok else 'VERIFICATION FAILED'} in {time.time() - t0:.0f} s")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
