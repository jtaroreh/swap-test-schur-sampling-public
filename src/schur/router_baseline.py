"""baseline_static: the straightforward router that later routers are measured against.

Every qutrit has a fixed home domino. For each requested test the router moves the four
data qubits onto a template placement near the pair and frees its ancilla sites with
SWAP macros along shortest paths, runs the template, and then undoes every move, so the
layout is the home layout again before the next request. Macros run one after another.

Router state: the token occupancy (always the home layout between requests), the next
free time step, and the next free classical bit.
One request emits: gather swaps, one swap_test macro, the template-undo swaps, and the
gather swaps in reverse order.
"""
from __future__ import annotations

import heapq
from collections import deque
from typing import Optional

from .grid import LSB, MSB, Grid, Occupancy, Token, domino_layout
from .swap_test import BASELINE, DATA_ROLES, SYMMETRIES, TEMPLATES, Template, place, place_roles
from .types import Gate, Layout, Macro, Qutrit, Schedule, Site, Tag, TraceEvent

Swap = tuple[Site, Site]
Placement = tuple[Site, int]
CANDIDATES_SIMULATED = 8


def strip_layout(n: int) -> Layout:
    """The "line": n vertical dominoes on a 2 x (2n - 1) strip, free columns between them.

    Every template is a 2 x 3 tile, so a 1-row line cannot host any of them.
    """
    return Layout(2, max(3, 2 * n - 1), {q: ((0, 2 * q), (1, 2 * q)) for q in range(n)})


LAYOUTS = {"grid": domino_layout, "line": strip_layout}


def _cx(c: Site, t: Site) -> tuple[Gate]:
    return (Gate("cx", (c, t)),)


def swap_macro(a: Site, b: Site, start: int) -> Macro:
    return Macro("swap", Tag.ROUTING, start, (_cx(a, b), _cx(b, a), _cx(a, b)))


def move_macro(a: Site, b: Site, start: int) -> Macro:
    """Carry the qubit on a to b, which must be |0>: |psi>_a |0>_b -> |0>_a |psi>_b in 2 CNOTs."""
    return Macro("move", Tag.ROUTING, start, (_cx(a, b), _cx(b, a)))


def exchange_macro(occ: Occupancy, a: Site, b: Site, start: int) -> Macro:
    """The cheapest macro that exchanges neighbors a and b, read from `occ` before the exchange.

    A site with no token is |0>, so when exactly one of a, b holds a token a 2-CNOT move
    suffices. Otherwise a 3-CNOT swap.
    """
    if occ.is_free(b) and not occ.is_free(a):
        return move_macro(a, b, start)
    if occ.is_free(a) and not occ.is_free(b):
        return move_macro(b, a, start)
    return swap_macro(a, b, start)


def _undo_swaps(t: Template) -> list[tuple[str, str]]:
    """Fewest adjacent role-site swaps that carry each data role from final_roles back to roles.

    Breadth-first search over arrangements of the data qubits on the template's own sites.
    """
    sites = sorted(t.roles.values())
    name = {s: r for r, s in t.roles.items()}
    start = tuple(next((r for r in DATA_ROLES if t.final_roles[r] == s), None) for s in sites)
    goal = tuple(name[s] if name[s] in DATA_ROLES else None for s in sites)
    edges = [(i, j) for i in range(len(sites)) for j in range(i + 1, len(sites)) if Grid.distance(sites[i], sites[j]) == 1]
    prev: dict[tuple, Optional[tuple]] = {start: None}
    queue = deque([start])
    while queue:
        arr = queue.popleft()
        if arr == goal:
            path = []
            while prev[arr] is not None:
                arr, edge = prev[arr]
                path.append((name[sites[edge[0]]], name[sites[edge[1]]]))
            return path[::-1]
        for i, j in edges:
            nxt = list(arr)
            nxt[i], nxt[j] = nxt[j], nxt[i]
            nxt = tuple(nxt)
            if nxt not in prev:
                prev[nxt] = (arr, (i, j))
                queue.append(nxt)
    raise ValueError(f"template {t.name}: final_roles cannot be undone by swaps inside its tile")


