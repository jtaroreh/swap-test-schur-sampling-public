"""Compiled non-destructive two-qutrit SWAP-test templates on a square grid.

A SWAP test here is the projective measurement {Pi_plus, Pi_minus}, Pi_pm = (I pm SWAP)/2,
on two encoded qutrits (BJPM26 (arXiv:2610.02103v1) lines 452 to 470). The pair is antisymmetric iff
the XOR of the template's outcome cbits is 1. Every template is proven correct on the
encoded subspace by verification/qutrit_swap_test/verify.py; this module only builds them.
"""
from __future__ import annotations

import itertools
from collections import deque
from dataclasses import dataclass, field

from .gates import gate
from .types import Gate, Layer, Site

DATA_ROLES = ("a_msb", "a_lsb", "b_msb", "b_lsb")

# (r, c) -> image under the 8 symmetries of the square: 4 rotations, then 4 reflections.
SYMMETRIES = (
    lambda r, c: (r, c),
    lambda r, c: (c, -r),
    lambda r, c: (-r, -c),
    lambda r, c: (-c, r),
    lambda r, c: (r, -c),
    lambda r, c: (-r, c),
    lambda r, c: (c, r),
    lambda r, c: (-c, -r),
)


@dataclass(frozen=True)
class Template:
    name: str
    roles: dict[str, Site]
    layers: tuple[Layer, ...]
    outcome_cbits: tuple[int, ...]
    final_roles: dict[str, Site] = field(default_factory=dict)
    cnot_count: int = 0
    cnot_depth: int = 0
    summary: str = ""

    def __post_init__(self):
        if not self.final_roles:
            object.__setattr__(self, "final_roles", dict(self.roles))


def metrics(t: Template) -> dict[str, object]:
    gates = [g for layer in t.layers for g in layer]
    rows = [s[0] for s in t.roles.values()]
    cols = [s[1] for s in t.roles.values()]
    return {
        "cnot_count": sum(g.name == "cx" for g in gates),
        "cnot_depth": sum(any(g.name == "cx" for g in layer) for layer in t.layers),
        "single_qubit": sum(g.name not in ("cx", "measure", "reset") for g in gates),
        "measurements": sum(g.name == "measure" for g in gates),
        "resets": sum(g.name == "reset" for g in gates),
        "conditioned": sum(bool(g.condition) for g in gates),
        "ancillas": sum(r not in DATA_ROLES for r in t.roles),
        "tile": (max(rows) - min(rows) + 1, max(cols) - min(cols) + 1),
        "depth": len(t.layers),
    }


def place(t: Template, origin: Site, symmetry: int = 0, cbit_base: int = 0):
    """Map a template onto absolute grid sites. Returns (layers, outcome_cbits)."""
    f = _site_map(origin, symmetry)
    layers = tuple(
        tuple(
            Gate(
                g.name,
                tuple(f(s) for s in g.sites),
                None if g.cbit is None else g.cbit + cbit_base,
                tuple(c + cbit_base for c in g.condition),
            )
            for g in layer
        )
        for layer in t.layers
    )
    return layers, tuple(c + cbit_base for c in t.outcome_cbits)


def place_roles(t: Template, origin: Site, symmetry: int = 0):
    """Absolute (roles, final_roles) of a placed template."""
    f = _site_map(origin, symmetry)
    return ({r: f(s) for r, s in t.roles.items()}, {r: f(s) for r, s in t.final_roles.items()})


def _site_map(origin: Site, symmetry: int):
    sym = SYMMETRIES[symmetry]

    def f(s: Site) -> Site:
        r, c = sym(*s)
        return (r + origin[0], c + origin[1])

    return f


