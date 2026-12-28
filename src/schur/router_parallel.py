"""Parallelized: re-time any router's macros "as soon as possible" without changing a gate.

The inner router emits macros one after another. The wrapper copies each new macro into its
own schedule, in the same list order, with `start` moved to the earliest step that keeps:

(a) sites: a macro starts no earlier than the end of every earlier-emitted macro that touches
    one of its sites, so macros sharing a site never overlap and keep emission order;
(b) the causal floor: a macro emitted after `observe(k)` may depend on the outcome of test k,
    so it starts no earlier than the step after the last measurement of test k's outcome bits.
    Macros emitted before `observe(k)`, such as restore moves that the inner router appends
    inside `swap_test`, do not depend on that outcome and are bound only by (a), (c), (d);
(c) feedforward: a conditioned gate reading a bit written by another macro runs after that
    bit's measurement;
(d) test order: a swap_test measures its outcome no earlier than the previous swap_test did,
    so list order and measurement order of tests agree;
(e) relabels: a relabel has no gates and so no sites. It is a barrier: it starts once every
    macro emitted before it has ended, and every macro emitted after it starts no earlier.
    So the two names never change while an operation on either qutrit is running, and no
    later macro can be timed before the relabel it was planned after.

Per site, time order equals emission order, so token movement and the final layout are the
inner router's. Classical bits are unchanged.

Every macro starts at or after the floor, so a time below the floor never binds. `state_key`
reports the times above the floor, relative to it, which makes the key translation invariant
and lets the bounded layout search treat re-timed copies of one state as the same state.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Optional, Union

from .types import Macro, Qutrit, Schedule, Site, TraceEvent


def outcome_offset(m: Macro) -> int:
    """Layer of m's last outcome measurement, as the validator times a test."""
    hits = [k for k, layer in enumerate(m.layers) for g in layer if g.cbit in m.outcome_cbits]
    return max(hits, default=len(m.layers) - 1)


class Parallelized:
    def __init__(self, inner):
        self.inner = inner
        self.schedule = Schedule(inner.schedule.initial)
        self.copied = 0
        self.floor = 0
        self.free_at: dict[Site, int] = {}
        self.measured_at: dict[int, int] = {}
        self.last_test = -1
        self.test_end: dict[frozenset, int] = {}
        self.pending_test: Optional[int] = None

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return self.inner.home(q)

    def on_event(self, event: TraceEvent) -> None:
        self.inner.on_event(event)
        self._sync()

    def swap_test(self, i: Qutrit, j: Qutrit) -> Union[Macro, bool]:
        result = self.inner.swap_test(i, j)
        timed = self._sync()
        if isinstance(result, bool):
            return result
        macro = next(t for m, t in timed if m is result)
        self.pending_test = macro.start + outcome_offset(macro)
        return macro

    def observe(self, antisymmetric: bool) -> None:
        if self.pending_test is not None:
            self.floor = max(self.floor, self.pending_test + 1)
            self.pending_test = None
            self.measured_at = {b: t for b, t in self.measured_at.items() if t >= self.floor}
        self.inner.observe(antisymmetric)
        self._sync()

    def finish(self) -> None:
        self.inner.finish()
        self._sync()

    def state_key(self):
        f = self.floor
        inner = self.inner.state_key() if hasattr(self.inner, "state_key") else ()
        return (
            tuple(sorted((s, t - f) for s, t in self.free_at.items() if t > f)),
            tuple(sorted(t - f for t in self.measured_at.values() if t >= f)),
            max(self.last_test - f, -1),
            tuple(sorted((tuple(sorted(p)), t - f) for p, t in self.test_end.items() if t > f)),
            inner,
        )

    def _sync(self) -> list[tuple[Macro, Macro]]:
        new = self.inner.schedule.macros[self.copied:]
        self.copied += len(new)
        timed = [(m, self._place(m)) for m in new]
        self.schedule.macros.extend(t for _, t in timed)
        return timed

    def _place(self, m: Macro) -> Macro:
        sites = {s for layer in m.layers for g in layer for s in g.sites}
        own = {g.cbit for layer in m.layers for g in layer if g.cbit is not None}
        start = max([self.floor] + [self.free_at.get(s, 0) for s in sites])
        for k, layer in enumerate(m.layers):
            for g in layer:
                for bit in set(g.condition) - own:
                    start = max(start, self.measured_at.get(bit, -1) + 1 - k)
        if m.kind == "swap_test":
            start = max(start, self.last_test - outcome_offset(m))
        elif not m.layers and m.test is not None:
            start = max(start, self.test_end.get(frozenset(m.test), 0), max(self.free_at.values(), default=0))
            self.floor = start
        timed = replace(m, start=start)
        end = start + len(m.layers)
        if m.kind == "swap_test":
            self.test_end[frozenset(m.test)] = end
        for s in sites:
            self.free_at[s] = end
        for k, layer in enumerate(m.layers):
            for g in layer:
                if g.cbit is not None:
                    self.measured_at[g.cbit] = start + k
        if m.kind == "swap_test":
            self.last_test = start + outcome_offset(m)
        return timed
