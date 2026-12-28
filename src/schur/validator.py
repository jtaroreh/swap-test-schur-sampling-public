"""Translation validator for a physical Schedule.

It shares no code with any router. It imports only the standard library and the pure
data in schur.types, and re-derives grid adjacency and token tracking on its own.
It checks placement, locality, and bookkeeping. It does not check quantum correctness.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional, Union

from schur.types import Gate, Macro, Qutrit, Schedule, Site, Tag

Token = tuple[Qutrit, str]
DATA_ROLES = ("a_msb", "a_lsb", "b_msb", "b_lsb")

SYMMETRIES: dict[str, Callable[[Site], Site]] = {
    "identity": lambda s: (s[0], s[1]),
    "rot90": lambda s: (s[1], -s[0]),
    "rot180": lambda s: (-s[0], -s[1]),
    "rot270": lambda s: (-s[1], s[0]),
    "flip_rows": lambda s: (-s[0], s[1]),
    "flip_cols": lambda s: (s[0], -s[1]),
    "transpose": lambda s: (s[1], s[0]),
    "antitranspose": lambda s: (-s[1], -s[0]),
}


@dataclass
class ValidationResult:
    errors: list[str]
    max_split_steps: int
    final_home: dict[Qutrit, tuple[Site, Site]]

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class Template:
    name: str
    kind: str
    roles: dict[str, Site]
    final_roles: dict[str, Site]
    layers: tuple[tuple[Gate, ...], ...]
    outcome_cbits: tuple[int, ...]


def load_manifest(manifest: Union[dict, str, Path]) -> tuple[list[Template], list[str]]:
    """Parse a manifest (a dict or a JSON path) into templates plus errors for malformed ones."""
    if not isinstance(manifest, dict):
        manifest = json.loads(Path(manifest).read_text())
    templates, errors = [], []
    for raw in manifest.get("templates", []):
        t = Template(
            name=raw["name"],
            kind=raw["kind"],
            roles={r: tuple(s) for r, s in raw["roles"].items()},
            final_roles={r: tuple(s) for r, s in raw["final_roles"].items()},
            layers=tuple(
                tuple(
                    Gate(g["name"], tuple(tuple(s) for s in g["sites"]), g.get("cbit"), tuple(g.get("condition") or ()))
                    for g in layer
                )
                for layer in raw["layers"]
            ),
            outcome_cbits=tuple(raw["outcome_cbits"]),
        )
        problem = _template_problem(t)
        if problem:
            errors.append(f"manifest template '{t.name}': {problem}; template skipped")
        else:
            templates.append(t)
    return templates, errors


def _template_problem(t: Template) -> Optional[str]:
    if t.kind == "swap_test" and not set(DATA_ROLES) <= set(t.roles):
        return f"roles must include {', '.join(DATA_ROLES)}"
    # The SWAP-test verifier writes final_roles over every role; hand-written fixtures name only data roles.
    if set(t.final_roles) not in (set(DATA_ROLES) & set(t.roles), set(t.roles)):
        return "final_roles must name exactly the data roles, or exactly every role"
    role_sites = set(t.roles.values())
    if len(role_sites) != len(t.roles):
        return "two roles share a site"
    finals = list(t.final_roles.values())
    if len(set(finals)) != len(finals) or not set(finals) <= role_sites:
        return "final_roles sites must be distinct role sites"
    touched = {s for layer in t.layers for g in layer for s in g.sites}
    if not touched:
        return "template has no gates"
    if not touched <= role_sites:
        return f"gates touch non-role sites {sorted(touched - role_sites)}"
    return None


def _adjacent(a: Site, b: Site) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def _fmt_gate(g: Gate) -> str:
    s = g.name + "->".join(f"({r},{c})" for r, c in g.sites)
    if g.cbit is not None:
        s += f"->c{g.cbit}"
    if g.condition:
        s += " if c" + "^c".join(str(c) for c in g.condition)
    return s


def _gate_key(g: Gate) -> tuple:
    return (g.name, g.sites, g.cbit is None, g.cbit or 0, tuple(sorted(g.condition)))


def _where(i: int, m: Macro) -> str:
    return f"macro {i} ({m.kind}, t={m.start}..{m.start + len(m.layers) - 1})"


@dataclass
class _Placement:
    template: Template
    sym: str
    site: Callable[[Site], Site]


class _Run:
    def __init__(self, schedule: Schedule, templates: list[Template]):
        self.rows, self.cols = schedule.initial.rows, schedule.initial.cols
        self.templates = templates
        self.errors: list[str] = []
        self.token_at: dict[Site, Token] = {}
        self.site_of: dict[Token, Site] = {}
        self.split_since: dict[Qutrit, int] = {}
        self.max_split = 0
        self.test_times: dict[int, int] = {}
        # Per qutrit: the pair of the latest swap_test on it, and the time step that test ends.
        self.last_test: dict[Qutrit, tuple[frozenset, int]] = {}
        # Per site: the step at which the latest macro using it ends.
        self.busy_until: dict[Site, int] = {}

    def inside(self, s: Site) -> bool:
        return 0 <= s[0] < self.rows and 0 <= s[1] < self.cols

    def move(self, i: int, m: Macro, mapping: dict[Site, Site]) -> None:
        """Move every token on a source site to its target site, keeping tokens and sites in bijection."""
        moving = {dst: self.token_at.pop(src) for src, dst in mapping.items() if src in self.token_at}
        for dst, token in moving.items():
            if dst in self.token_at or not self.inside(dst):
                self.errors.append(
                    f"{_where(i, m)}: moving {token} onto {dst} breaks token tracking "
                    f"({'outside the grid' if not self.inside(dst) else f'it holds {self.token_at[dst]}'})"
                )
                continue
            self.token_at[dst] = token
            self.site_of[token] = dst
        end = m.start + len(m.layers)
        for q in sorted({q for q, _ in moving.values()}):
            intact = _adjacent(self.site_of[(q, "msb")], self.site_of[(q, "lsb")])
            if not intact and q not in self.split_since:
                self.split_since[q] = end
            elif intact and q in self.split_since:
                self.max_split = max(self.max_split, end - self.split_since.pop(q))


def _apply_swap(run: _Run, i: int, m: Macro) -> None:
    if m.test is not None or m.outcome_cbits:
        run.errors.append(f"{_where(i, m)}: a swap macro must not carry `test` or `outcome_cbits`")
    first = m.layers[0][0] if m.layers and m.layers[0] else None
    if first is None or len(first.sites) != 2:
        run.errors.append(f"{_where(i, m)}: swap expansion must start with one cx on two sites")
        return
    a, b = first.sites
    expected = ((Gate("cx", (a, b)),), (Gate("cx", (b, a)),), (Gate("cx", (a, b)),))
    if tuple(m.layers) != expected:
        got = " ; ".join(", ".join(_fmt_gate(g) for g in layer) for layer in m.layers)
        run.errors.append(
            f"{_where(i, m)} sites {a},{b}: swap expansion must be exactly "
            f"cx{a}->{b} ; cx{b}->{a} ; cx{a}->{b} in three one-gate layers, got {got}"
        )
        return
    run.move(i, m, {a: b, b: a})


def _apply_move(run: _Run, i: int, m: Macro) -> None:
    """A token steps from a onto a free neighbor b. Sound only because every free site is |0>."""
    if m.test is not None or m.outcome_cbits:
        run.errors.append(f"{_where(i, m)}: a move macro must not carry `test` or `outcome_cbits`")
    first = m.layers[0][0] if m.layers and m.layers[0] else None
    if first is None or len(first.sites) != 2:
        run.errors.append(f"{_where(i, m)}: move expansion must start with one cx on two sites")
        return
    a, b = first.sites
    expected = ((Gate("cx", (a, b)),), (Gate("cx", (b, a)),))
    if tuple(m.layers) != expected:
        got = " ; ".join(", ".join(_fmt_gate(g) for g in layer) for layer in m.layers)
        run.errors.append(
            f"{_where(i, m)} sites {a},{b}: move expansion must be exactly "
            f"cx{a}->{b} ; cx{b}->{a} in two one-gate layers, got {got}"
        )
        return
    if a not in run.token_at:
        run.errors.append(f"{_where(i, m)}: move from {a}, which holds no token")
        return
    if b in run.token_at:
        run.errors.append(f"{_where(i, m)}: move onto {b}, which holds {run.token_at[b]} and so may not be |0>")
        return
    run.move(i, m, {a: b})


TELEPORT_MAX_FREE = 12  # verification/teleport/verify.py proves the gadget for 1..12 free sites


def _teleport_expansion(p: list[Site], base: int) -> tuple[tuple[Gate, ...], ...]:
    """The canonical teleport of the qubit on p[0] to p[-1], re-derived here from the gadget's definition.

    L = len(p) - 1 free sites. Bell measurements start at index `odd` and every second index after,
    Bell pairs start one later. Odd L first copies p[0] onto p[1] and measures p[0] in the X basis.
    """
    L = len(p) - 1
    odd = L % 2
    meas = range(odd, L, 2)
    pairs = range(odd + 1, L, 2)
    x_bits = tuple(base + b + 1 for b in meas)
    z_bits = tuple(sorted([base + b for b in meas] + ([base] if odd else [])))
    layers = (
        [Gate("h", (p[a],)) for a in pairs],
        [Gate("cx", (p[0], p[1]))] * odd + [Gate("cx", (p[a], p[a + 1])) for a in pairs],
        [Gate("h", (p[0],))] * odd + [Gate("cx", (p[b], p[b + 1])) for b in meas],
        [Gate("h", (p[b],)) for b in meas],
        [Gate("measure", (p[k],), base + k) for k in range(L)],
        [Gate("reset", (p[k],)) for k in range(L)] + [Gate("x", (p[L],), None, x_bits)] * bool(x_bits),
        [Gate("z", (p[L],), None, z_bits)],
    )
    return tuple(tuple(layer) for layer in layers if layer)


def _cx_path(m: Macro) -> Optional[list[Site]]:
    """The simple path whose edges are exactly the macro's cx pairs, each used once, or None."""
    edges = [frozenset(g.sites) for layer in m.layers for g in layer if g.name == "cx"]
    if not edges or len(set(edges)) != len(edges) or any(len(e) != 2 for e in edges):
        return None
    nbrs: dict[Site, list[Site]] = defaultdict(list)
    for e in edges:
        a, b = sorted(e)
        nbrs[a].append(b)
        nbrs[b].append(a)
    ends = sorted(s for s, ns in nbrs.items() if len(ns) == 1)
    if len(ends) != 2 or any(len(ns) > 2 for ns in nbrs.values()):
        return None
    path, prev = [ends[0]], None
    while len(path) <= len(edges):
        nxt = [s for s in nbrs[path[-1]] if s != prev]
        if not nxt:
            break
        prev = path[-1]
        path.append(nxt[0])
    return path if len(path) == len(edges) + 1 and len(set(path)) == len(path) else None


