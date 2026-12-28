"""Zero-dependency tracker for fresh (SWAP-certified) qutrit pairs."""
from __future__ import annotations

from collections.abc import Iterable

Pair = tuple[int, int]


def canonical_pair(i: int, j: int) -> Pair:
    return (i, j) if i <= j else (j, i)


class FreshSymmetryTracker:
    def __init__(self) -> None:
        self.fresh: set[Pair] = set()

    def candidates_for(self, i: int, j: int) -> list[Pair]:
        return sorted(p for p in self.fresh if len({i, j} & set(p)) == 1)

    def record_swap_test(self, i: int, j: int, phase: object = None) -> dict[str, int]:
        pair = canonical_pair(i, j)
        overwritten_same = 1 if pair in self.fresh else 0
        overlap_evicted = sum(1 for p in self.fresh if p != pair and (i in p or j in p))
        self.fresh = {p for p in self.fresh if i not in p and j not in p} | {pair}
        return {
            "overlap_evicted": overlap_evicted,
            "overwritten_same": overwritten_same,
            "created": 1,
        }

    def invalidate(self, qubits: Iterable[int]) -> int:
        qset = set(qubits)
        remaining = {p for p in self.fresh if p[0] not in qset and p[1] not in qset}
        evicted = len(self.fresh) - len(remaining)
        self.fresh = remaining
        return evicted
