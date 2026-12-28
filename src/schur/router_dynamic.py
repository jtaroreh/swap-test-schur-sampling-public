"""LeaveInPlace: route each pair onto a template placement and leave it there.

The protocol never needs a qutrit at a particular site, because every permutation is a
classical relabeling (docs/PROTOCOL.md, "Facts that matter for the grid implementation").
So the router keeps no home layout. Its layout is wherever the last test left the tokens.

Layout invariant, true whenever a call returns: every qutrit is intact (msb and lsb on
grid neighbors), and no other state exists, so `state_key()` is empty.

For each test the router simulates two gathers for each of the best-ranked placements
and keeps the cheapest that succeeds.
- The domino gather moves a token only through free sites, through the pair's own
  tokens, or straight through a whole bystander domino (both halves, one after the
  other). Each such crossing shifts the domino by one site along the path, so it stays
  intact. No repair step is needed, and the call ends right after the test.
- The baseline gather (BaselineStatic._gather) may split a bystander. If it does, the
  router undoes it after the test, exactly as the baseline does, which returns to the
  previous layout. That layout satisfied the invariant, so it holds again.
Neither gather retries anything, so the call returns whenever the baseline would.

With `moves`, an exchange with a free site is a 2-CNOT move, not a 3-CNOT swap.

With `relabel=True` the router also keeps the set of fresh pairs: pairs whose test is the
latest test on both qutrits. Such a pair is in an eigenstate of SWAP, so exchanging its
names is a global phase. Before each test the router may emit one gate-free relabel macro
for a fresh pair that shares one qutrit with the requested pair, when that makes the
gather cheaper. The fresh set is behavior-relevant state, so `state_key()` returns it.

With `line_up=True` the router reads the CallStart and CallEnd hints. In a call whose block
has two qutrits, every test is among three qutrits. If they lie in a line, the middle one is
a free test with each end, and the ends become a free test by relabeling the fresh pair with
the middle. So each gather in such a call is charged, on top of its own swaps, LINE_WEIGHT
times the swaps that testing the third qutrit with either of the pair would need afterwards.
The current call is behavior-relevant state, so `state_key()` returns it too.
"""
from __future__ import annotations

import heapq
from collections import deque
from typing import Optional

from .grid import LSB, MSB, Occupancy
from .router_baseline import CANDIDATES_SIMULATED, BaselineStatic, Swap
from .swap_test import BASELINE, DATA_ROLES, TEMPLATES
from .symmetry import FreshSymmetryTracker, Pair
from .telemetry import RelabelTelemetry
from .types import CallEnd, CallStart, Macro, Qutrit, Site, Tag, TraceEvent

# Weight of line_up's penalty. On the primary suite 1 gave 8950.8 CNOTs and 2 gave 8887.7; no other value was tried.
LINE_WEIGHT = 2