class _Build:
    """Gate list on roles, tracked through qubit SWAPs, then layered as soon as possible."""

    def __init__(self, roles: dict[str, Site]):
        self.roles = dict(roles)
        self.pos = dict(roles)
        self.ops: list[Gate] = []
        self.ncbits = 0

    def g(self, name: str, *roles: str, cond: tuple[int, ...] = ()):
        self.ops.append(gate(name, *(self.pos[r] for r in roles), condition=cond))

    def seq(self, names: str, role: str, cond: tuple[int, ...] = ()):
        for n in names.split():
            self.g(n, role, cond=cond)

    def cx(self, c: str, t: str, cond: tuple[int, ...] = ()):
        self.g("cx", c, t, cond=cond)

    def swap(self, p: str, q: str):
        self.cx(p, q)
        self.cx(q, p)
        self.cx(p, q)
        self.pos[p], self.pos[q] = self.pos[q], self.pos[p]

    def measure(self, role: str) -> int:
        k = self.ncbits
        self.ncbits += 1
        self.ops.append(gate("measure", self.pos[role], cbit=k))
        return k

    def reset(self, *roles: str):
        for r in roles:
            self.g("reset", r)

    def toffoli(self, c1: str, c2: str, t: str):
        """Standard 6-CNOT Clifford+T Toffoli (Nielsen and Chuang, Fig. 4.9)."""
        self.g("h", t)
        self.cx(c2, t)
        self.g("tdg", t)
        self.cx(c1, t)
        self.g("t", t)
        self.cx(c2, t)
        self.g("tdg", t)
        self.cx(c1, t)
        self.g("t", c2)
        self.g("t", t)
        self.g("h", t)
        self.cx(c1, c2)
        self.g("t", c1)
        self.g("tdg", c2)
        self.cx(c1, c2)

    def layers(self, align_cx: bool = False) -> tuple[Layer, ...]:
        if align_cx:
            return self._cx_aligned_layers()
        last: dict[Site, int] = {}
        measured: dict[int, int] = {}
        slots: list[list[Gate]] = []
        for op in self.ops:
            k = 1 + max([last.get(s, -1) for s in op.sites] + [measured[c] for c in op.condition])
            if k == len(slots):
                slots.append([])
            slots[k].append(op)
            for s in op.sites:
                last[s] = k
            if op.cbit is not None:
                measured[op.cbit] = k
        return tuple(tuple(s) for s in slots)

    def _cx_aligned_layers(self) -> tuple[Layer, ...]:
        """Fewest layers containing a CX for this gate order.

        An op's key is (CX count on its longest dependency path, then as soon as possible among
        the non-CX ops after that many CX layers). All CXs with k CX predecessors share one layer,
        so the CNOT depth equals the CX length of the critical path. Single-qubit gates,
        measurements and resets fill the gaps between CX layers, where they add no CNOT depth.
        """
        last: dict[Site, tuple[int, int]] = {}
        measured: dict[int, tuple[int, int]] = {}
        keys: list[tuple[int, int]] = []
        for op in self.ops:
            preds = [last[s] for s in op.sites if s in last] + [measured[c] for c in op.condition]
            level = max([p[0] for p in preds], default=0)
            if op.name == "cx":
                key = (level + 1, 0)
            else:
                key = (level, 1 + max([p[1] for p in preds if p[0] == level], default=0))
            keys.append(key)
            for s in op.sites:
                last[s] = key
            if op.cbit is not None:
                measured[op.cbit] = key
        order = {k: i for i, k in enumerate(sorted(set(keys)))}
        slots: list[list[Gate]] = [[] for _ in order]
        for op, key in zip(self.ops, keys):
            slots[order[key]].append(op)
        return tuple(tuple(s) for s in slots)

    def template(
        self, name: str, outcome: tuple[int, ...], cnots: int, depth: int, summary: str, align_cx: bool = False
    ) -> Template:
        return Template(name, self.roles, self.layers(align_cx), outcome, dict(self.pos), cnots, depth, summary)


def _adjacent(p: Site, q: Site) -> bool:
    return abs(p[0] - q[0]) + abs(p[1] - q[1]) == 1


class _RoutedBuild(_Build):
    """Greedy router: before a CNOT on non-neighbors, SWAP the control along a shortest path."""

    def cx(self, c: str, t: str, cond: tuple[int, ...] = ()):
        while not _adjacent(self.pos[c], self.pos[t]):
            step = self._next_step(self.pos[c], self.pos[t])
            other = next(r for r, s in self.pos.items() if s == step)
            _Build.swap(self, c, other)
        _Build.cx(self, c, t, cond)

    def swap(self, p: str, q: str):
        raise NotImplementedError("the router inserts SWAPs itself")

    def _next_step(self, src: Site, dst: Site) -> Site:
        sites = set(self.pos.values())
        prev = {src: None}
        queue = deque([src])
        while queue:
            u = queue.popleft()
            if u == dst:
                break
            for v in ((u[0] + 1, u[1]), (u[0] - 1, u[1]), (u[0], u[1] + 1), (u[0], u[1] - 1)):
                if v in sites and v not in prev:
                    prev[v] = u
                    queue.append(v)
        while prev[dst] != src:
            dst = prev[dst]
        return dst


