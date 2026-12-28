"""A test-only Router: correct, sequential, and slow.

Qutrits are parked as vertical dominoes below a reserved template tile and a free corridor.
For each test the four data qubits walk into the tile through free sites, the template
runs, and observe() walks them back. Every macro starts when the previous one ends.
"""
from __future__ import annotations

from typing import Callable, Optional

from schur.gates import gate
from schur.grid import LSB, MSB, Grid, Token
from schur.swap_test import BASELINE, DATA_ROLES, SYMMETRIES, TEMPLATES, place, place_roles
from schur.types import Gate, Layer, Layout, Macro, Qutrit, Schedule, Site, Tag

Mutation = Callable[[tuple[Layer, ...]], tuple[Layer, ...]]


def _tile_origin(symmetry: int) -> tuple[Site, int]:
    """Origin that maps the template's 2x3 rectangle onto rows 0.., cols 0.., and its height."""
    image = [SYMMETRIES[symmetry](r, c) for r in range(2) for c in range(3)]
    rows = [s[0] for s in image]
    cols = [s[1] for s in image]
    return (-min(rows), -min(cols)), max(rows) - min(rows) + 1


def _shift_cbits(layers: tuple[Layer, ...], base: int) -> tuple[Layer, ...]:
    def shift(g: Gate) -> Gate:
        if g.cbit is None and not g.condition:
            return g
        return Gate(g.name, g.sites, None if g.cbit is None else g.cbit + base, tuple(c + base for c in g.condition))

    return tuple(tuple(shift(g) for g in layer) for layer in layers)


class TileRouter:
    def __init__(self, n: int, template: str = BASELINE, symmetry: int = 0,
                 mutate: Optional[Mutation] = None, misplace: bool = False):
        self.t = TEMPLATES[template]
        self.symmetry, self.mutate, self.misplace = symmetry, mutate, misplace
        self.origin, tile_rows = _tile_origin(symmetry)
        park = tile_rows + 1
        self.grid = Grid(park + 2, max(3, 2 * n))
        home = {q: ((park, 2 * q), (park + 1, 2 * q)) for q in range(n)}
        self.schedule = Schedule(Layout(self.grid.rows, self.grid.cols, home))
        self.site: dict[Token, Site] = {}
        for q, (m, l) in home.items():
            self.site[(q, MSB)], self.site[(q, LSB)] = m, l
        self.time = 0
        self.cbit_base = 0
        self.ncbits = sum(g.name == "measure" for layer in self.t.layers for g in layer)
        self.parked: dict[Token, Site] = {}
        self.placed, self.outcome = place(self.t, self.origin, symmetry)

    def _emit(self, kind, tag, layers, test=None, outcome=()) -> Macro:
        m = Macro(kind, tag, self.time, tuple(layers), test, tuple(outcome))
        self.schedule.macros.append(m)
        self.time += len(layers)
        return m

    def _walk(self, token: Token, dst: Site) -> bool:
        occupied = set(self.site.values())
        path = self.grid.shortest_path(self.site[token], dst, blocked=occupied)
        if path is None or (dst in occupied and dst != self.site[token]):
            return False
        for a, b in zip(path, path[1:]):
            self._emit("swap", Tag.ROUTING, [(gate("cx", a, b),), (gate("cx", b, a),), (gate("cx", a, b),)])
        self.site[token] = dst
        return True

    def _walk_all(self, moves: dict[Token, Site]) -> None:
        todo = dict(moves)
        while todo:
            ordered = sorted(todo, key=lambda tok: (todo[tok][0], todo[tok][1]))
            done = [tok for tok in ordered if self._walk(tok, todo[tok])]
            if not done:
                raise RuntimeError(f"test router is stuck moving {todo}")
            for tok in done:
                del todo[tok]

    def on_event(self, event) -> None:
        pass

    def swap_test(self, i: Qutrit, j: Qutrit) -> Macro:
        tokens = dict(zip(DATA_ROLES, ((i, MSB), (i, LSB), (j, MSB), (j, LSB))))
        if self.misplace:
            tokens["a_msb"], tokens["a_lsb"] = tokens["a_lsb"], tokens["a_msb"]
        roles, final = place_roles(self.t, self.origin, self.symmetry)
        self.parked = {tok: self.site[tok] for tok in tokens.values()}
        self._walk_all({tok: roles[r] for r, tok in tokens.items()})
        layers, outcome = _shift_cbits(self.placed, self.cbit_base), tuple(c + self.cbit_base for c in self.outcome)
        self.cbit_base += self.ncbits
        if self.mutate is not None:
            layers = self.mutate(layers)
        for r, tok in tokens.items():
            self.site[tok] = final[r]
        return self._emit("swap_test", Tag.ENCODING, layers, (i, j), outcome)

    def observe(self, antisymmetric: bool) -> None:
        self._walk_all(self.parked)

    def finish(self) -> None:
        pass

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return self.site[(q, MSB)], self.site[(q, LSB)]


def factory(template: str = BASELINE, symmetry: int = 0, **kw):
    return lambda n: TileRouter(n, template, symmetry, **kw)


def fredkin_naive(n):
    return TileRouter(n, "fredkin_naive")


def parity_margolus(n):
    return TileRouter(n, "parity_margolus")


def parity_mbu(n):
    return TileRouter(n, "parity_mbu")