class LeaveInPlace(BaselineStatic):
    def __init__(
        self,
        n: int,
        template: str = BASELINE,
        layout: str = "grid",
        relabel: bool = False,
        moves: bool = False,
        line_up: bool = False,
        telemetry: Optional[RelabelTelemetry] = None,
    ):
        if TEMPLATES[template].final_roles != TEMPLATES[template].roles:
            raise ValueError(f"template {template} moves its data qubits; LeaveInPlace assumes it does not")
        super().__init__(n, template, layout, moves)
        self.relabel = relabel
        self.tracker = FreshSymmetryTracker()
        self.telemetry = telemetry
        self._current_stage: object = None
        self.line_up = line_up
        self.call: tuple[Qutrit, ...] = ()

    @property
    def fresh(self) -> set[Pair]:
        return self.tracker.fresh

    @fresh.setter
    def fresh(self, value: set[Pair]) -> None:
        self.tracker.fresh = set(value)

    def on_swap_test_stage(self, stage: object) -> None:
        self._current_stage = stage

    def state_key(self) -> tuple:
        fresh = tuple(sorted(self.fresh))
        return (fresh, self.call) if self.line_up else fresh

    def on_event(self, event: TraceEvent) -> None:
        if isinstance(event, CallStart):
            self.call = (*event.block, event.candidate)
        elif isinstance(event, CallEnd):
            self.call = ()

    def finish(self) -> None:
        super().finish()
        if self.telemetry is not None and self.relabel:
            self.telemetry.finalize(self.tracker.fresh)

    def _third(self, i: Qutrit, j: Qutrit) -> Optional[Qutrit]:
        """With line_up, the k = 2 call's qutrit that is not under test, else None."""
        rest = [q for q in self.call if q not in (i, j)]
        return rest[0] if self.line_up and len(self.call) == 3 and len(rest) == 1 else None

    def _plan(self, i: Qutrit, j: Qutrit):
        key = (tuple(self.occ.home(q) for q in range(self.n)), i, j, self._third(i, j))
        if key not in self.plans:
            self.plans[key] = self._search(i, j)
        return self.plans[key]

    def swap_test(self, i: Qutrit, j: Qutrit) -> Macro:
        stage = self._current_stage
        self._current_stage = None
        if self.relabel:
            self._relabel_if_cheaper(i, j, stage)
        placement, roles, gather, restore = self._plan(i, j)
        for s in gather:
            self._swap(*s)
        macro = self._run_template(placement, roles, (i, j))
        if restore:
            self._restore(roles, gather)
        if self.relabel:
            if self.telemetry is not None:
                prev_fresh = set(self.tracker.fresh)
                stats = self.tracker.record_swap_test(i, j, stage)
                self.telemetry.record_swap_test(i, j, stage, prev_fresh, stats)
            else:
                self.tracker.record_swap_test(i, j, stage)
        return macro

    def _plan_cnots(self, roles: dict[str, Site], gather: list[Swap], restore: bool) -> int:
        if not self.moves:
            return 3 * (2 * len(gather) + len(self.undo) if restore else len(gather))
        occ = self.occ.copy()
        cnots = 0
        for a, b in gather:
            cnots += 2 if occ.is_free(a) != occ.is_free(b) else 3
            occ.swap(a, b)
        if restore:
            for p, q in reversed(self.undo):
                occ.swap(roles[p], roles[q])
            for p, q in self.undo:
                a, b = roles[p], roles[q]
                cnots += 2 if occ.is_free(a) != occ.is_free(b) else 3
                occ.swap(a, b)
            for a, b in reversed(gather):
                cnots += 2 if occ.is_free(a) != occ.is_free(b) else 3
                occ.swap(a, b)
        return cnots

    def _relabel_if_cheaper(self, i: Qutrit, j: Qutrit, stage: object = None) -> None:
        base_plan = self._plan(i, j)
        base_cost = self._cost(*base_plan[2:])
        best_cost, best, best_plan = base_cost, None, base_plan
        candidates = self.tracker.candidates_for(i, j)
        for pair in candidates:
            self.occ.relabel(*pair)
            plan = self._plan(i, j)
            cost = self._cost(*plan[2:])
            self.occ.relabel(*pair)
            if cost < best_cost:
                best_cost, best, best_plan = cost, pair, plan
        if best is not None:
            if self.telemetry is not None:
                base_cnots = self._plan_cnots(*base_plan[1:])
                self.occ.relabel(*best)
                best_cnots = self._plan_cnots(*best_plan[1:])
                self.telemetry.record_opportunity(
                    stage, len(candidates), True, cost_saved=base_cost - best_cost, cnot_saved=base_cnots - best_cnots
                )
            else:
                self.occ.relabel(*best)
            self._emit(Macro("relabel", Tag.ROUTING, self.t, (), best))
        elif self.telemetry is not None:
            self.telemetry.record_opportunity(stage, len(candidates), False)

    def _cost(self, gather: list[Swap], restore: bool) -> int:
        return 2 * len(gather) + len(self.undo) if restore else len(gather)

    def _search(self, i: Qutrit, j: Qutrit):
        third = self._third(i, j)
        scored = self._scored_placements(i, j)
        best = None
        restore_pen: Optional[int] = None

        def eval_gather(placement, roles, gather) -> bool:
            nonlocal best, restore_pen
            after = self._occ_after(gather)
            restore = not all(after.is_intact(q) for q in range(self.n))
            cost = self._cost(gather, restore)
            if best is not None and cost >= best[0]:
                return False
            if third is not None:
                if restore:
                    if restore_pen is None:
                        restore_pen = self._line_penalty(self.occ, third, i, j)
                    cost += restore_pen
                else:
                    cost += self._line_penalty(after, third, i, j)
                if best is not None and cost >= best[0]:
                    return False
            best = (cost, placement, roles, gather, restore)
            return cost == 0

        for _, _, _, placement, roles, a, b in heapq.nsmallest(CANDIDATES_SIMULATED, scored):
            g1 = self._domino_gather(roles, a, b)
            if g1 is not None and eval_gather(placement, roles, g1):
                break
            g2 = self._gather(roles, a, b)
            if g2 is not None and g2 != g1 and eval_gather(placement, roles, g2):
                break
        if best is None and len(scored) > CANDIDATES_SIMULATED:
            scored.sort()
            for _, _, _, placement, roles, a, b in scored[CANDIDATES_SIMULATED:]:
                g1 = self._domino_gather(roles, a, b)
                if g1 is not None and eval_gather(placement, roles, g1):
                    break
                g2 = self._gather(roles, a, b)
                if g2 is not None and g2 != g1 and eval_gather(placement, roles, g2):
                    break
                if best is not None:
                    break
        if best is None:
            raise RuntimeError(f"no placement of {self.template.name} can host the test ({i}, {j})")
        return best[1:]

    def _occ_after(self, swaps: list[Swap]) -> Occupancy:
        occ = self.occ.copy()
        for s in swaps:
            occ.swap(*s)
        return occ

    def _line_penalty(self, after: Occupancy, third: Qutrit, i: Qutrit, j: Qutrit) -> int:
        """Swaps a later test of `third` with i or j would need, read from the layout after this gather.

        If `third` can be tested at no cost with i or j, the three qutrits are in a line and,
        with relabels of the fresh pair, every later test in the call is free.
        """
        here, line_up, self.occ, self.line_up = self.occ, self.line_up, after, False
        try:
            return LINE_WEIGHT * min(self._cost(*self._plan(third, q)[2:]) for q in (i, j))
        finally:
            self.occ, self.line_up = here, line_up

    def _domino_gather(self, roles: dict[str, Site], a: Qutrit, b: Qutrit) -> Optional[list[Swap]]:
        """Swaps that host the pair on the placement and leave every bystander intact, or None."""
        occ = self.occ.copy()
        swaps: list[Swap] = []
        pinned: set[Site] = set()
        pair = {a, b}

        def do(p: Site, q: Site) -> None:
            occ.swap(p, q)
            swaps.append((p, q))

        for token, goal in self._goals(roles, a, b).items():
            path = _token_path(occ, occ.site_of(token), goal, pinned, pair)
            if path is None:
                return None
            for p, q in zip(path, path[1:]):
                do(p, q)
            pinned.add(goal)
        tile = set(roles.values())
        for r, s in sorted(roles.items()):
            if r in DATA_ROLES or occ.is_free(s):
                continue
            path = _hole_path(occ, s, pinned | tile)
            if path is None:
                return None
            for p, q in reversed(list(zip(path, path[1:]))):
                do(p, q)
        if any(not occ.is_free(s) for r, s in roles.items() if r not in DATA_ROLES):
            return None
        return swaps


