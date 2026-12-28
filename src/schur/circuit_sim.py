"""State-vector simulation of a routed Schedule on physical qubits, as a protocol Backend.

Each qutrit is two qubits (msb, lsb) with levels 0, 1, 2 stored as 00, 01, 10. The state
vector holds only sites that may be off |0>. A site joins when a gate first acts on it
nontrivially. It leaves after a reset, after measuring 0, and when it ends a macro as a CNOT
target whose |1> amplitudes are all exactly 0. Every drop is exact, so the vector covers the
data qubits plus the ancillas in flight, and all other sites of the grid are |0>.

Macros run in list order. Every gate is checked against the causal order of its sites and
classical bits, so list order is a valid time order.
"""
from __future__ import annotations

import argparse
import importlib
import math
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

import numpy as np

from .gates import GATES
from .protocol import DEFAULT_SPECTRUM, D, DenseQutrits, Engine, sample_letters
from .router import Router
from .types import Gate, Layout, Macro, Qutrit, Site, SwapTest, TraceEvent

FIDELITY_MIN = 1 - 1e-12
LEAKAGE_MAX = 1e-12
CONTRACT_TOL = 1e-9


class CausalityError(RuntimeError):
    pass


class ContractError(RuntimeError):
    pass


def _single_qubit_table():
    table = {}
    for name, g in GATES.items():
        if g.num is None or g.arity != 1:
            continue
        u = np.asarray(g.num, dtype=complex)
        table[name] = (u, u[0, 1] == 0 and u[1, 0] == 0)
    return table


SINGLE = _single_qubit_table()


_CX_PERMS: dict[tuple[int, int, int], np.ndarray] = {}


class QubitState:
    """A state vector over `sites`. Site sites[k] is axis k, axis 0 the most significant."""

    def __init__(self):
        self.psi = np.ones(1, dtype=complex)
        self.sites: list[Site] = []
        self.axis: dict[Site, int] = {}
        self.peak = 0

    def _view(self, s: Site) -> np.ndarray:
        k = self.axis[s]
        return self.psi.reshape(1 << k, 2, 1 << (len(self.sites) - k - 1))

    def ensure(self, s: Site) -> None:
        if s in self.axis:
            return
        grown = np.zeros(2 * self.psi.size, dtype=complex)
        grown[0::2] = self.psi
        self.psi = grown
        self.axis[s] = len(self.sites)
        self.sites.append(s)
        self.peak = max(self.peak, len(self.sites))

    def drop_if_zero(self, s: Site) -> None:
        """Remove site s when it is exactly |0>, which loses nothing."""
        if s in self.axis and not np.any(self._view(s)[:, 1, :]):
            self.drop(s)

    def norm2(self) -> float:
        return float(np.sum(self.psi.real**2 + self.psi.imag**2))

    def drop(self, s: Site, keep: int = 0, renormalize: bool = False) -> None:
        """Keep the |keep> branch of site s and leave s in |0>. `renormalize` divides by the branch's norm."""
        if s not in self.axis:
            return
        self.psi = self._view(s)[:, keep, :].reshape(-1).copy()
        if renormalize:
            self.psi /= math.sqrt(self.norm2())
        self.sites.remove(s)
        self.axis = {t: k for k, t in enumerate(self.sites)}

    def apply1(self, name: str, s: Site) -> None:
        u, diagonal = SINGLE[name]
        if s not in self.axis:
            if diagonal and u[0, 0] == 1:
                return
            self.ensure(s)
        x = self._view(s)
        if diagonal:
            if u[0, 0] != 1:
                x[:, 0, :] *= u[0, 0]
            x[:, 1, :] *= u[1, 1]
        else:
            self.psi = np.matmul(u, x).reshape(-1)

    def cx(self, c: Site, t: Site) -> None:
        if c not in self.axis:
            return
        self.ensure(t)
        m = len(self.sites)
        key = (m, self.axis[c], self.axis[t])
        perm = _CX_PERMS.get(key)
        if perm is None:
            idx = np.arange(1 << m)
            perm = _CX_PERMS[key] = idx ^ (((idx >> (m - 1 - key[1])) & 1) << (m - 1 - key[2]))
        self.psi = self.psi[perm]

    def prob1(self, s: Site) -> float:
        if s not in self.axis:
            return 0.0
        v = self._view(s)[:, 1, :]
        return float(np.sum(v.real**2 + v.imag**2))

    def collapse(self, s: Site, bit: int) -> None:
        if s not in self.axis:
            return
        x = self._view(s)
        x[:, 1 - bit, :] = 0
        self.psi /= math.sqrt(self.norm2())


