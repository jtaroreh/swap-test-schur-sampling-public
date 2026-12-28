"""Gate registry: name -> exact matrix over Q(sqrt 2, i) and a float64 matrix.

Matrix convention for "cx": basis |control, target>, control is the first site.
"measure" and "reset" are not unitary and have no matrix.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import sympy as sp

from .types import Gate, Site


@dataclass(frozen=True)
class GateDef:
    name: str
    arity: int
    exact: Optional[sp.Matrix]
    num: Optional[np.ndarray]

    @property
    def unitary(self) -> bool:
        return self.exact is not None


_w = sp.exp(sp.I * sp.pi / 4)
_r = 1 / sp.sqrt(2)

_EXACT = {
    "x": sp.Matrix([[0, 1], [1, 0]]),
    "y": sp.Matrix([[0, -sp.I], [sp.I, 0]]),
    "z": sp.Matrix([[1, 0], [0, -1]]),
    "h": sp.Matrix([[_r, _r], [_r, -_r]]),
    "s": sp.Matrix([[1, 0], [0, sp.I]]),
    "sdg": sp.Matrix([[1, 0], [0, -sp.I]]),
    "t": sp.Matrix([[1, 0], [0, sp.expand_complex(_w)]]),
    "tdg": sp.Matrix([[1, 0], [0, sp.expand_complex(sp.conjugate(_w))]]),
    "sx": sp.Matrix([[1 + sp.I, 1 - sp.I], [1 - sp.I, 1 + sp.I]]) / 2,
    "sxdg": sp.Matrix([[1 - sp.I, 1 + sp.I], [1 + sp.I, 1 - sp.I]]) / 2,
    # Ry(+-pi/4) up to global phase: S . H . T(dg) . H . Sdg, with entries in Q(sqrt 2, i).
    "ry_pi4": None,
    "ry_mpi4": None,
    "cx": sp.Matrix([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]]),
}

_EXACT["ry_pi4"] = sp.simplify(_EXACT["s"] * _EXACT["h"] * _EXACT["t"] * _EXACT["h"] * _EXACT["sdg"])
_EXACT["ry_mpi4"] = sp.simplify(_EXACT["s"] * _EXACT["h"] * _EXACT["tdg"] * _EXACT["h"] * _EXACT["sdg"])


def _num(m: sp.Matrix) -> np.ndarray:
    return np.array(m.evalf(30).tolist(), dtype=complex)


GATES: dict[str, GateDef] = {
    name: GateDef(name, 2 if name == "cx" else 1, m, _num(m)) for name, m in _EXACT.items()
}
GATES["measure"] = GateDef("measure", 1, None, None)
GATES["reset"] = GateDef("reset", 1, None, None)

SINGLE_QUBIT_UNITARIES = frozenset(n for n, g in GATES.items() if g.unitary and g.arity == 1)


def gate(name: str, *sites: Site, cbit: Optional[int] = None, condition: tuple[int, ...] = ()) -> Gate:
    g = GATES[name]
    if len(sites) != g.arity:
        raise ValueError(f"{name} takes {g.arity} site(s), got {len(sites)}")
    if (name == "measure") != (cbit is not None):
        raise ValueError("exactly the measure gate writes a cbit")
    return Gate(name, tuple(sites), cbit, tuple(condition))
