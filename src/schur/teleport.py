"""Measurement-based relocation of one qubit along a corridor of free (|0>) sites.

`teleport_layers(path, cbit_base)` moves the qubit on path[0] to path[-1] through the free
sites path[1:]. With L = len(path) - 1 free sites it uses L CNOTs, all between consecutive
path sites, in at most 2 CNOT layers, plus L measurements, L resets, and one round of Pauli
corrections on path[-1]. L moves along the same path cost 2L CNOTs in 2L layers.

Even L: Bell pairs on (p1,p2), (p3,p4), ..., then Bell measurements on (p0,p1), (p2,p3), ...
Odd L: the data qubit is first copied in the computational basis onto p1 (cx p0->p1), p0 is
measured in the X basis, and the rest is the even chain starting at p1: Bell pairs on
(p2,p3), ..., Bell measurements on (p1,p2), (p3,p4), ...
Every Bell-measurement control bit and the X-basis bit of p0 feed the Z correction, every
Bell-measurement target bit feeds the X correction. Measured sites are reset to |0>.

verification/teleport/verify.py proves this exactly for every L up to VERIFIED_MAX_FREE.
"""
from __future__ import annotations

from .types import Gate, Layer, Site

VERIFIED_MAX_FREE = 12


def teleport_layers(path: list[Site], cbit_base: int) -> tuple[Layer, ...]:
    p = list(path)
    L = len(p) - 1
    if L < 1:
        raise ValueError("a teleport needs at least one free site")
    odd = L % 2
    # Bell pairs (p[a], p[a+1]) for a in pair_heads; Bell measurements (p[b], p[b+1]) for b in meas_heads.
    pair_heads = list(range(1 + odd, L, 2))
    meas_heads = list(range(odd, L, 2))
    bit = {k: cbit_base + k for k in range(L)}
    z_bits = [bit[b] for b in meas_heads] + ([bit[0]] if odd else [])
    x_bits = [bit[b + 1] for b in meas_heads]
    layers = [
        [Gate("h", (p[a],)) for a in pair_heads],
        ([Gate("cx", (p[0], p[1]))] if odd else []) + [Gate("cx", (p[a], p[a + 1])) for a in pair_heads],
        ([Gate("h", (p[0],))] if odd else []) + [Gate("cx", (p[b], p[b + 1])) for b in meas_heads],
        [Gate("h", (p[b],)) for b in meas_heads],
        [Gate("measure", (p[k],), cbit=bit[k]) for k in range(L)],
        [Gate("reset", (p[k],)) for k in range(L)] + ([Gate("x", (p[L],), condition=tuple(x_bits))] if x_bits else []),
        [Gate("z", (p[L],), condition=tuple(sorted(z_bits)))],
    ]
    return tuple(tuple(layer) for layer in layers if layer)


def teleport_counts(L: int) -> dict:
    """What teleport_layers claims for L free sites; the verifier checks these."""
    return {"cnot_count": L, "cnot_depth": 1 if L == 1 else 2, "measurements": L, "resets": L}