def _layers_equal(a, b) -> bool:
    return len(a) == len(b) and all(Counter(map(_gate_key, x)) == Counter(map(_gate_key, y)) for x, y in zip(a, b))


def _apply_teleport(run: _Run, i: int, m: Macro) -> None:
    """A token jumps from path[0] to path[-1] through free sites by Bell measurements and Pauli feedforward.

    Sound only because every free site is |0> (the gadget's precondition) and the gadget resets every
    site it measured, so free sites stay |0>.
    """
    if m.test is not None or m.outcome_cbits:
        run.errors.append(f"{_where(i, m)}: a teleport macro must not carry `test` or `outcome_cbits`")
    path = _cx_path(m)
    if path is None:
        run.errors.append(f"{_where(i, m)}: teleport cx gates must form one simple path, each edge once")
        return
    L = len(path) - 1
    apart = [(a, b) for a, b in zip(path, path[1:]) if not _adjacent(a, b)]
    if apart:
        run.errors.append(f"{_where(i, m)}: teleport path sites {apart[0]} are not grid neighbors")
        return
    if L > TELEPORT_MAX_FREE:
        run.errors.append(f"{_where(i, m)}: teleport through {L} free sites, but only 1..{TELEPORT_MAX_FREE} are verified")
        return
    bits = [g.cbit for layer in m.layers for g in layer if g.cbit is not None]
    base = min(bits, default=0)
    for p in (path, path[::-1]):
        if _layers_equal(m.layers, _teleport_expansion(p, base)):
            break
    else:
        got = " ; ".join(", ".join(_fmt_gate(g) for g in layer) for layer in m.layers)
        run.errors.append(
            f"{_where(i, m)}: teleport along {path[0]}..{path[-1]} is not the canonical expansion "
            f"for {L} free sites with cbits from c{base} in either direction, got {got}"
        )
        return
    if p[0] not in run.token_at:
        run.errors.append(f"{_where(i, m)}: teleport from {p[0]}, which holds no token")
        return
    held = [s for s in p[1:] if s in run.token_at]
    if held:
        run.errors.append(
            f"{_where(i, m)}: teleport path site {held[0]} holds {run.token_at[held[0]]} and so may not be |0>"
        )
        return
    run.move(i, m, {p[0]: p[-1]})