class BaselineStatic:
    def __init__(self, n: int, template: str = BASELINE, layout: str = "grid", moves: bool = False):
        self.n = n
        self.moves = moves
        self.template = TEMPLATES[template]
        initial = LAYOUTS[layout](n)
        self.schedule = Schedule(initial)
        self.occ = Occupancy(initial)
        self.t = 0
        self.cbit = 0
        cbits = [g.cbit for L in self.template.layers for g in L if g.cbit is not None]
        self.cbits_per_test = 1 + max(cbits + list(self.template.outcome_cbits))
        self.undo = _undo_swaps(self.template)
        self.placements = self._placements(Grid(initial.rows, initial.cols))
        self.plans: dict[tuple, tuple] = {}
        if not self.placements:
            raise ValueError(f"template {template} does not fit the {initial.rows}x{initial.cols} {layout} layout")
        self._fast_placements = [
            (
                k,
                placement,
                roles,
                roles["a_msb"][0], roles["a_msb"][1],
                roles["a_lsb"][0], roles["a_lsb"][1],
                roles["b_msb"][0], roles["b_msb"][1],
                roles["b_lsb"][0], roles["b_lsb"][1],
                tuple(s for r, s in roles.items() if r not in DATA_ROLES),
            )
            for k, (placement, roles) in enumerate(self.placements)
        ]

    def _placements(self, grid: Grid) -> list[tuple[Placement, dict[str, Site]]]:
        seen, out = set(), []
        for sym in range(len(SYMMETRIES)):
            for r in range(-3, grid.rows + 3):
                for c in range(-3, grid.cols + 3):
                    roles, _ = place_roles(self.template, (r, c), sym)
                    key = tuple(sorted(roles.items()))
                    if all(map(grid.contains, roles.values())) and key not in seen:
                        seen.add(key)
                        out.append((((r, c), sym), roles))
        return out

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return self.occ.home(q)

    def on_event(self, event: TraceEvent) -> None:
        pass

    def observe(self, antisymmetric: bool) -> None:
        pass

    def finish(self) -> None:
        pass

    def swap_test(self, i: Qutrit, j: Qutrit) -> Macro:
        placement, roles, gather = self._plan(i, j)
        for s in gather:
            self._swap(*s)
        macro = self._run_template(placement, roles, (i, j))
        self._restore(roles, gather)
        return macro

    def _run_template(self, placement: Placement, roles: dict[str, Site], pair: tuple[Qutrit, Qutrit]) -> Macro:
        layers, outcome = place(self.template, *placement, cbit_base=self.cbit)
        macro = Macro("swap_test", Tag.ENCODING, self.t, layers, pair, outcome)
        # The undo swaps carry final_roles back to roles, so in reverse they replay the template's data movement.
        for p, q in reversed(self.undo):
            self.occ.swap(roles[p], roles[q])
        self.cbit += self.cbits_per_test
        self._emit(macro)
        return macro

    def _restore(self, roles: dict[str, Site], gather: list[Swap]) -> None:
        for p, q in self.undo:
            self._swap(roles[p], roles[q])
        for s in reversed(gather):
            self._swap(*s)

    def _swap(self, a: Site, b: Site) -> None:
        macro = exchange_macro(self.occ, a, b, self.t) if self.moves else swap_macro(a, b, self.t)
        self.occ.swap(a, b)
        self._emit(macro)

    def _emit(self, macro: Macro) -> None:
        self.schedule.macros.append(macro)
        self.t = macro.start + len(macro.layers)

    def _plan(self, i: Qutrit, j: Qutrit):
        """Cheapest of the placements nearest the pair, by simulated swap count. Memoized per layout."""
        key = (tuple(self.occ.home(q) for q in range(self.n)), i, j)
        if key not in self.plans:
            self.plans[key] = self._search(i, j)
        return self.plans[key]

    def _scored_placements(self, i: Qutrit, j: Qutrit) -> list[tuple]:
        """Unsorted (estimate, index, order, placement, roles, a, b) tuples with unique tie-break keys."""
        site = self.occ._site
        at = self.occ._at
        im_r, im_c = site[(i, MSB)]
        il_r, il_c = site[(i, LSB)]
        jm_r, jm_c = site[(j, MSB)]
        jl_r, jl_c = site[(j, LSB)]
        scored = []
        append = scored.append
        for k, placement, roles, am_r, am_c, al_r, al_c, bm_r, bm_c, bl_r, bl_c, anc in self._fast_placements:
            anc_pen = 0
            for s in anc:
                if s in at:
                    anc_pen += 1
            est0 = (
                abs(im_r - am_r) + abs(im_c - am_c)
                + abs(il_r - al_r) + abs(il_c - al_c)
                + abs(jm_r - bm_r) + abs(jm_c - bm_c)
                + abs(jl_r - bl_r) + abs(jl_c - bl_c)
                + anc_pen
            )
            est1 = (
                abs(jm_r - am_r) + abs(jm_c - am_c)
                + abs(jl_r - al_r) + abs(jl_c - al_c)
                + abs(im_r - bm_r) + abs(im_c - bm_c)
                + abs(il_r - bl_r) + abs(il_c - bl_c)
                + anc_pen
            )
            append((est0, k, 0, placement, roles, i, j))
            append((est1, k, 1, placement, roles, j, i))
        return scored

    def rank_placements(self, i: Qutrit, j: Qutrit) -> list[tuple]:
        """(estimate, index, placement, roles, a, b), best first. a takes the a_* roles."""
        scored = self._scored_placements(i, j)
        scored.sort()
        return [(est, k, placement, roles, a, b) for est, k, _, placement, roles, a, b in scored]

    def _search(self, i: Qutrit, j: Qutrit):
        scored = self._scored_placements(i, j)
        best = None
        for _, _, _, placement, roles, a, b in heapq.nsmallest(CANDIDATES_SIMULATED, scored):
            gather = self._gather(roles, a, b)
            if gather is not None and (best is None or len(gather) < len(best[2])):
                best = (placement, roles, gather)
        if best is None and len(scored) > CANDIDATES_SIMULATED:
            scored.sort()
            for _, _, _, placement, roles, a, b in scored[CANDIDATES_SIMULATED:]:
                gather = self._gather(roles, a, b)
                if gather is not None:
                    best = (placement, roles, gather)
                    break
        if best is None:
            raise RuntimeError(f"no placement of {self.template.name} can host the test ({i}, {j})")
        return best

    @staticmethod
    def _goals(roles: dict[str, Site], a: Qutrit, b: Qutrit) -> dict[Token, Site]:
        return {(q, half): roles[f"{side}_{half}"] for side, q in (("a", a), ("b", b)) for half in (MSB, LSB)}

    def _gather(self, roles: dict[str, Site], a: Qutrit, b: Qutrit) -> Optional[list[Swap]]:
        """Swaps that put the pair on the data roles and empty the ancilla roles, or None."""
        occ = self.occ.copy()
        grid = occ.grid
        swaps: list[Swap] = []
        pinned: set[Site] = set()

        def do(p: Site, q: Site) -> None:
            occ.swap(p, q)
            swaps.append((p, q))

        for token, goal in self._goals(roles, a, b).items():
            path = grid.shortest_path(occ.site_of(token), goal, blocked=pinned)
            if path is None:
                return None
            for p, q in zip(path, path[1:]):
                do(p, q)
            pinned.add(goal)
        tile = set(roles.values())
        for r, s in sorted(roles.items()):
            if r in DATA_ROLES or occ.is_free(s):
                continue
            path = self._path_to_free(occ, s, pinned | tile)
            if path is None:
                return None
            # Walk the hole from the free end back to s, so each token on the path steps outward.
            for p, q in reversed(list(zip(path, path[1:]))):
                do(p, q)
        return swaps

    @staticmethod
    def _path_to_free(occ: Occupancy, s: Site, avoid: set[Site]) -> Optional[list[Site]]:
        prev: dict[Site, Optional[Site]] = {s: None}
        queue = deque([s])
        while queue:
            u = queue.popleft()
            if u != s and occ.is_free(u):
                path = [u]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return path[::-1]
            for v in occ.grid.neighbors(u):
                if v not in prev and v not in avoid:
                    prev[v] = u
                    queue.append(v)
        return None


baseline_static = BaselineStatic