def _partner(occ: Occupancy, s: Site) -> Site:
    q, half = occ.token_at(s)
    return occ.site_of((q, LSB if half == MSB else MSB))


def _token_path(occ: Occupancy, src: Site, goal: Site, blocked: set[Site], pair: set[Qutrit]) -> Optional[list[Site]]:
    """Shortest path for one token whose swaps leave every bystander domino intact, or None.

    Moving a token along a path shifts every other token on it back one site. A free site or
    a pair token is one step. A bystander domino is crossed only whole, entering one half and
    leaving through the other, so both halves shift together.
    """
    prev: dict[Site, Optional[tuple[Site, ...]]] = {src: None}
    used = {src}
    queue = deque([src])
    while queue:
        u = queue.popleft()
        if u == goal:
            path = [u]
            while prev[path[-1]] is not None:
                path.extend(prev[path[-1]])
            return path[::-1]
        for v in occ.grid.neighbors(u):
            if v in used or v in blocked:
                continue
            tok = occ.token_at(v)
            if tok is None or tok[0] in pair:
                used.add(v)
                prev[v] = (u,)
                queue.append(v)
                continue
            w = _partner(occ, v)
            if v == goal or w in used or w in blocked:
                continue
            used.update((v, w))
            prev[w] = (v, u)
            queue.append(w)
    return None


def _hole_path(occ: Occupancy, s: Site, avoid: set[Site]) -> Optional[list[Site]]:
    """Path from occupied ancilla site s to a free site, crossing bystander dominoes whole, or None.

    The token at s belongs to a bystander, so the path starts through its partner. The
    partner may sit on another ancilla site; the caller clears that one next.
    """
    w = _partner(occ, s)
    prev: dict[Site, Optional[tuple[Site, ...]]] = {w: (s,), s: None}
    used = {s, w}
    queue = deque([w])
    while queue:
        u = queue.popleft()
        for v in occ.grid.neighbors(u):
            if v in used or v in avoid:
                continue
            if occ.is_free(v):
                path = [v, u]
                while prev[path[-1]] is not None:
                    path.extend(prev[path[-1]])
                return path[::-1]
            x = _partner(occ, v)
            if x in used or x in avoid:
                continue
            used.update((v, x))
            prev[x] = (v, u)
            queue.append(x)
    return None