def _match(m: Macro, t: Template, sym: str) -> tuple[Optional[_Placement], int, str]:
    """Place t under sym onto m. Returns (placement or None, layers matched, mismatch message)."""
    f0 = SYMMETRIES[sym]
    t_sites = [f0(s) for layer in t.layers for g in layer for s in g.sites]
    m_sites = [s for layer in m.layers for g in layer for s in g.sites]
    if not m_sites:
        return None, -1, "macro has no gates"
    lo_m, lo_t = min(m_sites), min(t_sites)
    dr, dc = lo_m[0] - lo_t[0], lo_m[1] - lo_t[1]

    def f(s: Site) -> Site:
        r, c = f0(s)
        return (r + dr, c + dc)

    t_bits = [g.cbit for layer in t.layers for g in layer if g.cbit is not None]
    t_bits += [c for layer in t.layers for g in layer for c in g.condition]
    m_bits = [g.cbit for layer in m.layers for g in layer if g.cbit is not None]
    m_bits += [c for layer in m.layers for g in layer for c in g.condition]
    if t_bits and m_bits:
        offset = min(m_bits) - min(t_bits)
    elif t.outcome_cbits and m.outcome_cbits:
        offset = min(m.outcome_cbits) - min(t.outcome_cbits)
    else:
        offset = 0
    head = f"'{t.name}' under {sym} translated by ({dr},{dc}) with cbit offset {offset}"
    if len(m.layers) != len(t.layers):
        return None, -1, f"{head}: macro has {len(m.layers)} layers, template has {len(t.layers)}"
    for k, (ml, tl) in enumerate(zip(m.layers, t.layers)):
        placed = [
            Gate(g.name, tuple(f(s) for s in g.sites), None if g.cbit is None else g.cbit + offset,
                 tuple(c + offset for c in g.condition))
            for g in tl
        ]
        want = Counter(_gate_key(g) for g in placed)
        got = Counter(_gate_key(g) for g in ml)
        if want != got:
            by_key = {_gate_key(g): g for g in (*placed, *ml)}
            detail = []
            if want - got:
                detail.append("expected " + ", ".join(_fmt_gate(by_key[key]) for key in sorted(want - got)))
            if got - want:
                detail.append("found " + ", ".join(_fmt_gate(by_key[key]) for key in sorted(got - want)))
            return None, k, f"{head}: layer {k} (t={m.start + k}) {' but '.join(detail)}"
    want_out = sorted(c + offset for c in t.outcome_cbits)
    if sorted(m.outcome_cbits) != want_out:
        return None, len(t.layers), f"{head}: outcome_cbits {list(m.outcome_cbits)}, template gives {want_out}"
    return _Placement(t, sym, f), len(t.layers), ""


