"""Show verify.py fails on broken routers, then passes again on the real registry.

Usage: .venv/bin/python verification/grid_router/mutation_test.py > verification/grid_router/mutation_log.txt
Each mutation is a subclass of a real router or wrapper that breaks one rule, registered
in place of the real router. Exit 0 iff every mutation is caught with the expected message and the
unmutated verify.py run passes.
"""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify  # noqa: E402
from schur.router_baseline import BaselineStatic, move_macro, swap_macro  # noqa: E402
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.router_dynamic import LeaveInPlace as DynamicLeaveInPlace  # noqa: E402
from schur.router_parallel import Parallelized  # noqa: E402
from schur.router_teleport import Teleported  # noqa: E402


class SkipRestoreSwap(BaselineStatic):
    """Split qutrit: the restore step skips its final swap."""

    def _restore(self, roles, gather):
        super()._restore(roles, gather[1:])


class LeaveInPlace(BaselineStatic):
    """Split qutrit after several requests: never undoes the gather swaps, so bystanders stay shifted."""

    def _restore(self, roles, gather):
        for p, q in self.undo:
            self._swap(roles[p], roles[q])


class DoubleBooked(BaselineStatic):
    """Double-booked layer: a swap macro does not advance the clock, so the next macro starts with it."""

    def _emit(self, macro):
        self.schedule.macros.append(macro)
        if macro.kind != "swap":
            self.t = macro.start + len(macro.layers)


class IllegalEdge(BaselineStatic):
    """Illegal edge: the emitted swap targets a site diagonal to its first site."""

    def _swap(self, a, b):
        self.occ.swap(a, b)
        dr, dc = b[0] - a[0], b[1] - a[1]
        diagonal = next(d for d in ((b[0] + dc, b[1] + dr), (b[0] - dc, b[1] - dr)) if self.occ.grid.contains(d))
        self._emit(swap_macro(a, diagonal, self.t))


class MoveOntoOccupied(BaselineStatic):
    """Move onto an occupied site: every exchange is a 2-CNOT move, even between two tokens."""

    def _swap(self, a, b):
        src, dst = (b, a) if self.occ.is_free(a) else (a, b)
        self.occ.swap(a, b)
        self._emit(move_macro(src, dst, self.t))


class LoopsOnPair(BaselineStatic):
    """Deadlock: the router never returns on the pair (0, n - 1)."""

    def swap_test(self, i, j):
        while (i, j) == (0, self.n - 1):
            pass
        return super().swap_test(i, j)


class RaisesOnPair(BaselineStatic):
    """Deadlock: the router gives up on the pair (1, 0)."""

    def swap_test(self, i, j):
        if (i, j) == (1, 0):
            raise RuntimeError("no route")
        return super().swap_test(i, j)


class WrongPair(BaselineStatic):
    """Wrong logical pair: routes (i, k) for some third qutrit k, but labels the test (i, j)."""

    def swap_test(self, i, j):
        k = next(q for q in range(self.n) if q not in (i, j))
        placement, roles, gather = self._plan(i, k)
        for s in gather:
            self._swap(*s)
        macro = self._run_template(placement, roles, (i, j))
        self._restore(roles, gather)
        return macro


class SkipForgetsBystander(SkipDetermined):
    """Skips a test that is not determined: it remembers each pair's outcome and never forgets it."""

    def known(self, i, j):
        return getattr(self, "by_pair", {}).get(tuple(sorted((i, j))))

    def observe(self, antisymmetric):
        if not self.skipped:
            self.inner.observe(antisymmetric)
        self.by_pair = {**getattr(self, "by_pair", {}), self.pending: antisymmetric}

    def state_key(self):
        return (super().state_key(), tuple(sorted(getattr(self, "by_pair", {}).items())))


class SkipWrongOutcome(SkipDetermined):
    """Skips the right tests but reports the opposite of the certain outcome."""

    def swap_test(self, i, j):
        result = super().swap_test(i, j)
        return (not result) if isinstance(result, bool) else result


class InPlaceSplitsBystander(DynamicLeaveInPlace):
    """Split bystander: a dynamic LeaveInPlace that gathers through bystanders and never restores one it split."""

    def _domino_gather(self, roles, a, b):
        return None

    def _search(self, i, j):
        placement, roles, gather, _ = super()._search(i, j)
        return placement, roles, gather, False


class ParallelIgnoresSites(Parallelized):
    """Double-booked site: the re-timing wrapper forgets when sites are free, so macros start at the causal floor."""

    def __init__(self, n, layout):
        super().__init__(BaselineStatic(n, layout=layout))

    def _place(self, m):
        self.free_at = {}
        return super()._place(m)


class RelabelsStalePair(DynamicLeaveInPlace):
    """Stale relabel: a relabeling LeaveInPlace that keeps a pair fresh after one of its qutrits is tested with a third."""

    def __init__(self, n, layout="grid"):
        super().__init__(n, "parity_mbu", layout, relabel=True)

    def swap_test(self, i, j):
        stale = set(self.fresh)
        macro = super().swap_test(i, j)
        self.fresh |= stale
        return macro


class TeleportAcrossOccupied(Teleported):
    """Teleport across an occupied site: the teleport wrapper also turns swaps (both sites hold tokens) into teleports."""

    def __init__(self, n, layout):
        super().__init__(BaselineStatic(n, layout=layout, moves=True), min_free=1)

    @staticmethod
    def _step(m):
        return m.layers[0][0].sites if m.kind in ("move", "swap") else None


MUTATIONS = [
    (SkipRestoreSwap, "split"),
    (LeaveInPlace, "split"),
    (DoubleBooked, "already used by macro"),
    (IllegalEdge, "must join two grid neighbors"),
    (MoveOntoOccupied, "move onto"),
    (LoopsOnPair, "deadlock: no return after"),
    (RaisesOnPair, "router raised RuntimeError: no route"),
    (WrongPair, "but test is"),
    (SkipForgetsBystander, "skipped a test whose outcome is not determined"),
    (SkipWrongOutcome, "but the last test of this pair gave"),
    (InPlaceSplitsBystander, "split"),
    (ParallelIgnoresSites, "already used by macro"),
    (RelabelsStalePair, "is not fresh"),
    (TeleportAcrossOccupied, "teleport path site"),
]


def main() -> int:
    ok = True
    for cls, expect in MUTATIONS:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            if issubclass(cls, SkipDetermined):
                factory = lambda n, layout, cls=cls: cls(BaselineStatic(n, layout=layout))
                passed = verify.main({cls.__name__: factory}, fail_fast=True, skipping=frozenset({cls.__name__}))
            else:
                factory = lambda n, layout, cls=cls: cls(n, layout=layout)
                relabeling = frozenset({cls.__name__}) if cls is RelabelsStalePair else frozenset()
                passed = verify.main({cls.__name__: factory}, fail_fast=True, relabeling=relabeling)
        report = [line.strip() for line in out.getvalue().splitlines() if not line.startswith("PASS")]
        caught = not passed and any(expect in line for line in report)
        ok &= caught
        print(f"{'CAUGHT ' if caught else 'MISSED '} {cls.__name__}: {cls.__doc__}")
        for line in report:
            print("        " + line)
    proc = subprocess.run([sys.executable, str(HERE / "verify.py")], capture_output=True, text=True)
    print(f"unmutated verify.py exit {proc.returncode}:")
    print(proc.stdout.rstrip())
    ok &= proc.returncode == 0
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