class CircuitSim:
    """Executes macros gate by gate, enforcing causal order per site and per classical bit."""

    def __init__(self, aux: np.random.Generator):
        self.state = QubitState()
        self.aux = aux
        self.cbits: dict[int, int] = {}
        self.cbit_time: dict[int, int] = {}
        self.site_time: dict[Site, int] = {}
        self.gates_run = 0

    def encode(self, layout: Layout, psi: np.ndarray) -> None:
        """Load an n-qutrit state onto the layout's data sites, every other site |0>."""
        n = psi.ndim
        padded = np.zeros((4,) * n, dtype=complex)
        padded[(slice(0, D),) * n] = psi
        self.state.psi = padded.reshape(-1)
        self.state.sites = [s for q in range(n) for s in layout.home[q]]
        self.state.axis = {s: k for k, s in enumerate(self.state.sites)}
        self.state.peak = len(self.state.sites)
        for s in list(self.state.sites):
            self.state.drop_if_zero(s)

    def decode(self, homes: Sequence[tuple[Site, Site]]) -> tuple[np.ndarray, float]:
        """Project onto (encoded data at `homes`) x (every other site |0>).

        Returns the unnormalized (3,)*n amplitudes and the weight outside that subspace.
        """
        st = self.state
        data = [s for h in homes for s in h]
        for s in data:
            st.ensure(s)
        m, n = len(st.sites), len(homes)
        rest = [k for k, s in enumerate(st.sites) if s not in set(data)]
        t = st.psi.reshape((2,) * m).transpose([st.axis[s] for s in data] + rest)
        code = t.reshape(4**n, -1)[:, 0].reshape((4,) * n)[(slice(0, D),) * n]
        total = float(np.sum(np.abs(st.psi) ** 2))
        return code.copy(), total - float(np.sum(np.abs(code) ** 2))

    def run(self, macro: Macro, decide: Optional[Callable[[float, int], int]] = None) -> None:
        """Execute one macro. `decide(p1, earlier)` picks the last outcome bit of a swap_test."""
        last_outcome = None
        if decide is not None:
            for layer in macro.layers:
                for g in layer:
                    if g.name == "measure" and g.cbit in macro.outcome_cbits:
                        last_outcome = g
            missing = set(macro.outcome_cbits) - {g.cbit for layer in macro.layers for g in layer}
            if last_outcome is None or missing:
                raise ContractError(f"swap_test macro at t={macro.start} does not measure outcome bits {sorted(missing)}")
        targets = set()
        for k, layer in enumerate(macro.layers):
            t = macro.start + k
            for g in layer:
                if g is last_outcome:
                    earlier = sum(self.cbits[c] for c in macro.outcome_cbits if c != g.cbit) % 2
                    self._gate(g, t, lambda p1: decide(p1, earlier))
                else:
                    self._gate(g, t, None)
                if g.name == "cx":
                    targets.add(g.sites[1])
        for s in targets:
            self.state.drop_if_zero(s)

    def _gate(self, g: Gate, t: int, choose: Optional[Callable[[float], int]]) -> None:
        for s in g.sites:
            if t <= self.site_time.get(s, -1):
                raise CausalityError(
                    f"gate {g.name} on {list(g.sites)} at t={t}, but site {s} already ran at t={self.site_time[s]}"
                )
        for c in g.condition:
            if c not in self.cbits or self.cbit_time[c] >= t:
                raise CausalityError(f"gate {g.name} on {list(g.sites)} at t={t} reads c{c} before it is measured")
        for s in g.sites:
            self.site_time[s] = t
        self.gates_run += 1
        if g.condition and sum(self.cbits[c] for c in g.condition) % 2 == 0:
            return
        st = self.state
        if g.name == "cx":
            st.cx(*g.sites)
        elif g.name in SINGLE:
            st.apply1(g.name, g.sites[0])
        elif g.name in ("measure", "reset"):
            s = g.sites[0]
            # Every measurement renormalizes by the kept branch's own norm, so rounding does not
            # pile up over hundreds of tests. A norm that is off here means a gate was not unitary.
            norm2 = st.norm2()
            if abs(norm2 - 1) > CONTRACT_TOL:
                raise ContractError(f"state norm squared is {norm2:.12f} before {g.name} on {s} at t={t}")
            p1 = st.prob1(s)
            bit = choose(p1) if choose is not None else int(self.aux.random() < p1)
            p_bit = p1 if bit else 1 - p1
            if p_bit <= 0:
                raise ContractError(f"{g.name} on {s} at t={t} chose bit {bit}, which has probability 0")
            if g.name == "measure":
                if g.cbit in self.cbits:
                    raise CausalityError(f"c{g.cbit} is measured twice, again at t={t}")
                self.cbits[g.cbit], self.cbit_time[g.cbit] = bit, t
            if g.name == "reset" or bit == 0:
                st.drop(s, bit, renormalize=True)
            else:
                st.collapse(s, bit)
        else:
            raise ValueError(f"unknown gate {g.name}")