def _role_errors(run: _Run, m: Macro, p: _Placement) -> list[str]:
    placed = {role: p.site(s) for role, s in p.template.roles.items()}
    errors = []
    for role, s in sorted(placed.items()):
        if role not in DATA_ROLES and s in run.token_at:
            errors.append(f"ancilla role {role} at {s} holds token {run.token_at[s]}")
    qutrits = []
    for side in ("a", "b"):
        ms, ls = placed[f"{side}_msb"], placed[f"{side}_lsb"]
        mt, lt = run.token_at.get(ms), run.token_at.get(ls)
        q = mt[0] if mt else None
        if (mt, lt) != ((q, "msb"), (q, "lsb")):
            errors.append(
                f"data roles {side}_msb at {ms} and {side}_lsb at {ls} must hold the msb and lsb of one qutrit, "
                f"but hold {mt} and {lt}"
            )
        else:
            qutrits.append(q)
    if len(qutrits) == 2 and set(qutrits) != set(m.test):
        errors.append(f"data roles hold qutrits {qutrits[0]} and {qutrits[1]}, but test is {tuple(m.test)}")
    return errors


def _apply_swap_test(run: _Run, i: int, m: Macro) -> None:
    measure_times = [m.start + k for k, layer in enumerate(m.layers) for g in layer if g.cbit in m.outcome_cbits]
    run.test_times[i] = max(measure_times, default=m.start + len(m.layers) - 1)
    if m.test is None or len(m.test) != 2 or m.test[0] == m.test[1]:
        run.errors.append(f"{_where(i, m)}: `test` must name two distinct qutrits, got {m.test}")
        return
    matches, best = [], (-2, "no manifest template of kind 'swap_test'")
    for t in run.templates:
        if t.kind != "swap_test":
            continue
        for sym in SYMMETRIES:
            p, score, why = _match(m, t, sym)
            if p:
                matches.append(p)
            elif score > best[0]:
                best = (score, why)
    for q in m.test:
        run.last_test[q] = (frozenset(m.test), m.start + len(m.layers))
    if not matches:
        run.errors.append(f"{_where(i, m)}: matches no manifest template; closest is {best[1]}")
        return
    role_errors = []
    for p in matches:
        errs = _role_errors(run, m, p)
        if not errs:
            run.move(i, m, {p.site(p.template.roles[r]): p.site(s) for r, s in p.template.final_roles.items()})
            return
        role_errors.append(errs)
    p = matches[0]
    run.errors.append(
        f"{_where(i, m)} placed as '{p.template.name}' under {p.sym}: " + "; ".join(role_errors[0])
    )


