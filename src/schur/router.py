"""The online router interface and a driver that replays a recorded trace through it.

A router sees the protocol one event at a time. It may not look at later events, because
on a device the next pair depends on measurement outcomes that do not exist yet.
"""
from __future__ import annotations

from typing import Protocol, Union

from .types import Macro, Qutrit, Schedule, Site, SwapTest, TraceEvent


class Router(Protocol):
    schedule: Schedule

    def on_event(self, event: TraceEvent) -> None:
        """Hint for BlockStart, CallStart, CallEnd, BlockDone. May append routing macros."""
        ...

    def swap_test(self, i: Qutrit, j: Qutrit) -> Union[Macro, bool]:
        """Append any routing macros, then the swap_test macro for (i, j), and return it.

        A router may instead return a bool and execute nothing: it claims the outcome is
        already certain and is that value (True = antisymmetric). observe still follows.
        """
        ...

    def observe(self, antisymmetric: bool) -> None:
        """Outcome of the test just requested by swap_test, executed or not. May append macros."""
        ...

    def finish(self) -> None:
        """End of the protocol. Leave every qutrit intact."""
        ...

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        """Current (msb site, lsb site) of qutrit q."""
        ...


def replay(trace: list[TraceEvent], router: Router) -> Schedule:
    for event in trace:
        if isinstance(event, SwapTest):
            if hasattr(router, "on_swap_test_stage"):
                router.on_swap_test_stage(event.stage)
            result = router.swap_test(*event.pair)
            if isinstance(result, bool) and result != event.antisymmetric:
                raise ValueError(
                    f"router skipped the test of {event.pair} and reported "
                    f"{'antisymmetric' if result else 'symmetric'}, but the trace has the other outcome"
                )
            router.observe(event.antisymmetric)
        else:
            router.on_event(event)
    router.finish()
    return router.schedule


def tested_pairs(trace: list[TraceEvent]) -> list[tuple[Qutrit, Qutrit]]:
    return [event.pair for event in trace if isinstance(event, SwapTest)]
