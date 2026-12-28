"""BJPM26 Algorithm 2 with every antisymmetric measurement built from SWAP tests.

Algorithm 2 is BJPM26 (arXiv:2610.02103v1) lines 1112 to 1137. The SWAP-test protocol is Sec. VI,
lines 1744 to 1774, with L*, L, T from Eqs. (70), (71) and the cutoff and per-call error
from Eqs. (98) and (100). Local dimension is fixed at d = 3.

The engine owns the classical control flow and every random choice. A backend owns the
quantum state and answers one SWAP test at a time. The random stream is consumed in the
same order as schur_sim.Run, so the same seed gives the same run.
"""
from __future__ import annotations

import math
from typing import Callable, Optional, Protocol, Sequence

import numpy as np

from .types import BlockDone, BlockStart, CallEnd, CallStart, Qutrit, Stage, SwapTest, TraceEvent

D = 3
DEFAULT_SPECTRUM = (0.6, 0.3, 0.1)

VALID_MODES = ("legacy", "faithful", "reference")

Diagram = tuple[int, ...]
Listener = Callable[[TraceEvent], None]


class Backend(Protocol):
    def swap_test(self, i: Qutrit, j: Qutrit, u: float) -> bool:
        """Measure {Pi+, Pi-} on qutrits i, j and collapse the state.

        `u` is the one uniform draw the engine spends on this test. Return True (the
        antisymmetric outcome) iff u < P(antisymmetric), so every backend that computes the
        same probabilities produces the same trace.
        """
        ...


class Limits:
    """Thresholds for n qutrits and total error eps, in the arithmetic schur_sim uses."""

    def __init__(self, n: int, eps: float):
        self.n, self.eps = n, eps
        self.dtilde = min(n, D)
        # Eq. (98): cutoff on antisymmetric-measurement calls.
        self.max_calls = math.ceil(6 * n * self.dtilde**2 * math.log(4 * math.e * n / eps))
        # Eq. (100): error budget of each call.
        self.eta = eps / (2 * self.max_calls)
        self.log3eta = math.log(3 / self.eta)
        # Theorem 2 bound per call, and lines 2233 to 2250 for the total.
        self.call_budget = 4 * self.dtilde * self.log3eta
        self.swap_bound = self.call_budget * self.max_calls
        self._patience_log = math.log(4 * n / eps)

    def patience(self, k: int) -> int:
        """R(k) of Eq. (41) with error parameter eps/2."""
        return math.ceil(self.n * (k + 1) * self._patience_log)

    def certify(self, k: int) -> int:
        """L* of Eq. (70)."""
        return math.ceil(k * self.log3eta)

    def recover(self, k: int) -> int:
        """L of Eq. (70)."""
        return math.ceil((k - 1) * self.log3eta)

    def recovery_budget(self, k: int) -> int:
        """T of Eq. (71)."""
        return self.recover(k) + math.ceil(2 * k * (k - 1) / (k + 1) * self.log3eta)


class Engine:
    """One run of Algorithm 2. Call `run()` once.

    After `run()`, `swap_tests` and `calls` hold the counts and `blocks` the extracted
    columns in extraction order.
    """

    def __init__(
        self,
        n: int,
        eps: float,
        rng: np.random.Generator,
        backend: Backend,
        listener: Optional[Listener] = None,
        mode: str = "legacy",
    ):
        if mode not in VALID_MODES:
            raise ValueError(f"unknown mode {mode!r}; expected one of {VALID_MODES}")
        if mode == "reference" and not callable(getattr(backend, "permute", None)):
            raise TypeError("reference mode requires a backend with a permute(perm) method")
        self.n, self.rng, self.backend, self.listener = n, rng, backend, listener
        self.mode = mode
        self.limits = Limits(n, eps)
        self.swap_tests = 0
        self.calls = 0
        self.blocks: list[tuple[Qutrit, ...]] = []
        self.frame: list[Qutrit] = list(range(self.n))
        self.hit_cutoff = False

    def _emit(self, event: TraceEvent) -> None:
        if self.listener is not None:
            self.listener(event)

    def _phys(self, slots: Sequence[Qutrit]) -> tuple[Qutrit, ...]:
        return tuple(self.frame[s] for s in slots)

    def _permute_slots(self, slots: Sequence[int]) -> None:
        if self.mode == "legacy":
            return
        p = self.rng.permutation(len(slots))
        if self.mode == "faithful":
            vals = [self.frame[s] for s in slots]
            for pos, s in enumerate(slots):
                self.frame[s] = vals[p[pos]]
        elif self.mode == "reference":
            full = list(range(self.n))
            for pos, s in enumerate(slots):
                full[s] = slots[p[pos]]
            self.backend.permute(full)

    def _test(self, call: int, stage: Stage, i: Qutrit, j: Qutrit) -> bool:
        self.swap_tests += 1
        pi, pj = self.frame[i], self.frame[j]
        anti = self.backend.swap_test(pi, pj, self.rng.random())
        self._emit(SwapTest(call, stage, (pi, pj), anti))
        return anti

    def _pair(self, qudits: Sequence[Qutrit]) -> tuple[Qutrit, Qutrit]:
        i, j = self.rng.choice(len(qudits), size=2, replace=False)
        return qudits[i], qudits[j]

    def _grow(self, call: int, block: list[Qutrit], r: Qutrit):
        """Sec. VI protocol for the measurement {Pi-_{block+r}, I - Pi-_{block+r}}.

        Returns (block, None) on the antisymmetric outcome and (block, returned) otherwise.
        Every permutation in the protocol is a relabeling; "move the pair to positions k and
        k + 1" puts i last in the block and returns j to the pool.
        """
        k = len(block)
        if k == 1:
            if self._test(call, Stage.GROW_K1, block[0], r):
                return block + [r], None
            return block, r

        everyone = block + [r]
        self._permute_slots(everyone)

        def eject(i, j):
            return [q for q in everyone if q not in (i, j)] + [i], j

        lim = self.limits
        for _ in range(lim.certify(k)):
            i, j = self._pair(everyone)
            if not self._test(call, Stage.CERTIFY, i, j):
                block, r = eject(i, j)
                break
        else:
            return everyone, None

        recover, budget = lim.recover(k), lim.recovery_budget(k)
        streak = used = 0
        while streak < recover and used < budget:
            i, j = self._pair(block)
            used += 1
            if self._test(call, Stage.RECOVER, i, j):
                streak += 1
            else:
                block, r = eject(i, j)
                streak = 0
        self._permute_slots(block)
        return block, r

    def run(self) -> Optional[Diagram]:
        """Return the Young diagram as row lengths, or None (legacy) / (n, 0, ...) on cutoff."""
        rng, lim = self.rng, self.limits
        self._permute_slots(list(range(self.n)))
        rest = list(range(self.n))
        k_max = min(self.n, D)
        while rest:
            block = [rest.pop(rng.integers(len(rest)))]
            self._emit(BlockStart(self.frame[block[0]]))
            misses = 0
            while rest and len(block) < k_max and misses < lim.patience(len(block)):
                if self.calls >= lim.max_calls:
                    self.hit_cutoff = True
                    if self.mode == "legacy":
                        return None
                    return (self.n,) + (0,) * (D - 1)
                call = self.calls
                self.calls += 1
                r = rest.pop(rng.integers(len(rest)))
                self._emit(CallStart(call, self._phys(block), self.frame[r]))
                block, back = self._grow(call, block, r)
                self._emit(
                    CallEnd(
                        call,
                        self._phys(block),
                        None if back is None else self.frame[back],
                    )
                )
                if back is None:
                    misses = 0
                else:
                    rest.append(back)
                    misses += 1
            phys_block = self._phys(block)
            self.blocks.append(phys_block)
            self._emit(BlockDone(phys_block))
            k_max = len(block)
        heights = [len(b) for b in self.blocks]
        return tuple(sum(1 for h in heights if h > row) for row in range(D))