def _fredkin_naive_circuit(b: _Build) -> int:
    b.g("h", "anc0")
    for a, bb in (("a_msb", "b_msb"), ("a_lsb", "b_lsb")):
        b.cx(bb, a)
        b.toffoli("anc0", a, bb)
        b.cx(bb, a)
    b.g("h", "anc0")
    k = b.measure("anc0")
    b.reset("anc0")
    return k


def _naive_layouts():
    """Every placement of the five roles on a 2x3 tile minus one site, msb next to lsb."""
    rect = [(r, c) for r in range(2) for c in range(3)]
    names = ("a_msb", "a_lsb", "b_msb", "b_lsb", "anc0")
    for hole in rect:
        sites = [s for s in rect if s != hole]
        for perm in itertools.permutations(sites):
            roles = dict(zip(names, perm))
            if _adjacent(roles["a_msb"], roles["a_lsb"]) and _adjacent(roles["b_msb"], roles["b_lsb"]):
                yield roles


def _fredkin_naive() -> Template:
    """Controlled-SWAP test: ancilla in |+>, two Fredkins, H, measure. Greedy SWAP routing.

    The layout is the cheapest of all compact 2x3 placements under the same greedy router,
    with each qutrit's msb and lsb still adjacent at the end.
    """
    best = None
    for roles in _naive_layouts():
        b = _RoutedBuild(roles)
        k = _fredkin_naive_circuit(b)
        fin = b.pos
        if not (_adjacent(fin["a_msb"], fin["a_lsb"]) and _adjacent(fin["b_msb"], fin["b_lsb"])):
            continue
        layers = b.layers()
        key = (sum(g.name == "cx" for g in b.ops), sum(any(g.name == "cx" for g in L) for L in layers))
        if best is None or key < best[0]:
            best = (key, b, k)
    _, b, k = best
    return b.template(
        "fredkin_naive",
        (k,),
        34,
        30,
        "ancilla |+>, controlled-SWAP from two Fredkins (6-CNOT Toffoli), H, measure; greedy SWAP routing",
    )


_RY = "ry_pi4"
_RY_DG = "ry_mpi4"

TILE_2X3 = {
    "a_msb": (0, 0), "anc0": (0, 1), "b_msb": (0, 2),
    "a_lsb": (1, 0), "anc1": (1, 1), "b_lsb": (1, 2),
}


def _margolus(b: _Build, cx1, cx2, t: str):
    """Relative-phase Toffoli: exact Toffoli on a |0> target (phase -1 only on c1=1, c2=0, t=1).

    It is self-inverse, so the same call also uncomputes. cx1 and cx2 emit CX(c1 -> t), CX(c2 -> t).
    """
    b.seq(_RY, t)
    cx2()
    b.seq(_RY, t)
    cx1()
    b.seq(_RY_DG, t)
    cx2()
    b.seq(_RY_DG, t)


def _parity_cx(b: _Build, p: str, q: str, t: str, x_basis: bool):
    """CX controlled by the Z-parity (or X-parity) of data qubits p, q onto t."""
    hadamards = ("h", p), ("h", q)
    if x_basis:
        for h in hadamards:
            b.g(*h)
    b.cx(p, t)
    b.cx(q, t)
    if x_basis:
        for h in hadamards:
            b.g(*h)


def _mediated_cx(b: _Build, c: str, m: str, t: str):
    """CX(c -> t) through a |0> neighbor m: copy, apply, then erase the copy by an X measurement."""
    b.cx(c, m)
    b.cx(m, t)
    b.g("h", m)
    r = b.measure(m)
    b.g("z", c, cond=(r,))
    b.reset(m)