def p_antisymmetric(psi: np.ndarray, i: Qutrit, j: Qutrit) -> float:
    anti = (psi - np.swapaxes(psi, i, j)) / 2
    return float(np.sum(np.abs(anti) ** 2))


class PhysicalBackend:
    """protocol.Backend that answers each SWAP test by running the router's macros."""

    def __init__(self, router: Router, psi: np.ndarray, aux: np.random.Generator, check: bool = True):
        self.router, self.check = router, check
        self.n = psi.ndim
        self.sim = CircuitSim(aux)
        self.sim.encode(router.schedule.initial, psi)
        self.done = 0
        self._flush()

    def _flush(self) -> None:
        macros = self.router.schedule.macros
        while self.done < len(macros):
            self.sim.run(macros[self.done])
            self.done += 1

    def on_event(self, event: TraceEvent) -> None:
        if not isinstance(event, SwapTest):
            self.router.on_event(event)
            self._flush()

    def swap_test(self, i: Qutrit, j: Qutrit, u: float) -> bool:
        # The reference is read before the router plans the test: a router may append its
        # post-test moves in the same call, and home() then describes the layout after them.
        p_ref = p_antisymmetric(self.decode()[0], i, j) if self.check else None
        test = self.router.swap_test(i, j)
        if isinstance(test, bool):
            return self._skipped(i, j, test, p_ref)
        if test.kind != "swap_test" or test.test is None or set(test.test) != {i, j}:
            raise ContractError(f"router returned {test.kind} for {test.test}, asked for ({i}, {j})")
        macros = self.router.schedule.macros
        while macros[self.done] is not test:
            self.sim.run(macros[self.done])
            self.done += 1

        def decide(p1: float, earlier: int) -> int:
            p_anti = 1 - p1 if earlier else p1
            if p_ref is not None and abs(p_anti - p_ref) > CONTRACT_TOL:
                raise ContractError(
                    f"test ({i}, {j}) at t={test.start}: P(antisymmetric) is {p_anti:.12f} after the "
                    f"template's earlier measurements, but {p_ref:.12f} on the decoded state"
                )
            return int(u < p_anti) ^ earlier

        self.sim.run(test, decide)
        self.done += 1
        anti = bool(sum(self.sim.cbits[c] for c in test.outcome_cbits) % 2)
        self._flush()
        self.router.observe(anti)
        self._flush()
        return anti

    def _skipped(self, i: Qutrit, j: Qutrit, anti: bool, p_ref: Optional[float]) -> bool:
        """The router claims the outcome is certain. Check that against the physical state."""
        if p_ref is not None and abs(p_ref - float(anti)) > CONTRACT_TOL:
            raise ContractError(
                f"router skipped test ({i}, {j}) as certainly {'antisymmetric' if anti else 'symmetric'}, "
                f"but P(antisymmetric) is {p_ref:.12f} on the decoded state"
            )
        self._flush()
        self.router.observe(anti)
        self._flush()
        return anti

    def finish(self) -> None:
        self.router.finish()
        self._flush()

    def decode(self) -> tuple[np.ndarray, float]:
        return self.sim.decode([self.router.home(q) for q in range(self.n)])


