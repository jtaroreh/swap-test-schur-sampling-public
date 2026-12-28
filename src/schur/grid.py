"""Square-grid geometry and token occupancy, for routers."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable, Optional

from schur.types import Layout, Qutrit, Site

MSB, LSB = "msb", "lsb"
Token = tuple[Qutrit, str]


@dataclass(frozen=True)
class Grid:
    rows: int
    cols: int

    def contains(self, s: Site) -> bool:
        return 0 <= s[0] < self.rows and 0 <= s[1] < self.cols

    def neighbors(self, s: Site) -> list[Site]:
        r, c = s
        return [n for n in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)) if self.contains(n)]

    @staticmethod
    def distance(a: Site, b: Site) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def adjacent(self, a: Site, b: Site) -> bool:
        return self.contains(a) and self.contains(b) and self.distance(a, b) == 1

    def shortest_path(self, a: Site, b: Site, blocked: Iterable[Site] = ()) -> Optional[list[Site]]:
        """Sites from a to b inclusive whose interior avoids `blocked`, or None.

        The endpoints may themselves be blocked, so a caller can route between two occupied sites.
        """
        blocked = set(blocked) - {a, b}
        prev: dict[Site, Optional[Site]] = {a: None}
        queue = deque([a])
        while queue:
            s = queue.popleft()
            if s == b:
                path = [s]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return path[::-1]
            for n in self.neighbors(s):
                if n not in prev and n not in blocked:
                    prev[n] = s
                    queue.append(n)
        return None


class Occupancy:
    """Which token sits on which site. A site with no token is free."""

    def __init__(self, layout: Layout):
        self.grid = Grid(layout.rows, layout.cols)
        self._at: dict[Site, Token] = {}
        self._site: dict[Token, Site] = {}
        for q, (msb, lsb) in sorted(layout.home.items()):
            self._put((q, MSB), msb)
            self._put((q, LSB), lsb)

    def _put(self, token: Token, s: Site) -> None:
        if not self.grid.contains(s):
            raise ValueError(f"{token} placed at {s}, outside the {self.grid.rows}x{self.grid.cols} grid")
        if s in self._at:
            raise ValueError(f"{token} placed at {s}, which already holds {self._at[s]}")
        self._at[s] = token
        self._site[token] = s

    def token_at(self, s: Site) -> Optional[Token]:
        return self._at.get(s)

    def site_of(self, token: Token) -> Site:
        return self._site[token]

    def is_free(self, s: Site) -> bool:
        return s not in self._at

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return self._site[(q, MSB)], self._site[(q, LSB)]

    def is_intact(self, q: Qutrit) -> bool:
        return self.grid.adjacent(*self.home(q))

    def swap(self, a: Site, b: Site) -> None:
        if not self.grid.adjacent(a, b):
            raise ValueError(f"cannot swap {a} and {b}: not grid neighbors")
        ta, tb = self._at.pop(a, None), self._at.pop(b, None)
        for token, s in ((ta, b), (tb, a)):
            if token is not None:
                self._at[s] = token
                self._site[token] = s

    def relabel(self, a: Qutrit, b: Qutrit) -> None:
        """Exchange the sites of qutrits a and b. No qubit moves; only the names change."""
        for half in (MSB, LSB):
            ta, tb = (a, half), (b, half)
            sa, sb = self._site[ta], self._site[tb]
            self._at[sa], self._at[sb] = tb, ta
            self._site[ta], self._site[tb] = sb, sa

    def layout(self) -> Layout:
        qutrits = sorted({q for q, _ in self._site})
        return Layout(self.grid.rows, self.grid.cols, {q: self.home(q) for q in qutrits})

    def copy(self) -> Occupancy:
        """Clone occupancy without rebuilding Layout or sorting homes."""
        occ = Occupancy.__new__(Occupancy)
        occ.grid = self.grid
        occ._at = self._at.copy()
        occ._site = self._site.copy()
        return occ


def domino_layout(n: int, vertical: bool = True) -> Layout:
    """n dominoes on a near-square rectangle of at most 4n sites.

    Dominoes sit in bands two sites thick. Inside a band, domino columns alternate with
    free columns, so every data qubit has a free grid neighbor. Qutrits fill bands in
    row-major order. `vertical=False` gives the transpose, with horizontal dominoes.
    """
    best = None
    for per_band in range(1, n + 1):
        bands = -(-n // per_band)
        rows, cols = 2 * bands, max(2, 2 * per_band - 1)
        if rows * cols <= 4 * n:
            key = (max(rows, cols), rows * cols)
            if best is None or key < best[0]:
                best = (key, per_band, rows, cols)
    _, per_band, rows, cols = best
    home = {}
    for q in range(n):
        r, c = 2 * (q // per_band), 2 * (q % per_band)
        home[q] = ((r, c), (r + 1, c)) if vertical else ((c, r), (c, r + 1))
    return Layout(rows, cols, home) if vertical else Layout(cols, rows, home)


def line_layout(n: int) -> Layout:
    """n horizontal dominoes on a 1 x max(3, 3n - 1) line: msb, lsb, free, msb, lsb, free, ..."""
    return Layout(1, max(3, 3 * n - 1), {q: ((0, 3 * q), (0, 3 * q + 1)) for q in range(n)})
