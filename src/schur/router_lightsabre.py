"""LightSABRE routers (online and offline) and schedule verification."""
from __future__ import annotations

from collections import defaultdict
from typing import Optional, Sequence

from qiskit import QuantumCircuit
from qiskit.transpiler import CouplingMap, Layout as QiskitLayout, PassManager
from qiskit.transpiler.passes import (
    ApplyLayout,
    EnlargeWithAncilla,
    FullAncillaAllocation,
    SabreLayout,
    SabreSwap,
    SetLayout,
)

from .gates import GATES
from .grid import domino_layout
from .router_baseline import LAYOUTS
from .swap_test import TEMPLATES
from .symmetry import FreshSymmetryTracker
from .telemetry import RelabelTelemetry
from .types import Gate, Layout, Macro, Qutrit, Schedule, Site, Tag, TraceEvent


def _cruz_murta_unitary_ops() -> tuple[tuple[str, tuple[str, ...]], ...]:
    template = TEMPLATES["cruz_murta_bell"]
    site_to_role = {site: role for role, site in template.roles.items()}
    return tuple(
        (g.name, tuple(site_to_role[s] for s in g.sites))
        for layer in template.layers
        for g in layer
        if g.name not in ("measure", "reset")
    )


_CRUZ_MURTA_UNITARY_OPS = _cruz_murta_unitary_ops()