@dataclass
class PhysicalRun:
    trace_equal: bool
    diagram: Optional[tuple[int, ...]]
    swap_tests: int
    min_fidelity: float
    max_fidelity: float
    max_leakage: float
    checkpoints: int
    gates: int
    max_qubits: int

    @property
    def ok(self) -> bool:
        return (
            self.trace_equal
            and FIDELITY_MIN < self.min_fidelity
            and self.max_fidelity < 2 - FIDELITY_MIN
            and self.max_leakage < LEAKAGE_MAX
        )


def initial_state(n: int, spectrum: Sequence[float], rng: np.random.Generator, unitary=None) -> DenseQutrits:
    return DenseQutrits.from_letters(sample_letters(n, spectrum, rng), unitary)


def run_physical(
    n: int,
    eps: float,
    seed: int,
    router_factory: Callable[[int], Router],
    spectrum: Sequence[float] = DEFAULT_SPECTRUM,
    unitary: Optional[np.ndarray] = None,
    check_every_test: bool = True,
    check: bool = True,
) -> PhysicalRun:
    """One seeded run, abstractly (as protocol.generate_trace) and on the physical backend."""
    rng = np.random.default_rng(seed)
    dense = initial_state(n, spectrum, rng, unitary)
    ref_events: list[TraceEvent] = []
    ref_states: list[np.ndarray] = []

    def ref_listen(e):
        ref_events.append(e)
        if check_every_test and isinstance(e, SwapTest):
            ref_states.append(dense.psi.copy())

    ref = Engine(n, eps, rng, dense, ref_listen)
    ref_diagram = ref.run()

    rng = np.random.default_rng(seed)
    psi = initial_state(n, spectrum, rng, unitary).psi
    backend = PhysicalBackend(router_factory(n), psi, np.random.default_rng([seed, 1]), check)
    events: list[TraceEvent] = []
    fidelities, leaks = [], []

    def checkpoint(target):
        code, leak = backend.decode()
        fidelities.append(abs(np.vdot(target, code)) ** 2)
        leaks.append(leak)

    def listen(e):
        events.append(e)
        backend.on_event(e)
        if check_every_test and isinstance(e, SwapTest) and len(fidelities) < len(ref_states):
            checkpoint(ref_states[len(fidelities)])

    eng = Engine(n, eps, rng, backend, listen)
    diagram = eng.run()
    backend.finish()
    checkpoint(dense.psi)
    same = (diagram, eng.swap_tests, eng.calls, events) == (ref_diagram, ref.swap_tests, ref.calls, ref_events)
    return PhysicalRun(same, diagram, eng.swap_tests, min(fidelities), max(fidelities), max(leaks), len(fidelities),
                       backend.sim.gates_run, backend.sim.state.peak)


def haar(seed: int) -> np.ndarray:
    from scipy.stats import unitary_group

    return unitary_group.rvs(D, random_state=np.random.default_rng(seed))


def exact_distribution(n: int, spectrum: Sequence[float]) -> dict[tuple[int, ...], float]:
    import schur_sim

    return {lam: schur_sim.dim_sn_irrep(lam) * schur_sim.schur_poly(lam, spectrum) for lam in schur_sim.partitions(n)}


def load_factory(spec: str, extra: Sequence[str] = ()) -> Callable[[int], Router]:
    module, name = spec.split(":")
    factory = getattr(importlib.import_module(module), name)
    return (lambda n: factory(n, *extra)) if extra else factory