def _apply_relabel(run: _Run, i: int, m: Macro) -> None:
    """Exchange the names of two qutrits, with no gates.

    Right after a SWAP test of (a, b) the state is an eigenstate of SWAP_ab, so exchanging the
    two qutrits is a global phase. That holds only while the latest test on each of a and b is
    that one test, and only once it has ended. The relabel is also rejected while any site that
    holds a or b is inside another macro, so the names never change under a running operation.
    """
    if m.layers or m.outcome_cbits:
        run.errors.append(f"{_where(i, m)}: a relabel macro has no layers and no `outcome_cbits`")
        return
    if m.test is None or len(m.test) != 2 or m.test[0] == m.test[1]:
        run.errors.append(f"{_where(i, m)}: `test` must name two distinct qutrits, got {m.test}")
        return
    a, b = m.test
    pair = frozenset(m.test)
    for q in (a, b):
        last = run.last_test.get(q)
        if last is None or last[0] != pair:
            seen = "no swap_test" if last is None else f"a swap_test of {tuple(sorted(last[0]))}"
            run.errors.append(f"{_where(i, m)}: relabel of {(a, b)} is not fresh: the latest test on qutrit {q} is {seen}")
            return
        if m.start < last[1]:
            run.errors.append(f"{_where(i, m)}: relabel at t={m.start} before the test of {(a, b)} ends at t={last[1]}")
            return
    for q in (a, b):
        for half in ("msb", "lsb"):
            site = run.site_of[(q, half)]
            if run.busy_until.get(site, 0) > m.start:
                run.errors.append(
                    f"{_where(i, m)}: relabel of {(a, b)} at t={m.start} while site {site}, which holds {(q, half)}, "
                    f"is used by a macro until t={run.busy_until[site]}"
                )
                return
    run.move(i, m, {
        run.site_of[(x, half)]: run.site_of[(y, half)]
        for x, y in ((a, b), (b, a)) for half in ("msb", "lsb")
    })


@dataclass(frozen=True)
class KindRule:
    tag: Tag
    apply: Callable[[_Run, int, Macro], None]


KINDS: dict[str, KindRule] = {
    "swap": KindRule(Tag.ROUTING, _apply_swap),
    "move": KindRule(Tag.ROUTING, _apply_move),
    "teleport": KindRule(Tag.ROUTING, _apply_teleport),
    "swap_test": KindRule(Tag.ENCODING, _apply_swap_test),
    "relabel": KindRule(Tag.ROUTING, _apply_relabel),
}