def _singlet_parity(b: _Build, uncompute: str) -> int:
    """Measure s_msb XOR s_lsb, where s is the singlet indicator of a qubit pair.

    The qutrit SWAP is SWAP_msb * SWAP_lsb, so Pi_minus = [s_msb XOR s_lsb = 1].
    s = (Z-parity) AND (X-parity) of the pair.
    """
    a1, b1, a0, b0, t1, t0 = "a_msb", "b_msb", "a_lsb", "b_lsb", "anc0", "anc1"
    _margolus(
        b,
        lambda: _parity_cx(b, a1, b1, t1, x_basis=False),
        lambda: _parity_cx(b, a1, b1, t1, x_basis=True),
        t1,
    )
    # Bell frame on the lsb pair: x0 = X-parity on a0, d0 = Z-parity on b0, so s_lsb = x0 AND d0.
    _mediated_cx(b, a0, t0, b0)
    b.g("h", a0)
    _margolus(b, lambda: b.cx(a0, t0), lambda: b.cx(b0, t0), t0)
    b.cx(t0, t1)
    out = b.measure(t1)
    b.reset(t1)
    if uncompute == "margolus":
        _margolus(b, lambda: b.cx(a0, t0), lambda: b.cx(b0, t0), t0)
    else:
        # Measurement-based uncompute: X-measuring t0 = s_lsb leaves phase (-1)^(r x0 d0); undo it with
        # CZ(a0, copy of d0) conditioned on r, then erase the copy by another X measurement.
        b.g("h", t0)
        r = b.measure(t0)
        b.reset(t0)
        b.cx(b0, t0)
        b.g("h", t0)
        b.cx(a0, t0, cond=(r,))
        r2 = b.measure(t0)
        b.g("z", b0, cond=(r2,))
        b.reset(t0)
    b.g("h", a0)
    _mediated_cx(b, a0, t0, b0)
    return out


def _parity_margolus() -> Template:
    b = _Build(TILE_2X3)
    k = _singlet_parity(b, "margolus")
    return b.template(
        "parity_margolus",
        (k,),
        17,
        15,
        "singlet bits by relative-phase Toffolis on |0> targets, msb from pair parities, lsb in the Bell frame; uncompute by the same gadget",
    )


def _parity_mbu() -> Template:
    b = _Build(TILE_2X3)
    k = _singlet_parity(b, "mbu")
    return b.template(
        "parity_mbu",
        (k,),
        16,
        14,
        "as parity_margolus, but the lsb singlet bit is erased by X measurement and a feedforward CZ",
    )


def _parity_mbu_aligned() -> Template:
    b = _Build(TILE_2X3)
    k = _singlet_parity(b, "mbu")
    return b.template(
        "parity_mbu_aligned",
        (k,),
        16,
        11,
        "parity_mbu with each CX layered by its CX distance from the start, so the two halves share CX layers",
        align_cx=True,
    )


TILE_SQUARE = {
    "a_msb": (0, 0), "b_msb": (0, 1), "anc0": (0, 2),
    "a_lsb": (1, 0), "b_lsb": (1, 1), "anc1": (1, 2),
}


def _x_erase(b: _Build, role: str, *fix: str):
    """Erase a qubit holding the XOR of the qubits in fix: X-measure it, then Z on each of them."""
    b.g("h", role)
    r = b.measure(role)
    for f in fix:
        b.g("z", f, cond=(r,))
    b.reset(role)


def _frame_out(b: _Build, a: str, d: str, anc: str):
    """Bell frame of the adjacent pair (a, d), then move d onto the |0> site anc.

    After it a holds the X-parity and d (at anc's old site) the Z-parity; anc sits between them.
    """
    b.cx(a, d)
    b.cx(d, anc)
    _x_erase(b, d, anc)
    b.pos[d], b.pos[anc] = b.pos[anc], b.pos[d]
    b.g("h", a)


def _frame_in(b: _Build, a: str, d: str, anc: str, cond: tuple[int, ...] = ()):
    """Undo _frame_out, with CZ(a, d)^cond folded in: d lands on anc's site, which is |0>."""
    b.cx(d, anc)
    b.g("h", a)
    if cond:
        b.cx(anc, a, cond=cond)
    b.cx(a, anc)
    _x_erase(b, d, anc, a)
    b.pos[d], b.pos[anc] = b.pos[anc], b.pos[d]


