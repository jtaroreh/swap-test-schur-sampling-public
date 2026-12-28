"""Shared data shapes for the protocol trace and the physical schedule.

Pure data. No simulation, routing, grid, or gate-matrix logic lives here, so the
translation validator can import this module without sharing code with a router.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Union

Qutrit = int
Site = tuple[int, int]

LEVEL_TO_BITS = {0: (0, 0), 1: (0, 1), 2: (1, 0)}
LEAKAGE_BITS = (1, 1)


class Stage(str, Enum):
    GROW_K1 = "grow_k1"
    CERTIFY = "certify"
    RECOVER = "recover"


@dataclass(frozen=True)
class BlockStart:
    seed: Qutrit


@dataclass(frozen=True)
class CallStart:
    call: int
    block: tuple[Qutrit, ...]
    candidate: Qutrit


@dataclass(frozen=True)
class SwapTest:
    call: int
    stage: Stage
    pair: tuple[Qutrit, Qutrit]
    antisymmetric: bool


@dataclass(frozen=True)
class CallEnd:
    call: int
    block: tuple[Qutrit, ...]
    returned: Optional[Qutrit]


@dataclass(frozen=True)
class BlockDone:
    block: tuple[Qutrit, ...]


TraceEvent = Union[BlockStart, CallStart, SwapTest, CallEnd, BlockDone]


class Tag(str, Enum):
    ENCODING = "encoding"
    ROUTING = "routing"


@dataclass(frozen=True)
class Gate:
    """One physical operation. `sites` is (control, target) for "cx".

    A gate with a non-empty `condition` runs iff the XOR of those classical bits is 1.
    "measure" writes `cbit`. The only two-site gate allowed is "cx".
    """

    name: str
    sites: tuple[Site, ...]
    cbit: Optional[int] = None
    condition: tuple[int, ...] = ()


Layer = tuple[Gate, ...]


@dataclass(frozen=True)
class Macro:
    """A router-level operation and its gate-level expansion on grid sites.

    Layer k of the macro runs at global time step `start + k`.
    `test` and `outcome_cbits` are set only for kinds that measure a logical pair.
    The pair is antisymmetric iff the XOR of `outcome_cbits` is 1.
    """

    kind: str
    tag: Tag
    start: int
    layers: tuple[Layer, ...]
    test: Optional[tuple[Qutrit, Qutrit]] = None
    outcome_cbits: tuple[int, ...] = ()


@dataclass(frozen=True)
class Layout:
    """Where each logical qutrit lives: qutrit -> (msb site, lsb site)."""

    rows: int
    cols: int
    home: dict[Qutrit, tuple[Site, Site]]


@dataclass
class Schedule:
    initial: Layout
    macros: list[Macro] = field(default_factory=list)
