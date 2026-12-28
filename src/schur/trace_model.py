"""Model-generated protocol traces for large n, with no state vector.

Every trace this module produces is MODEL-GENERATED. It has the shape of
schur.protocol.generate_trace (diagram, list of TraceEvent), so routers replay it through
schur.router.replay, but its SWAP-test outcomes come from the model below, not from a
quantum state.

The control flow is the real one: `ModelQutrits` is a Backend for schur.protocol.Engine, so
pair choices, candidates, R(k), L*, L, T, the cutoff M, and every event come from the engine
code itself. Only the outcome probability of each SWAP test is modelled.

The model, piece by piece, with its source:

1. Sector. The Young diagram of rho^{(x)n} is drawn as the RSK shape of n i.i.d. letters
   from the spectrum (Schur-Weyl duality; my derivation: the RSK shape distribution of an
   i.i.d. word is dim(P_lambda) s_lambda(spectrum), which tests/test_trace_model.py checks
   against schur_sim.exact_distribution). mu is the sector of the qutrits not yet extracted
   (B in Algorithm 2, BJPM26 (arXiv:2610.02103v1) lines 1033 to 1039).
2. Repeated test. A test of the same pair with no other test on either qutrit in between
   repeats the last outcome (projective measurement; the harness rule determined_flags).
3. k = 2 calls inside one call are exact given the sector of the three qutrits. In sector
   lambda_0 = (1,1,1) every test is antisymmetric (lines 1716 to 1720). In lambda_1 = (2,1)
   the multiplicity state is a vector of the 2-dim standard irrep of S_3 (Lemma 6, lines
   4539 to 4604), represented here as v in R^3 with sum 0 indexed by the three qutrits, on
   which a transposition swaps two coordinates. A test of (x, y) is antisymmetric with
   probability (v_x - v_y)^2 / (2 |v|^2) and collapses v (my derivation). It reproduces the
   paper's symmetric rate 1/k = 1/2 per random pair (lines 1902 to 1906), the overlap
   a = 3/4 for the first recovery test (Eq. (85), lines 2022 to 2027), and r = 0 at k = 2
   (Eq. (88), lines 2046 to 2056). The promise (Eq. (63), lines 1709 to 1715) sets
   v = e_b0 - e_b1 at call start.
4. Waiting regime, exact. If mu has one row, every pair in B is symmetric, so every k = 1
   test is symmetric. If mu has at most two rows, no three qutrits of B are antisymmetric,
   so every k = 2 call is in lambda_1 (Lemma 2, lines 755 to 779; my derivation).
5. Growth regime, approximate (my derivation, not from the paper). The probability that the
   block A of size k grows by a fresh candidate is Q(k + 1) / Q(k), where Q(m) is the
   probability that m given qutrits are antisymmetric in a permutation-invariant state of
   irrep mu: Q(m) = sum over nu with mu / nu a vertical m-strip of f^nu / f^mu (Pieri's rule,
   lines 514 to 540). The true state is not permutation invariant (earlier failed tests
   leave symmetric pairs), so this is not exact. Eq. (50) (lines 1476 to 1480) is only a
   lower bound on this rate (docs/PROTOCOL.md, Appendix C, "Where it is loose"); the model
   does not use it. If the candidate is the qutrit the previous call of this block returned
   and the block is unchanged, the triple is already known to be in lambda_1, so the call
   cannot grow.
6. After a block of height h is extracted, the new mu is mu minus a vertical h-strip, drawn
   with weight f^nu (my derivation; when h equals the number of rows of mu, which holds
   with probability >= 1 - eps/2, the strip is the first column, Lemma 2).
"""
from __future__ import annotations

import math
from functools import lru_cache
from itertools import product
from typing import Optional, Sequence

import numpy as np

from .protocol import D, DEFAULT_SPECTRUM, Diagram, Engine
from .types import BlockDone, CallEnd, CallStart, Qutrit, TraceEvent

Shape = tuple[int, ...]


def rsk_shape(word: Sequence[int]) -> Shape:
    """Row lengths of the RSK insertion tableau of `word` (row insertion)."""
    rows: list[list[int]] = []
    for x in word:
        for row in rows:
            bump = next((i for i, y in enumerate(row) if y > x), None)
            if bump is None:
                row.append(x)
                break
            row[bump], x = x, row[bump]
        else:
            rows.append([x])
    return tuple(len(r) for r in rows)


def sample_shape(n: int, spectrum: Sequence[float], rng: np.random.Generator) -> Shape:
    return rsk_shape(rng.choice(D, size=n, p=np.asarray(spectrum, dtype=float)).tolist())


@lru_cache(maxsize=None)
def dim_irrep(shape: Shape) -> int:
    """f^shape by the hook length formula."""
    shape = tuple(r for r in shape if r)
    n = sum(shape)
    cols = [sum(1 for r in shape if r > c) for c in range(shape[0])] if shape else []
    hooks = 1
    for i, r in enumerate(shape):
        for c in range(r):
            hooks *= (r - c - 1) + (cols[c] - i - 1) + 1
    return math.factorial(n) // hooks