def _check_layout(run: _Run, schedule: Schedule) -> None:
    lay = schedule.initial
    if lay.rows < 1 or lay.cols < 1:
        run.errors.append(f"initial layout: grid {lay.rows}x{lay.cols} is empty")
    n = len(lay.home)
    if set(lay.home) != set(range(n)):
        run.errors.append(f"initial layout: qutrit labels {sorted(lay.home)} are not 0..{n - 1}")
    for q, (msb, lsb) in sorted(lay.home.items()):
        for token, s in (((q, "msb"), msb), ((q, "lsb"), lsb)):
            if not run.inside(s):
                run.errors.append(f"initial layout: {token} at {s} is outside the {lay.rows}x{lay.cols} grid")
            elif s in run.token_at:
                run.errors.append(f"initial layout: site {s} holds both {run.token_at[s]} and {token}")
            else:
                run.token_at[s] = token
                run.site_of[token] = s
        if not _adjacent(msb, lsb):
            run.errors.append(f"initial layout: qutrit {q} msb {msb} and lsb {lsb} are not grid neighbors")


def _check_gates(run: _Run, schedule: Schedule) -> None:
    used: dict[tuple[int, Site], tuple[int, Gate]] = {}
    writes: dict[int, list[tuple[int, int, Site]]] = defaultdict(list)
    reads: list[tuple[int, int, Gate]] = []
    measured_at: dict[int, int] = {}
    for i, m in enumerate(schedule.macros):
        if m.start < 0:
            run.errors.append(f"{_where(i, m)}: start time is negative")
        for k, layer in enumerate(m.layers):
            t = m.start + k
            for g in layer:
                here = f"{_where(i, m)} t={t} gate {_fmt_gate(g)}"
                if not 1 <= len(g.sites) <= 2:
                    run.errors.append(f"{here}: a gate acts on one or two sites, not {len(g.sites)}")
                outside = [s for s in g.sites if not run.inside(s)]
                if outside:
                    run.errors.append(f"{here}: sites {outside} are outside the {run.rows}x{run.cols} grid")
                if len(g.sites) == 2 and g.name != "cx":
                    run.errors.append(f"{here}: the only two-site gate allowed is cx")
                if g.name == "cx" and (len(g.sites) != 2 or not _adjacent(*g.sites)):
                    run.errors.append(f"{here}: cx must join two grid neighbors, sites {list(g.sites)} are not")
                if g.name == "cx" and m.kind not in KINDS:
                    run.errors.append(f"{here}: cx inside a macro of unknown kind '{m.kind}'")
                if (g.name == "measure") != (g.cbit is not None):
                    run.errors.append(f"{here}: exactly the measure gates write a classical bit")
                for s in set(g.sites):
                    if (t, s) in used:
                        j, other = used[(t, s)]
                        run.errors.append(
                            f"{here}: site {s} at t={t} is already used by macro {j} gate {_fmt_gate(other)}"
                        )
                    else:
                        used[(t, s)] = (i, g)
                if g.cbit is not None:
                    writes[g.cbit].append((t, i, g.sites[0] if g.sites else None))
                if g.condition:
                    reads.append((t, i, g))
    for bit, ws in sorted(writes.items()):
        measured_at[bit] = min(w[0] for w in ws)
        if len(ws) > 1:
            run.errors.append(
                f"classical bit c{bit} is written by {len(ws)} measurements: "
                + ", ".join(f"macro {i} at t={t} site {s}" for t, i, s in ws)
            )
    for t, i, g in reads:
        for bit in g.condition:
            w = measured_at.get(bit)
            if w is None or w >= t:
                when = "is never measured" if w is None else f"is first measured at t={w}"
                run.errors.append(
                    f"{_where(i, schedule.macros[i])} t={t} gate {_fmt_gate(g)} on {list(g.sites)}: "
                    f"condition reads c{bit}, which {when}, not before t={t}"
                )


