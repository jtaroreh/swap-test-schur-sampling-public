"""SkipDetermined: a wrapper that does not execute SWAP tests whose outcome is certain.

A SWAP test is the projective measurement {Pi+, Pi-} on a pair. If the last test that
touched either qutrit of the pair was a test of this same pair, nothing has acted on the
pair since, so repeating it returns the same outcome with probability 1 and leaves the
state unchanged. The wrapper then returns that outcome as a bool and does not call the
inner router.

State: for each qutrit, the last pair tested on it and that test's outcome.
"""
from __future__ import annotations

from typing import Optional, Union

from .router import Router
from .types import Macro, Qutrit, Site, TraceEvent

Pair = tuple[Qutrit, Qutrit]


class SkipDetermined:
    def __init__(self, inner: Router):
        self.inner = inner
        self.last: dict[Qutrit, tuple[Pair, bool]] = {}
        self.pending: Optional[Pair] = None
        self.skipped = False
        self._pending_stage: object = None

    @property
    def schedule(self):
        return self.inner.schedule

    def on_swap_test_stage(self, stage: object) -> None:
        self._pending_stage = stage

    def known(self, i: Qutrit, j: Qutrit) -> Optional[bool]:
        pair = tuple(sorted((i, j)))
        a, b = self.last.get(i), self.last.get(j)
        if a is not None and a == b and a[0] == pair:
            return a[1]
        return None

    def swap_test(self, i: Qutrit, j: Qutrit) -> Union[Macro, bool]:
        self.pending = tuple(sorted((i, j)))
        outcome = self.known(i, j)
        self.skipped = outcome is not None
        stage = self._pending_stage
        self._pending_stage = None
        if self.skipped:
            return outcome
        if hasattr(self.inner, "on_swap_test_stage"):
            self.inner.on_swap_test_stage(stage)
        return self.inner.swap_test(i, j)

    def observe(self, antisymmetric: bool) -> None:
        pair = self.pending
        if self.skipped:
            if self.last[pair[0]][1] != antisymmetric:
                raise ValueError(f"test {pair} was skipped as certain, but the outcome given is {antisymmetric}")
        else:
            self.inner.observe(antisymmetric)
        for q in pair:
            self.last[q] = (pair, antisymmetric)

    def on_event(self, event: TraceEvent) -> None:
        self.inner.on_event(event)

    def finish(self) -> None:
        self.inner.finish()

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return self.inner.home(q)

    def state_key(self):
        inner = self.inner.state_key() if hasattr(self.inner, "state_key") else ()
        return (inner, tuple(sorted(self.last.items())))