def vertical_strips(mu: Shape, m: int) -> list[Shape]:
    """All nu with mu / nu a vertical strip of m boxes (at most one box per row)."""
    out = []
    for drop in product((0, 1), repeat=len(mu)):
        if sum(drop) != m:
            continue
        nu = tuple(r - d for r, d in zip(mu, drop))
        if all(nu[i] >= nu[i + 1] for i in range(len(nu) - 1)):
            out.append(tuple(r for r in nu if r))
    return out


@lru_cache(maxsize=None)
def antisym_prob(mu: Shape, m: int) -> float:
    """Q(m): chance that m given qutrits are antisymmetric, permutation-invariant state in mu."""
    total = sum(dim_irrep(nu) for nu in vertical_strips(mu, m))
    return total / dim_irrep(mu)


def growth_prob(mu: Shape, k: int) -> float:
    q = antisym_prob(mu, k)
    return antisym_prob(mu, k + 1) / q if q > 0 else 0.0


class ModelQutrits:
    """Backend for schur.protocol.Engine whose outcomes come from the sector model."""

    def __init__(self, shape: Shape, rng: np.random.Generator):
        self.mu = tuple(shape)
        self.rng = rng
        self.last: dict[Qutrit, tuple[frozenset, bool]] = {}
        self.block: tuple[Qutrit, ...] = ()
        self.candidate: Optional[Qutrit] = None
        self.prev_end: Optional[tuple[tuple[Qutrit, ...], Optional[Qutrit]]] = None
        self.triple: Optional[dict[Qutrit, float]] = None  # S_3 vector; None means lambda_0

    def listen(self, event: TraceEvent) -> None:
        if isinstance(event, CallStart):
            self._start_call(event.block, event.candidate)
        elif isinstance(event, CallEnd):
            self.prev_end = (event.block, event.returned)
        elif isinstance(event, BlockDone):
            strips = vertical_strips(self.mu, len(event.block))
            weights = np.array([dim_irrep(nu) for nu in strips], dtype=float)
            self.mu = strips[self.rng.choice(len(strips), p=weights / weights.sum())]
            self.prev_end = None

    def _start_call(self, block: tuple[Qutrit, ...], r: Qutrit) -> None:
        self.block, self.candidate = block, r
        if len(block) != 2:
            return
        b0, b1 = block
        repeat = self.prev_end == (block, r)
        p_grow = 0.0 if repeat else growth_prob(self.mu, 2)
        if self.rng.random() < p_grow:
            self.triple = None
        else:
            self.triple = {b0: 1.0, b1: -1.0, r: 0.0}

    def _p_anti(self, i: Qutrit, j: Qutrit) -> float:
        k = len(self.block)
        if k == 1:
            return growth_prob(self.mu, 1)
        if k != 2:
            raise ValueError(f"block size {k}: no SWAP-test call exists for d = 3")
        v = self.triple
        if v is None:
            return 1.0
        norm2 = sum(x * x for x in v.values())
        return (v[i] - v[j]) ** 2 / (2 * norm2)

    def _collapse(self, i: Qutrit, j: Qutrit, anti: bool) -> None:
        v = self.triple
        if v is None or len(self.block) != 2:
            return
        if anti:
            for q in v:
                v[q] = 0.0
            v[i], v[j] = 1.0, -1.0
        else:
            mean = (v[i] + v[j]) / 2
            v[i] = v[j] = mean

    def swap_test(self, i: Qutrit, j: Qutrit, u: float) -> bool:
        pair = frozenset((i, j))
        li, lj = self.last.get(i), self.last.get(j)
        if li is not None and lj is not None and li[0] == pair and lj[0] == pair:
            anti = li[1]
        else:
            anti = u < self._p_anti(i, j)
        self._collapse(i, j, anti)
        self.last[i] = self.last[j] = (pair, anti)
        return anti


def model_trace(
    n: int,
    eps: float,
    seed: int,
    spectrum: Sequence[float] = DEFAULT_SPECTRUM,
    mode: str = "legacy",
) -> tuple[Optional[Diagram], list[TraceEvent]]:
    """MODEL-GENERATED trace of one run. Same return shape as protocol.generate_trace."""
    # generate_trace uses default_rng(seed), and [seed, 0] is the same stream (SeedSequence
    # zero-pads). Sharing it would correlate model and engine runs of one seed in the validation.
    rng = np.random.default_rng([seed, 2])
    model_rng = np.random.default_rng([seed, 1])
    backend = ModelQutrits(sample_shape(n, spectrum, model_rng), model_rng)
    events: list[TraceEvent] = []

    def listener(event: TraceEvent) -> None:
        backend.listen(event)
        events.append(event)

    diagram = Engine(n, eps, rng, backend, listener, mode=mode).run()
    return diagram, events
