"""Teleported: replace each corridor of moves by one measurement-based teleport.

Within one router call, a run is a maximal list of consecutive "move" macros in which each
move starts where the previous one ended and no site repeats: one token walking a simple
path p0, p1, ..., pL. Each move needed its destination free, and the run's moves are the
only macros between its first and last step, so p1..pL are all free when the run starts.
A run of L >= min_free moves becomes a teleport (schur.teleport) over p0..pL: L CNOTs in
at most 2 CNOT layers instead of 2L CNOTs in 2L layers, with the same effect on the token.
Runs longer than the verified maximum are cut into teleports of at most that length.

The inner router must emit macros one after another (every router here except
Parallelized). The wrapper re-emits them in the same order, also one after another, and
renumbers classical bits so the teleports' bits are fresh. Wrapper order: SkipDetermined
inside or outside makes no difference; Parallelized goes outermost, so it re-times the
shorter teleports rather than the moves they replace.

State: the next free time step, the cbit renumbering, and how many inner macros are copied.
None of it is layout, so `state_key` is the inner router's.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Union

from .teleport import VERIFIED_MAX_FREE, teleport_layers
from .types import Gate, Macro, Qutrit, Schedule, Site, Tag, TraceEvent


class Teleported:
    def __init__(self, inner, min_free: int = 2, max_free: int = VERIFIED_MAX_FREE):
        if not 1 <= min_free <= max_free <= VERIFIED_MAX_FREE:
            raise ValueError(f"need 1 <= min_free <= max_free <= {VERIFIED_MAX_FREE}")
        self.inner = inner
        self.min_free, self.max_free = min_free, max_free
        self.schedule = Schedule(inner.schedule.initial)
        self.copied = 0
        self.inner_end = 0
        self.t = 0
        self.bits: dict[int, int] = {}
        self.next_bit = 0

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return self.inner.home(q)

    def state_key(self):
        return self.inner.state_key() if hasattr(self.inner, "state_key") else ()

    def on_event(self, event: TraceEvent) -> None:
        self.inner.on_event(event)
        self._sync()

    def swap_test(self, i: Qutrit, j: Qutrit) -> Union[Macro, bool]:
        result = self.inner.swap_test(i, j)
        out = self._sync()
        return result if isinstance(result, bool) else out[id(result)]

    def observe(self, antisymmetric: bool) -> None:
        self.inner.observe(antisymmetric)
        self._sync()

    def finish(self) -> None:
        self.inner.finish()
        self._sync()

    def _sync(self) -> dict[int, Macro]:
        """Copy the inner router's new macros, merging runs of moves. Returns inner id -> copy for non-moves."""
        new = self.inner.schedule.macros[self.copied:]
        self.copied += len(new)
        out, run = {}, []
        for m in new:
            if m.start < self.inner_end:
                raise ValueError(f"Teleported needs an inner router that emits macros one after another; "
                                 f"{m.kind} starts at {m.start}, before the previous macro ends at {self.inner_end}")
            self.inner_end = m.start + len(m.layers)
            step = self._step(m)
            if step and run and step[0] == run[-1] and step[1] not in run:
                run.append(step[1])
                continue
            self._flush(run)
            run = list(step or ())
            if not step:
                out[id(m)] = self._emit(m)
        self._flush(run)
        return out

    @staticmethod
    def _step(m: Macro):
        """(source, destination) of a move onto a free site, else None."""
        return m.layers[0][0].sites if m.kind == "move" else None

    def _flush(self, path: list[Site]) -> None:
        while len(path) > 1:
            free = min(len(path) - 1, self.max_free)
            if free >= self.min_free:
                base = self.next_bit
                self.next_bit += free
                self._place(Macro("teleport", Tag.ROUTING, 0, teleport_layers(path[:free + 1], base)))
            else:
                for a, b in zip(path[:free], path[1:free + 1]):
                    self._place(Macro("move", Tag.ROUTING, 0, ((Gate("cx", (a, b)),), (Gate("cx", (b, a)),))))
            path = path[free:]

    def _emit(self, m: Macro) -> Macro:
        """Copy an inner macro with its classical bits renumbered into this schedule's bit space."""
        def bit(b: int) -> int:
            if b not in self.bits:
                self.bits[b] = self.next_bit
                self.next_bit += 1
            return self.bits[b]

        layers = tuple(
            tuple(Gate(g.name, g.sites, None if g.cbit is None else bit(g.cbit), tuple(bit(c) for c in g.condition))
                  for g in layer)
            for layer in m.layers
        )
        return self._place(replace(m, layers=layers, outcome_cbits=tuple(bit(c) for c in m.outcome_cbits)))

    def _place(self, m: Macro) -> Macro:
        m = replace(m, start=self.t)
        self.t += len(m.layers)
        self.schedule.macros.append(m)
        return m