HAAR_SEED = 99
MC_ROTATED_SEED_BASE = 50_000


def _mc_chunk(spec, extra, n, eps, seeds, rotated):
    factory = load_factory(spec, extra)
    u = haar(HAAR_SEED) if rotated else None
    counts, bad = Counter(), 0
    for s in seeds:
        r = run_physical(n, eps, s, factory, DEFAULT_SPECTRUM, u, check_every_test=False)
        counts[r.diagram] += 1
        bad += not r.ok
    return counts, bad


def montecarlo(spec, extra, trials, eps=0.1, n=3, workers=8, rotated=False):
    """Diagram counts over `trials` seeded physical runs, and the number of runs that failed ok."""
    from concurrent.futures import ProcessPoolExecutor

    base = MC_ROTATED_SEED_BASE if rotated else 0
    seeds = list(range(base, base + trials))
    parts = [seeds[c::workers] for c in range(workers)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_mc_chunk, *zip(*[(spec, extra, n, eps, p, rotated) for p in parts])))
    return sum((c for c, _ in results), Counter()), sum(b for _, b in results)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m schur.circuit_sim", description=__doc__.splitlines()[0])
    ap.add_argument("--router", required=True, help="module:factory; factory(n) returns a Router")
    ap.add_argument("--template", help="pass (template, layout) to the factory after n")
    ap.add_argument("--layout", help="grid or line; implies --template default if not given")
    ap.add_argument("--n", type=int, nargs="+", default=[2, 3, 4])
    ap.add_argument("--seeds", type=int, default=5, help="seeds 0 .. SEEDS-1 for each n and state kind")
    ap.add_argument("--eps", type=float, default=0.1)
    ap.add_argument("--montecarlo", type=int, default=0, metavar="TRIALS", help="run the n = 3 frequency test instead")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)
    extra = ()
    if args.template or args.layout:
        from .swap_test import BASELINE

        extra = (args.template or BASELINE, args.layout or "grid")
    if args.montecarlo:
        return _main_montecarlo(args, extra)
    factory = load_factory(args.router, extra)
    failed = False
    for n in args.n:
        for kind, u in (("diagonal", None), ("rotated", haar(HAAR_SEED))):
            for seed in range(args.seeds):
                r = run_physical(n, args.eps, seed, factory, DEFAULT_SPECTRUM, u)
                failed |= not r.ok
                print(f"n={n} seed={seed} state={kind:8} trace_equal={r.trace_equal} tests={r.swap_tests} "
                      f"min_fidelity={r.min_fidelity:.15f} 1-F={1 - r.min_fidelity:.2e} max_leakage={r.max_leakage:.2e} "
                      f"qubits<={r.max_qubits} {'PASS' if r.ok else 'FAIL'}")
    print("FAIL" if failed else "PASS")
    return int(failed)


def _main_montecarlo(args, extra) -> int:
    import time

    n, trials = 3, args.montecarlo
    exact = exact_distribution(n, DEFAULT_SPECTRUM)
    failed = False
    for rotated in (False, True):
        t0 = time.perf_counter()
        counts, bad = montecarlo(args.router, extra, trials, args.eps, n, args.workers, rotated)
        wall = time.perf_counter() - t0
        stray = sum(c for lam, c in counts.items() if lam not in exact)
        print(f"n={n} state={'rotated' if rotated else 'diagonal'} trials={trials} wall={wall:.1f}s "
              f"workers={args.workers} runs_not_ok={bad} invalid_diagrams={stray}")
        print(f"{'lambda':>12} {'exact':>8} {'measured':>9} {'std err':>8} {'z':>6}")
        failed |= bad > 0 or stray > 0
        for lam, p in exact.items():
            se = math.sqrt(p * (1 - p) / trials)
            q = counts[lam] / trials
            z = (q - p) / se if se else 0.0
            failed |= abs(q - p) > 3 * se
            print(f"{str(lam):>12} {p:8.4f} {q:9.4f} {se:8.4f} {z:+6.2f}")
    print("FAIL" if failed else "PASS")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