def _check_intervals(run: _Run, schedule: Schedule) -> None:
    by_site: dict[Site, list[tuple[int, int, int]]] = defaultdict(list)
    for i, m in enumerate(schedule.macros):
        for s in {s for layer in m.layers for g in layer for s in g.sites}:
            by_site[s].append((m.start, m.start + len(m.layers), i))
    clashes: dict[tuple[int, int], list[Site]] = defaultdict(list)
    for s, spans in by_site.items():
        spans.sort()
        last_end, last = -1, None
        for start, end, i in spans:
            if start < last_end:
                clashes[(last, i)].append(s)
            if end > last_end:
                last_end, last = end, i
    for (j, i), sites in sorted(clashes.items()):
        mj, mi = schedule.macros[j], schedule.macros[i]
        run.errors.append(
            f"{_where(j, mj)} and {_where(i, mi)} both use sites {sorted(sites)} and overlap in time"
        )


def _check_tests(run: _Run, schedule: Schedule, expected_tests: list[tuple[Qutrit, Qutrit]]) -> None:
    order = [i for i, m in enumerate(schedule.macros) if m.kind == "swap_test"]
    for pos, (i, want) in enumerate(zip(order, expected_tests)):
        got = schedule.macros[i].test
        if got is None or set(got) != set(want):
            run.errors.append(
                f"{_where(i, schedule.macros[i])}: swap_test number {pos} tests {got}, "
                f"but expected_tests[{pos}] is {tuple(want)}"
            )
    if len(order) != len(expected_tests):
        run.errors.append(f"schedule has {len(order)} swap_test macros, but expected_tests has {len(expected_tests)}")
    for prev, nxt in zip(order, order[1:]):
        if run.test_times[nxt] < run.test_times[prev]:
            run.errors.append(
                f"{_where(nxt, schedule.macros[nxt])} measures its outcome at t={run.test_times[nxt]}, before "
                f"{_where(prev, schedule.macros[prev])} at t={run.test_times[prev]}, "
                "but comes after it in list order"
            )


def validate(
    schedule: Schedule,
    expected_tests: list[tuple[Qutrit, Qutrit]],
    manifest: Union[dict, str, Path],
    fresh: Iterable[tuple[Qutrit, Qutrit]] = (),
) -> ValidationResult:
    """`fresh` names pairs whose test is the latest on both qutrits before the schedule starts.

    Only a caller that checks a fragment of a longer schedule passes it. A relabel of any
    other pair needs a test of that pair inside `schedule`.
    """
    templates, manifest_errors = load_manifest(manifest)
    run = _Run(schedule, templates)
    run.errors.extend(manifest_errors)
    for pair in fresh:
        for q in pair:
            run.last_test[q] = (frozenset(pair), 0)
    _check_layout(run, schedule)
    if run.errors:
        return ValidationResult(run.errors, 0, {})
    _check_gates(run, schedule)
    _check_intervals(run, schedule)
    for i in sorted(range(len(schedule.macros)), key=lambda i: (schedule.macros[i].start, i)):
        m = schedule.macros[i]
        rule = KINDS.get(m.kind)
        if rule is None:
            run.errors.append(f"{_where(i, m)}: unknown kind '{m.kind}' (known: {', '.join(KINDS)})")
            continue
        if m.tag != rule.tag:
            run.errors.append(f"{_where(i, m)}: kind '{m.kind}' must have tag {rule.tag.name}, got {m.tag.name}")
        rule.apply(run, i, m)
        end = m.start + len(m.layers)
        for site in {site for layer in m.layers for g in layer for site in g.sites}:
            run.busy_until[site] = max(run.busy_until.get(site, 0), end)
    _check_tests(run, schedule, expected_tests)
    horizon = max((m.start + len(m.layers) for m in schedule.macros), default=0)
    n = len(schedule.initial.home)
    for q, since in sorted(run.split_since.items()):
        run.max_split = max(run.max_split, horizon - since)
        msb, lsb = run.site_of[(q, "msb")], run.site_of[(q, "lsb")]
        run.errors.append(
            f"end of schedule (t={horizon}): qutrit {q} is split, msb at {msb} and lsb at {lsb} "
            f"are not grid neighbors (split since t={since})"
        )
    final_home = {q: (run.site_of[(q, "msb")], run.site_of[(q, "lsb")]) for q in range(n)}
    return ValidationResult(run.errors, run.max_split, final_home)