class DenseQutrits:
    """State vector of n qutrits as a (3,)*n array, real or complex."""

    def __init__(self, psi: np.ndarray):
        n = round(math.log(psi.size, D))
        if D**n != psi.size:
            raise ValueError(f"state size {psi.size} is not a power of {D}")
        norm = float(np.sum((psi.conj() * psi).real))
        if abs(norm - 1) > 1e-9:
            raise ValueError(f"state is not normalized: <psi|psi> = {norm}")
        self.n = n
        self.psi = psi.reshape((D,) * n)
        self.last_p_anti = math.nan

    @classmethod
    def from_letters(cls, letters: Sequence[int], unitary: Optional[np.ndarray] = None):
        """|letters>, or U^{(x)n}|letters> when `unitary` is given."""
        if unitary is None:
            psi = np.zeros((D,) * len(letters))
            psi[tuple(letters)] = 1.0
            return cls(psi)
        psi = np.ones(())
        for a in letters:
            psi = np.multiply.outer(psi, unitary[:, a])
        return cls(psi)

    def permute(self, perm: Sequence[int]) -> None:
        self.psi = np.transpose(self.psi, perm).copy()

    def swap_test(self, i: Qutrit, j: Qutrit, u: float) -> bool:
        swapped = np.swapaxes(self.psi, i, j)
        anti = (self.psi - swapped) / 2
        # The real branch repeats schur_sim.Run.swap_test's arithmetic bit for bit.
        squares = anti * anti if anti.dtype.kind == "f" else (anti.conj() * anti).real
        p_anti = float(squares.sum())
        self.last_p_anti = p_anti
        if u < p_anti:
            self.psi = anti / math.sqrt(p_anti)
            return True
        sym = (self.psi + swapped) / 2
        self.psi = sym / np.linalg.norm(sym)
        return False


def sample_letters(n: int, spectrum: Sequence[float], rng: np.random.Generator) -> np.ndarray:
    """One basis string from diag(spectrum)^{(x)n}, drawn as schur_sim draws it."""
    return rng.choice(D, size=n, p=np.asarray(spectrum, dtype=float))


def generate_trace(
    n: int,
    eps: float,
    seed: int,
    spectrum: Sequence[float] = DEFAULT_SPECTRUM,
    unitary: Optional[np.ndarray] = None,
    mode: str = "legacy",
) -> tuple[Optional[Diagram], list[TraceEvent]]:
    """Deterministic trace of one run on rho^{(x)n}, rho = U diag(spectrum) U^dagger.

    Without `unitary`, U is the identity, and the run equals schur_sim.Run for the same seed.
    """
    if mode not in VALID_MODES:
        raise ValueError(f"unknown mode {mode!r}; expected one of {VALID_MODES}")
    rng = np.random.default_rng(seed)
    backend = DenseQutrits.from_letters(sample_letters(n, spectrum, rng), unitary)
    events: list[TraceEvent] = []
    diagram = Engine(n, eps, rng, backend, events.append, mode=mode).run()
    return diagram, events