def _site(p: int, cols: int) -> Site:
    return (p // cols, p % cols)


def _idx(s: Site, cols: int) -> int:
    return s[0] * cols + s[1]


def _initial_v_to_p(initial: Layout, n: int) -> list[int]:
    num_qubits = initial.rows * initial.cols
    v_to_p = [-1] * num_qubits
    used: set[int] = set()
    for q in range(n):
        msb, lsb = initial.home[q]
        p0, p1 = _idx(msb, initial.cols), _idx(lsb, initial.cols)
        v_to_p[2 * q] = p0
        v_to_p[2 * q + 1] = p1
        used.add(p0)
        used.add(p1)
    free = [p for p in range(num_qubits) if p not in used]
    for offset, p in enumerate(free):
        v_to_p[2 * n + offset] = p
    return v_to_p


def _emit_cruz_murta_unitary(qc: QuantumCircuit, role_to_v: dict[str, int]) -> None:
    for name, roles in _CRUZ_MURTA_UNITARY_OPS:
        getattr(qc, name)(*(role_to_v[r] for r in roles))


def compact_center_layout(n: int) -> Layout:
    """Place n vertical dominoes closest to the center of the domino_layout(n) grid."""
    base = domino_layout(n)
    rows, cols = base.rows, base.cols
    r_center = (rows - 1) / 2
    c_center = (cols - 1) / 2
    slots = [(b, c) for b in range(rows // 2) for c in range(cols)]
    slots.sort(
        key=lambda item: (
            abs((2 * item[0] + 0.5) - r_center) + abs(item[1] - c_center),
            abs(item[1] - c_center),
            abs((2 * item[0] + 0.5) - r_center),
            item[0],
            item[1],
        )
    )
    if len(slots) < n or rows * cols - 2 * n < 2:
        raise ValueError(f"cannot place {n} compact vertical dominoes with >=2 ancillas on {rows}x{cols}")
    home = {q: ((2 * b, c), (2 * b + 1, c)) for q, (b, c) in enumerate(slots[:n])}
    return Layout(rows, cols, home)


def _route_circuit(
    qc: QuantumCircuit,
    v_to_p: Sequence[int],
    cm: CouplingMap,
    seed: int,
    trials: int = 8,
) -> QuantumCircuit:
    init_layout = QiskitLayout({qc.qubits[v]: p for v, p in enumerate(v_to_p)})
    pm = PassManager(
        [
            SetLayout(init_layout),
            FullAncillaAllocation(cm),
            EnlargeWithAncilla(),
            ApplyLayout(),
            SabreSwap(cm, heuristic="decay", seed=seed, trials=trials),
        ]
    )
    return pm.run(qc)


def _schedule_unitary_op(
    name: str,
    sites: tuple[Site, ...],
    site_next: dict[Site, int],
    t_floor: int,
) -> Macro:
    t0 = max((site_next.get(s, t_floor) for s in sites), default=t_floor)
    if name == "swap":
        s1, s2 = sites
        macro = Macro(
            "swap",
            Tag.ROUTING,
            t0,
            ((Gate("cx", (s1, s2)),), (Gate("cx", (s2, s1)),), (Gate("cx", (s1, s2)),)),
        )
        site_next[s1] = site_next[s2] = t0 + 3
        return macro
    macro = Macro("encoding_op", Tag.ENCODING, t0, ((Gate(name, sites),),))
    for s in sites:
        site_next[s] = t0 + 1
    return macro


def _make_swap_test_macro(
    anc0_site: Site,
    anc1_site: Site,
    c0: int,
    c1: int,
    pair: tuple[Qutrit, Qutrit],
    site_next: dict[Site, int],
    t_floor: int,
) -> Macro:
    t_meas = max(site_next.get(anc0_site, t_floor), site_next.get(anc1_site, t_floor))
    site_next[anc0_site] = site_next[anc1_site] = t_meas + 2
    return Macro(
        "swap_test",
        Tag.ENCODING,
        t_meas,
        (
            (Gate("measure", (anc0_site,), cbit=c0), Gate("measure", (anc1_site,), cbit=c1)),
            (Gate("reset", (anc0_site,)), Gate("reset", (anc1_site,))),
        ),
        test=pair,
        outcome_cbits=(c0, c1),
    )


class LightSabreOnline:
    """Online router invoking Qiskit's SabreSwap one SWAP test at a time with zero lookahead."""

    def __init__(
        self,
        n: int,
        layout: str = "grid",
        seed: int = 0,
        trials: int = 8,
        layout_strategy: str = "domino",
    ):
        if layout_strategy not in ("domino", "compact_center"):
            raise ValueError(f"unknown layout_strategy {layout_strategy!r}")
        if layout_strategy == "compact_center":
            if layout != "grid":
                raise ValueError(f"layout_strategy='compact_center' requires layout='grid', got {layout!r}")
            initial = compact_center_layout(n)
        else:
            initial = LAYOUTS[layout](n)
        self.n = n
        self.seed = seed
        self.trials = trials
        self.layout_strategy = layout_strategy
        self.rows, self.cols = initial.rows, initial.cols
        self.num_qubits = self.rows * self.cols
        if self.num_qubits - 2 * n < 2:
            raise ValueError(f"layout {layout} for n={n} has fewer than 2 ancilla sites")
        self.cm = CouplingMap.from_grid(self.rows, self.cols, bidirectional=True)
        self.v_to_p = _initial_v_to_p(initial, n)
        self.t = 0
        self.cbit = 0
        self.schedule = Schedule(initial)

    def home(self, q: Qutrit) -> tuple[Site, Site]:
        return (
            _site(self.v_to_p[2 * q], self.cols),
            _site(self.v_to_p[2 * q + 1], self.cols),
        )

    def on_event(self, event: TraceEvent) -> None:
        pass

    def observe(self, antisymmetric: bool) -> None:
        pass

    def finish(self) -> None:
        pass

    def _select_ancillas(self, i: Qutrit, j: Qutrit) -> tuple[int, int]:
        targets = [_site(self.v_to_p[v], self.cols) for v in (2 * i, 2 * i + 1, 2 * j, 2 * j + 1)]
        candidates = []
        for v in range(2 * self.n, self.num_qubits):
            r, c = _site(self.v_to_p[v], self.cols)
            dist = sum(abs(r - tr) + abs(c - tc) for tr, tc in targets)
            candidates.append((dist, r, c, v))
        candidates.sort()
        return candidates[0][3], candidates[1][3]

    def swap_test(self, i: Qutrit, j: Qutrit) -> Macro:
        anc0_v, anc1_v = self._select_ancillas(i, j)
        qc = QuantumCircuit(self.num_qubits)
        role_to_v = {
            "a_msb": 2 * i,
            "a_lsb": 2 * i + 1,
            "b_msb": 2 * j,
            "b_lsb": 2 * j + 1,
            "anc0": anc0_v,
            "anc1": anc1_v,
        }
        _emit_cruz_murta_unitary(qc, role_to_v)
        routed = _route_circuit(qc, self.v_to_p, self.cm, self.seed, self.trials)

        site_next: dict[Site, int] = {}
        unitary_macros: list[Macro] = []
        for inst in routed.data:
            sites = tuple(_site(routed.find_bit(q).index, self.cols) for q in inst.qubits)
            unitary_macros.append(_schedule_unitary_op(inst.operation.name, sites, site_next, self.t))

        self.v_to_p = list(routed.layout.final_index_layout(filter_ancillas=False))
        anc0_site = _site(self.v_to_p[anc0_v], self.cols)
        anc1_site = _site(self.v_to_p[anc1_v], self.cols)
        c0, c1 = self.cbit, self.cbit + 1
        self.cbit += 2
        test_macro = _make_swap_test_macro(anc0_site, anc1_site, c0, c1, (i, j), site_next, self.t)

        unitary_macros.sort(key=lambda m: m.start)
        self.schedule.macros.extend(unitary_macros)
        self.schedule.macros.append(test_macro)
        self.t = max(site_next.values(), default=self.t)
        return test_macro


class LightSabreOnlineRelabel(LightSabreOnline):
    """Online LightSABRE router testing 0-cost logical relabels of fresh SWAP-certified pairs."""

    def __init__(
        self,
        n: int,
        layout: str = "grid",
        seed: int = 0,
        trials: int = 8,
        layout_strategy: str = "domino",
        telemetry: Optional[RelabelTelemetry] = None,
    ):
        super().__init__(n, layout=layout, seed=seed, trials=trials, layout_strategy=layout_strategy)
        self.tracker = FreshSymmetryTracker()
        self.telemetry = telemetry
        self._current_stage: object = None

    @property
    def fresh(self) -> set[tuple[int, int]]:
        return self.tracker.fresh

    @fresh.setter
    def fresh(self, value: set[tuple[int, int]]) -> None:
        self.tracker.fresh = set(value)

    def on_swap_test_stage(self, stage: object) -> None:
        self._current_stage = stage

    def finish(self) -> None:
        if self.telemetry is not None:
            self.telemetry.finalize(self.tracker.fresh)

    def _swap_logical_v_to_p(self, a: Qutrit, b: Qutrit) -> None:
        self.v_to_p[2 * a], self.v_to_p[2 * b] = self.v_to_p[2 * b], self.v_to_p[2 * a]
        self.v_to_p[2 * a + 1], self.v_to_p[2 * b + 1] = self.v_to_p[2 * b + 1], self.v_to_p[2 * a + 1]

    def _route_trial(self, i: Qutrit, j: Qutrit) -> tuple[int, QuantumCircuit, tuple[int, int]]:
        anc0_v, anc1_v = self._select_ancillas(i, j)
        qc = QuantumCircuit(self.num_qubits)
        role_to_v = {
            "a_msb": 2 * i,
            "a_lsb": 2 * i + 1,
            "b_msb": 2 * j,
            "b_lsb": 2 * j + 1,
            "anc0": anc0_v,
            "anc1": anc1_v,
        }
        _emit_cruz_murta_unitary(qc, role_to_v)
        routed = _route_circuit(qc, self.v_to_p, self.cm, self.seed, self.trials)
        swaps = sum(1 for inst in routed.data if inst.operation.name == "swap")
        return swaps, routed, (anc0_v, anc1_v)

    def swap_test(self, i: Qutrit, j: Qutrit) -> Macro:
        stage = self._current_stage
        self._current_stage = None
        base_swaps, best_routed, best_ancs = self._route_trial(i, j)
        best_swaps, best_pair = base_swaps, None
        candidates = self.tracker.candidates_for(i, j)
        for pair in candidates:
            a, b = pair
            self._swap_logical_v_to_p(a, b)
            swaps, routed, ancs = self._route_trial(i, j)
            self._swap_logical_v_to_p(a, b)
            if swaps < best_swaps:
                best_swaps, best_pair, best_routed, best_ancs = swaps, pair, routed, ancs
        if best_pair is not None:
            self._swap_logical_v_to_p(*best_pair)
            self.schedule.macros.append(Macro("relabel", Tag.ROUTING, self.t, (), best_pair))
        if self.telemetry is not None:
            saved = base_swaps - best_swaps
            self.telemetry.record_opportunity(
                stage,
                len(candidates),
                best_pair is not None,
                cost_saved=saved,
                cnot_saved=3 * saved,
            )

        anc0_v, anc1_v = best_ancs
        site_next: dict[Site, int] = {}
        unitary_macros: list[Macro] = []
        for inst in best_routed.data:
            sites = tuple(_site(best_routed.find_bit(q).index, self.cols) for q in inst.qubits)
            unitary_macros.append(_schedule_unitary_op(inst.operation.name, sites, site_next, self.t))

        self.v_to_p = list(best_routed.layout.final_index_layout(filter_ancillas=False))
        anc0_site = _site(self.v_to_p[anc0_v], self.cols)
        anc1_site = _site(self.v_to_p[anc1_v], self.cols)
        c0, c1 = self.cbit, self.cbit + 1
        self.cbit += 2
        test_macro = _make_swap_test_macro(anc0_site, anc1_site, c0, c1, (i, j), site_next, self.t)

        unitary_macros.sort(key=lambda m: m.start)
        self.schedule.macros.extend(unitary_macros)
        self.schedule.macros.append(test_macro)
        self.t = max(site_next.values(), default=self.t)

        if self.telemetry is not None:
            prev_fresh = set(self.tracker.fresh)
            stats = self.tracker.record_swap_test(i, j, stage)
            self.telemetry.record_swap_test(i, j, stage, prev_fresh, stats)
        else:
            self.tracker.record_swap_test(i, j, stage)
        return test_macro


class LightSabreOffline:
    """Offline diagnostic router compiling an entire sequence of SWAP tests in one SabreSwap pass."""

    def __init__(
        self,
        n: int,
        layout: str = "grid",
        seed: int = 0,
        trials: int = 8,
        layout_strategy: str = "domino",
    ):
        if layout_strategy not in ("domino", "sabre_layout"):
            raise ValueError(f"unknown layout_strategy {layout_strategy!r}")
        self.n = n
        self.seed = seed
        self.trials = trials
        self.layout_strategy = layout_strategy
        self.initial = LAYOUTS[layout](n)
        self.rows, self.cols = self.initial.rows, self.initial.cols
        self.num_qubits = self.rows * self.cols
        if self.num_qubits - 2 * n < 2:
            raise ValueError(f"layout {layout} for n={n} has fewer than 2 ancilla sites")
        self.cm = CouplingMap.from_grid(self.rows, self.cols, bidirectional=True)
        self.v_to_p = _initial_v_to_p(self.initial, n) if layout_strategy != "sabre_layout" else []

    def route(self, pairs: Sequence[tuple[Qutrit, Qutrit]]) -> Schedule:
        if not pairs:
            return Schedule(self.initial, [])

        anc0_v, anc1_v = 2 * self.n, 2 * self.n + 1
        qc = QuantumCircuit(self.num_qubits, 2 * len(pairs))
        for k, (i, j) in enumerate(pairs):
            role_to_v = {
                "a_msb": 2 * i,
                "a_lsb": 2 * i + 1,
                "b_msb": 2 * j,
                "b_lsb": 2 * j + 1,
                "anc0": anc0_v,
                "anc1": anc1_v,
            }
            _emit_cruz_murta_unitary(qc, role_to_v)
            qc.barrier(anc0_v, anc1_v)
            qc.measure(anc0_v, 2 * k)
            qc.measure(anc1_v, 2 * k + 1)
            qc.reset(anc0_v)
            qc.reset(anc1_v)
            qc.barrier(anc0_v, anc1_v)

        if self.layout_strategy == "sabre_layout":
            pm = PassManager(
                [SabreLayout(self.cm, seed=self.seed, layout_trials=self.trials, swap_trials=self.trials)]
            )
            routed = pm.run(qc)
            init_idx = routed.layout.initial_index_layout(filter_ancillas=False)
            initial = Layout(
                self.rows,
                self.cols,
                {q: (_site(init_idx[2 * q], self.cols), _site(init_idx[2 * q + 1], self.cols)) for q in range(self.n)},
            )
        else:
            routed = _route_circuit(qc, self.v_to_p, self.cm, self.seed, self.trials)
            initial = self.initial

        site_next: dict[Site, int] = {}
        macros: list[Macro] = []
        in_meas = False
        block_sites: set[Site] = set()
        meas_records: list[tuple[Site, int]] = []
        reset_sites: list[Site] = []
        test_idx = 0

        for inst in routed.data:
            name = inst.operation.name
            sites = tuple(_site(routed.find_bit(q).index, self.cols) for q in inst.qubits)
            if name == "barrier":
                if not in_meas:
                    in_meas = True
                    block_sites = set(sites)
                    meas_records = []
                    reset_sites = []
                else:
                    in_meas = False
                    if len(meas_records) != 2 or len(reset_sites) != 2:
                        raise RuntimeError(
                            f"unexpected measure/reset count in test {test_idx}: "
                            f"{len(meas_records)} measures, {len(reset_sites)} resets"
                        )
                    (s0, c0), (s1, c1) = sorted(meas_records, key=lambda x: x[1])
                    if (c0, c1) != (2 * test_idx, 2 * test_idx + 1):
                        raise RuntimeError(
                            f"unexpected cbits {(c0, c1)} for test {test_idx}, "
                            f"expected {(2 * test_idx, 2 * test_idx + 1)}"
                        )
                    if set(reset_sites) != {s0, s1}:
                        raise RuntimeError(f"reset sites {reset_sites} do not match measured sites {(s0, s1)}")
                    macros.append(
                        _make_swap_test_macro(s0, s1, c0, c1, pairs[test_idx], site_next, 0)
                    )
                    test_idx += 1
            elif name == "measure":
                if not in_meas:
                    raise RuntimeError("measure encountered outside barrier block")
                cbit = routed.find_bit(inst.clbits[0]).index
                meas_records.append((sites[0], cbit))
            elif name == "reset":
                if not in_meas:
                    raise RuntimeError("reset encountered outside barrier block")
                reset_sites.append(sites[0])
            else:
                if in_meas and (set(sites) & block_sites):
                    raise RuntimeError(f"unexpected {name} on {sites} inside ancilla measurement block")
                macros.append(_schedule_unitary_op(name, sites, site_next, 0))

        if in_meas:
            raise RuntimeError("unterminated barrier block")
        if test_idx != len(pairs):
            raise RuntimeError(f"expected {len(pairs)} tests, got {test_idx}")

        macros.sort(key=lambda m: m.start)
        return Schedule(initial, macros)


def route_lightsabre_offline(
    pairs: Sequence[tuple[Qutrit, Qutrit]],
    n: int,
    layout: str = "grid",
    seed: int = 0,
    trials: int = 8,
    layout_strategy: str = "domino",
) -> Schedule:
    """Route a full sequence of SWAP tests in one SabreSwap pass."""
    return LightSabreOffline(n, layout=layout, seed=seed, trials=trials, layout_strategy=layout_strategy).route(pairs)


def analyze_free_site_swaps(schedule: Schedule) -> dict[str, int]:
    """Classify routing swaps as 0-CX, 2-CX, or 3-CX by conservatively tracking clean |0> sites."""
    rows, cols = schedule.initial.rows, schedule.initial.cols
    data_sites: set[Site] = {s for pair in schedule.initial.home.values() for s in pair}
    clean: set[Site] = {
        (r, c) for r in range(rows) for c in range(cols) if (r, c) not in data_sites
    }

    events: list[tuple[int, int, int, str, tuple[Site, ...]]] = []
    for idx, m in enumerate(schedule.macros):
        if m.kind == "swap":
            first = m.layers[0][0] if m.layers and m.layers[0] else None
            if first is not None and len(first.sites) == 2:
                events.append((m.start, 0, idx, "swap", first.sites))
        elif m.kind in ("encoding_op", "swap_test"):
            for k, layer in enumerate(m.layers):
                for g in layer:
                    events.append((m.start + k, 2 if g.name == "reset" else 1, idx, g.name, g.sites))
    events.sort()

    swaps_0cx = swaps_2cx = swaps_3cx = 0
    for _, _, _, name, sites in events:
        if name == "swap":
            s1, s2 = sites
            c1, c2 = s1 in clean, s2 in clean
            if c1 and c2:
                swaps_0cx += 1
            elif c1 != c2:
                swaps_2cx += 1
                if c1:
                    clean.discard(s1)
                    clean.add(s2)
                else:
                    clean.discard(s2)
                    clean.add(s1)
            else:
                swaps_3cx += 1
            d1, d2 = s1 in data_sites, s2 in data_sites
            if d1 != d2:
                if d1:
                    data_sites.discard(s1)
                    data_sites.add(s2)
                else:
                    data_sites.discard(s2)
                    data_sites.add(s1)
        elif name == "reset":
            for s in sites:
                if s not in data_sites:
                    clean.add(s)
        else:
            for s in sites:
                clean.discard(s)

    return {
        "swaps_0cx": swaps_0cx,
        "swaps_2cx": swaps_2cx,
        "swaps_3cx": swaps_3cx,
        "cnot_routing_3cx": 3 * (swaps_0cx + swaps_2cx + swaps_3cx),
        "cnot_routing_2cx": 3 * swaps_0cx + 2 * swaps_2cx + 3 * swaps_3cx,
        "cnot_routing_02cx": 2 * swaps_2cx + 3 * swaps_3cx,
    }


def _inside(s: Site, rows: int, cols: int) -> bool:
    return 0 <= s[0] < rows and 0 <= s[1] < cols


def _adjacent(a: Site, b: Site) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def validate_lightsabre_schedule(
    schedule: Schedule,
    expected_tests: Sequence[tuple[Qutrit, Qutrit]],
    *,
    claimed_free_swaps: Optional[dict[str, int]] = None,
    claimed_swap_classes: Optional[dict[int, str]] = None,
) -> list[str]:
    """Validate grid bounds, CX locality, non-collision, cbit causality, relabels, and token/reset state."""
    errors: list[str] = []
    rows, cols = schedule.initial.rows, schedule.initial.cols
    if rows <= 0 or cols <= 0:
        return [f"invalid grid dimensions {rows}x{cols}"]

    n = len(schedule.initial.home)
    if set(schedule.initial.home) != set(range(n)):
        errors.append(f"initial.home keys {sorted(schedule.initial.home)} do not match 0..{n - 1}")
        return errors

    token_at: dict[Site, tuple[str, object]] = {}
    site_of: dict[tuple[Qutrit, str], Site] = {}
    dirty: dict[Site, bool] = {}
    anc_clean: dict[Site, bool] = {}

    for q in range(n):
        msb, lsb = schedule.initial.home[q]
        for half, s in (("msb", msb), ("lsb", lsb)):
            if not _inside(s, rows, cols):
                errors.append(f"qutrit ({q}, {half}) placed at {s} outside {rows}x{cols} grid")
            elif s in token_at:
                errors.append(f"qutrit ({q}, {half}) shares site {s} with {token_at[s]}")
            else:
                token_at[s] = ("data", (q, half))
                site_of[(q, half)] = s
                dirty[s] = False
                anc_clean[s] = False

    anc_idx = 0
    for r in range(rows):
        for c in range(cols):
            s = (r, c)
            if s not in token_at:
                token_at[s] = ("anc", anc_idx)
                dirty[s] = False
                anc_clean[s] = True
                anc_idx += 1

    if errors:
        return errors

    used_at: dict[tuple[int, Site], tuple[int, Gate]] = {}
    writes: dict[int, list[tuple[int, int, Site]]] = defaultdict(list)
    reads: list[tuple[int, int, Gate]] = []

    for i, m in enumerate(schedule.macros):
        if m.start < 0:
            errors.append(f"macro {i} ({m.kind}) has negative start t={m.start}")
        for k, layer in enumerate(m.layers):
            t = m.start + k
            for g in layer:
                gdef = GATES.get(g.name)
                if gdef is None:
                    errors.append(f"macro {i} t={t}: unknown gate {g.name!r}")
                    continue
                if len(g.sites) != gdef.arity:
                    errors.append(f"macro {i} t={t} gate {g.name}: expected {gdef.arity} site(s), got {len(g.sites)}")
                for s in g.sites:
                    if not _inside(s, rows, cols):
                        errors.append(f"macro {i} t={t} gate {g.name}: site {s} outside {rows}x{cols} grid")
                if g.name == "cx" and len(g.sites) == 2 and not _adjacent(*g.sites):
                    errors.append(f"macro {i} t={t} cx on {g.sites}: not grid neighbors")
                if (g.name == "measure") != (g.cbit is not None):
                    errors.append(f"macro {i} t={t} gate {g.name}: measure/cbit mismatch")
                if len(set(g.sites)) != len(g.sites):
                    errors.append(f"macro {i} t={t} gate {g.name}: duplicate sites {g.sites}")
                for s in set(g.sites):
                    if (t, s) in used_at:
                        j, other = used_at[(t, s)]
                        errors.append(f"macro {i} t={t} gate {g.name}: site {s} already used by macro {j} ({other.name})")
                    else:
                        used_at[(t, s)] = (i, g)
                if g.cbit is not None and g.sites:
                    writes[g.cbit].append((t, i, g.sites[0]))
                if g.condition:
                    reads.append((t, i, g))

    measured_at: dict[int, int] = {}
    for cbit, ws in sorted(writes.items()):
        measured_at[cbit] = min(w[0] for w in ws)
        if len(ws) > 1:
            errors.append(f"cbit {cbit} written {len(ws)} times")
    for t, i, g in reads:
        for cbit in g.condition:
            w = measured_at.get(cbit)
            if w is None or w >= t:
                errors.append(f"macro {i} t={t} gate {g.name}: reads c{cbit} before measurement")

    swap_tests: list[tuple[int, Macro]] = []
    last_test: dict[Qutrit, tuple[frozenset[Qutrit], int]] = {}
    busy_until: dict[Site, int] = {}
    val_swaps_0cx = val_swaps_2cx = val_swaps_3cx = 0
    encoding_cnots = 0
    # Priority at tied timestamp: 0=relabel, 1=swap, 2=non-reset/measure, 3=reset.
    events: list[tuple[int, int, int, int, str, object]] = []
    for i in sorted(range(len(schedule.macros)), key=lambda idx: (schedule.macros[idx].start, idx)):
        m = schedule.macros[i]
        if m.tag == Tag.ENCODING:
            encoding_cnots += sum(g.name == "cx" for layer in m.layers for g in layer)

        if m.kind == "swap":
            if m.tag != Tag.ROUTING:
                errors.append(f"macro {i}: swap must have Tag.ROUTING, got {m.tag}")
            if m.test is not None or m.outcome_cbits:
                errors.append(f"macro {i}: swap must not carry test or outcome_cbits")
            first = m.layers[0][0] if m.layers and m.layers[0] else None
            if first is None or len(first.sites) != 2:
                errors.append(f"macro {i}: malformed swap layers")
                continue
            s1, s2 = first.sites
            expected = ((Gate("cx", (s1, s2)),), (Gate("cx", (s2, s1)),), (Gate("cx", (s1, s2)),))
            if tuple(m.layers) != expected:
                errors.append(f"macro {i}: swap expansion does not match 3-CX swap on {s1}, {s2}")
                continue
            if not _inside(s1, rows, cols) or not _inside(s2, rows, cols):
                continue
            events.append((m.start, 1, i, 0, "swap", (s1, s2)))

        elif m.kind == "encoding_op":
            if m.tag != Tag.ENCODING:
                errors.append(f"macro {i}: encoding_op must have Tag.ENCODING, got {m.tag}")
            if m.test is not None or m.outcome_cbits:
                errors.append(f"macro {i}: encoding_op must not carry test or outcome_cbits")
            for k, layer in enumerate(m.layers):
                for g in layer:
                    priority = 3 if g.name == "reset" else 2
                    events.append((m.start + k, priority, i, k, "enc_gate", g))

        elif m.kind == "swap_test":
            if m.tag != Tag.ENCODING:
                errors.append(f"macro {i}: swap_test must have Tag.ENCODING, got {m.tag}")
            if m.test is None or len(m.outcome_cbits) != 2:
                errors.append(f"macro {i}: swap_test missing test or 2 outcome_cbits")
                continue
            if len(m.layers) != 2:
                errors.append(f"macro {i}: swap_test must have 2 layers (measure, reset), got {len(m.layers)}")
                for k, layer in enumerate(m.layers):
                    for g in layer:
                        if g.name == "measure" and g.sites and _inside(g.sites[0], rows, cols):
                            events.append((m.start + k, 2, i, k, "enc_gate", g))
                continue
            meas_layer, reset_layer = m.layers
            if len(meas_layer) != 2 or any(g.name != "measure" for g in meas_layer):
                errors.append(f"macro {i}: swap_test layer 0 must be 2 measure gates")
                continue
            if len(reset_layer) != 2 or any(g.name != "reset" for g in reset_layer):
                errors.append(f"macro {i}: swap_test layer 1 must be 2 reset gates")
                continue
            meas_sites = [g.sites[0] for g in meas_layer if g.sites]
            reset_sites = [g.sites[0] for g in reset_layer if g.sites]
            if len(set(meas_sites)) != 2 or set(meas_sites) != set(reset_sites):
                errors.append(f"macro {i}: swap_test measure sites {meas_sites} != reset sites {reset_sites}")
                continue
            if {g.cbit for g in meas_layer} != set(m.outcome_cbits):
                errors.append(f"macro {i}: swap_test measure cbits do not match outcome_cbits {m.outcome_cbits}")
            swap_tests.append((i, m))
            events.append((m.start, 2, i, 0, "st_meas", (meas_sites, m)))
            events.append((m.start + 1, 3, i, 1, "st_reset", (reset_sites, m)))

        elif m.kind == "relabel":
            if m.tag != Tag.ROUTING:
                errors.append(f"macro {i}: relabel must have Tag.ROUTING, got {m.tag}")
                continue
            if m.layers or m.outcome_cbits:
                errors.append(f"macro {i}: relabel must have no layers and no outcome_cbits")
                continue
            if m.test is None or len(m.test) != 2 or m.test[0] == m.test[1] or not all(0 <= q < n for q in m.test):
                errors.append(
                    f"macro {i}: relabel test must name two distinct valid qutrits in 0..{n - 1}, got {m.test}"
                )
                continue
            events.append((m.start, 0, i, 0, "relabel", m))

        else:
            errors.append(f"macro {i}: unknown macro kind {m.kind!r}")

    events.sort(key=lambda item: item[:4])
    for t, _priority, i, _k, kind, payload in events:
        if kind == "relabel":
            m = payload
            a, b = m.test
            pair = frozenset(m.test)
            fresh_ok = True
            for q in (a, b):
                last = last_test.get(q)
                if last is None or last[0] != pair:
                    seen = "no swap_test" if last is None else f"a swap_test of {tuple(sorted(last[0]))}"
                    errors.append(
                        f"macro {i} t={t}: relabel of {(a, b)} is not fresh: latest test on qutrit {q} is {seen}"
                    )
                    fresh_ok = False
                    break
                if t < last[1]:
                    errors.append(
                        f"macro {i} t={t}: relabel of {(a, b)} before its test ends at t={last[1]}"
                    )
                    fresh_ok = False
                    break
            if not fresh_ok:
                continue
            busy_ok = True
            for q in (a, b):
                for half in ("msb", "lsb"):
                    site = site_of[(q, half)]
                    if busy_until.get(site, 0) > t:
                        errors.append(
                            f"macro {i} t={t}: relabel of {(a, b)} while site {site} holding {(q, half)} "
                            f"is busy until t={busy_until[site]}"
                        )
                        busy_ok = False
                        break
                if not busy_ok:
                    break
            if not busy_ok:
                continue
            for half in ("msb", "lsb"):
                sa, sb = site_of[(a, half)], site_of[(b, half)]
                token_at[sa], token_at[sb] = token_at[sb], token_at[sa]
                site_of[(a, half)], site_of[(b, half)] = sb, sa

        elif kind == "swap":
            s1, s2 = payload
            if dirty[s1] or dirty[s2]:
                errors.append(f"macro {i} t={t}: swap touches un-reset measured site among {s1}, {s2}")
            c1 = token_at[s1][0] == "anc" and anc_clean[s1] and not dirty[s1]
            c2 = token_at[s2][0] == "anc" and anc_clean[s2] and not dirty[s2]
            if c1 and c2:
                actual_class = "0cx"
                val_swaps_0cx += 1
            elif c1 != c2:
                actual_class = "2cx"
                val_swaps_2cx += 1
            else:
                actual_class = "3cx"
                val_swaps_3cx += 1
            if claimed_swap_classes is not None and i in claimed_swap_classes:
                if claimed_swap_classes[i] != actual_class:
                    errors.append(
                        f"macro {i} t={t}: claimed swap class {claimed_swap_classes[i]!r} on {s1}, {s2}, "
                        f"but site states require {actual_class!r}"
                    )
            token_at[s1], token_at[s2] = token_at[s2], token_at[s1]
            dirty[s1], dirty[s2] = dirty[s2], dirty[s1]
            anc_clean[s1], anc_clean[s2] = anc_clean[s2], anc_clean[s1]
            for s in (s1, s2):
                if token_at[s][0] == "data":
                    site_of[token_at[s][1]] = s
                busy_until[s] = max(busy_until.get(s, 0), t + 3)

        elif kind == "enc_gate":
            g = payload
            for s in g.sites:
                if not _inside(s, rows, cols):
                    continue
                # cruz_murta_bell emits trailing data-only uncomputation gates after
                # ancilla measure/reset; busy_until guards relabels until they finish.
                if g.name == "measure":
                    if token_at[s][0] == "data":
                        errors.append(f"macro {i} t={t}: measure on data site {s}")
                    dirty[s] = True
                    anc_clean[s] = False
                elif g.name == "reset":
                    if token_at[s][0] == "data":
                        errors.append(f"macro {i} t={t}: reset on data site {s}")
                    dirty[s] = False
                    anc_clean[s] = True
                else:
                    if dirty[s]:
                        errors.append(f"macro {i} t={t}: {g.name} on un-reset measured site {s}")
                    if token_at[s][0] == "anc":
                        anc_clean[s] = False
                busy_until[s] = max(busy_until.get(s, 0), t + 1)

        elif kind == "st_meas":
            meas_sites, m = payload
            for s in meas_sites:
                if not _inside(s, rows, cols):
                    continue
                if token_at[s][0] != "anc":
                    errors.append(f"macro {i}: swap_test measures/resets data token at {s}")
                if dirty[s]:
                    errors.append(f"macro {i}: swap_test measures un-reset dirty site {s}")
                dirty[s] = True
                anc_clean[s] = False
                busy_until[s] = max(busy_until.get(s, 0), t + 1)
            for q in m.test:
                last_test[q] = (frozenset(m.test), m.start + len(m.layers))

        elif kind == "st_reset":
            reset_sites, _m = payload
            for s in reset_sites:
                if not _inside(s, rows, cols):
                    continue
                if token_at[s][0] != "anc":
                    errors.append(f"macro {i}: swap_test measures/resets data token at {s}")
                dirty[s] = False
                anc_clean[s] = True
                busy_until[s] = max(busy_until.get(s, 0), t + 1)

    for s, is_dirty in sorted(dirty.items()):
        if is_dirty:
            errors.append(f"end of schedule: site {s} was measured and never reset")
    for s, tok in sorted(token_at.items()):
        if tok[0] == "anc" and not anc_clean[s]:
            errors.append(f"end of schedule: ancilla at {s} is not reset to |0>")

    if len(swap_tests) != len(expected_tests):
        errors.append(f"schedule has {len(swap_tests)} swap_test macros, expected {len(expected_tests)}")
    for pos, ((i, m), want) in enumerate(zip(swap_tests, expected_tests)):
        if m.test is None or set(m.test) != set(want):
            errors.append(f"macro {i}: swap_test {pos} tests {m.test}, expected {tuple(want)}")

    expected_cnots = 17 * len(expected_tests)
    if encoding_cnots != expected_cnots:
        errors.append(f"encoding CNOT count is {encoding_cnots}, expected {expected_cnots}")

    if claimed_free_swaps is not None:
        actual_free_swaps = {
            "swaps_0cx": val_swaps_0cx,
            "swaps_2cx": val_swaps_2cx,
            "swaps_3cx": val_swaps_3cx,
            "cnot_routing_3cx": 3 * (val_swaps_0cx + val_swaps_2cx + val_swaps_3cx),
            "cnot_routing_2cx": 3 * val_swaps_0cx + 2 * val_swaps_2cx + 3 * val_swaps_3cx,
            "cnot_routing_02cx": 2 * val_swaps_2cx + 3 * val_swaps_3cx,
        }
        for k, want in actual_free_swaps.items():
            if claimed_free_swaps.get(k) != want:
                errors.append(
                    f"claimed_free_swaps[{k!r}] is {claimed_free_swaps.get(k)!r}, expected {want}"
                )

    return errors