def _parity_square() -> Template:
    """Singlet-bit parity on a 2x2 data square with an ancilla column, in 16 CNOTs at CNOT depth 9.

    Each pair is Bell-framed in place (1 CNOT) and its Z-parity bit is copied one site out (1 CNOT),
    so the freed middle site neighbors both frame bits and takes a 3-CNOT AND. The lsb AND is erased
    by an X measurement; its CZ phase fix is one conditioned CX folded into the lsb unframe.
    """
    b = _Build(TILE_SQUARE)
    a1, b1, t1, a0, b0, t0 = "a_msb", "b_msb", "anc0", "a_lsb", "b_lsb", "anc1"
    _frame_out(b, a1, b1, t1)
    _frame_out(b, a0, b0, t0)
    _margolus(b, lambda: b.cx(a1, t1), lambda: b.cx(b1, t1), t1)
    _margolus(b, lambda: b.cx(a0, t0), lambda: b.cx(b0, t0), t0)
    b.cx(t0, t1)
    out = b.measure(t1)
    b.reset(t1)
    b.g("h", t0)
    r = b.measure(t0)
    b.reset(t0)
    _frame_in(b, a1, b1, t1)
    _frame_in(b, a0, b0, t0, cond=(r,))
    return b.template(
        "parity_square",
        (out,),
        16,
        9,
        "data square; in-place Bell frames with a 1-CNOT copy-move free the middle column for both ANDs; "
        "lsb AND erased by X measurement with its CZ fix folded into the unframe",
        align_cx=True,
    )


def _cm_fredkin(b: _Build, q0: str, q1: str, q2: str) -> None:
    """Cruz-Murta 8-CNOT linear end-controlled Fredkin (q2=ctrl, q0/q1=targets).

    Source: Zenodo 10.5281/zenodo.10047422, LIN-CON EDGE/CX-8_D-18_RX-13_RZ-9_ID-ae623a9e49.qasm.
    Exact in Q(sqrt(2), i) using only existing schur.gates primitives.
    """
    b.g("sdg", q0); b.g("x", q0); b.g("sxdg", q2); b.g("sdg", q2)
    b.cx(q1, q2)
    b.g("s", q1); b.g("sxdg", q1)
    b.cx(q0, q1)
    b.seq("h s t h", q0); b.g("s", q1); b.seq("h tdg h", q1)
    b.cx(q0, q1)
    b.seq("h t h", q0); b.seq("h tdg h", q2); b.g("z", q2)
    b.cx(q1, q2)
    b.seq("h t h", q1)
    b.cx(q0, q1)
    b.seq("h s t h", q0); b.g("z", q2)
    b.cx(q1, q2)
    b.g("x", q1)
    b.cx(q0, q1)
    b.seq("h s t h", q0); b.g("s", q1)
    b.cx(q0, q1)
    b.g("sxdg", q1); b.g("s", q2); b.g("sx", q2); b.g("s", q2)


def _cruz_murta_bell() -> Template:
    roles = {
        "anc0": (0, 0), "a_msb": (0, 1), "b_msb": (0, 2),
        "anc1": (1, 0), "a_lsb": (1, 1), "b_lsb": (1, 2),
    }
    b = _Build(roles)
    b.g("h", "anc0")
    b.cx("anc0", "anc1")
    _cm_fredkin(b, "b_msb", "a_msb", "anc0")
    _cm_fredkin(b, "b_lsb", "a_lsb", "anc1")
    b.g("h", "anc0")
    b.g("h", "anc1")
    c0 = b.measure("anc0")
    c1 = b.measure("anc1")
    b.reset("anc0", "anc1")
    return b.template(
        "cruz_murta_bell",
        (c0, c1),
        17,
        9,
        "Bell-state ancilla pair with two 8-CNOT Cruz-Murta linear end-controlled Fredkins, X-basis parity readout, zero conditioned gates",
    )


TEMPLATES: dict[str, Template] = {
    t.name: t
    for t in (
        _fredkin_naive(),
        _parity_margolus(),
        _parity_mbu(),
        _parity_mbu_aligned(),
        _parity_square(),
        _cruz_murta_bell(),
    )
}
BASELINE = "fredkin_naive"
# parity_square ties on CNOTs and is shallower, but its data-square tile costs extra routing on the
# domino layouts, and the relabel tests are written for the spread tile. So BEST is the spread-tile pick.
BEST = min(
    (n for n in TEMPLATES if n != "parity_square"), key=lambda n: (TEMPLATES[n].cnot_count, TEMPLATES[n].cnot_depth)
)
