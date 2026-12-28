"""EXPERIMENTAL, NOT BJPM26. Recovery length L = 1 at k = 2, and skipping determined SWAP tests.

Two checks, one command:

    .venv/bin/python experiments/recovery_l1.py

1. Coupled. The paper's engine runs unchanged, on a backend that answers a determined test
   (the harness rule `determined_flags`: the last test on both qutrits was this same pair)
   from memory without touching the state. The random stream is the same as the paper's,
   so the trace of executed tests must equal the paper's trace with the determined tests
   removed, outcome for outcome, and the diagram must be the same.
2. Uncoupled. A protocol change: at k = 2 the recovery stops after L = 1 antisymmetric
   outcome, with the paper's budget T kept (docs/PROTOCOL.md, "A possible saving at k = 2").
   Its diagram distribution on the mixture is compared with the exact one.
"""
from __future__ import annotations

import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402
from protocol_variants import exact_mixture  # noqa: E402
from schur.protocol import DEFAULT_SPECTRUM, DenseQutrits, Engine, Limits, generate_trace, sample_letters  # noqa: E402
from schur.types import SwapTest  # noqa: E402

EPS = 0.1
SEED = 20261121


class SkipDetermined:
    """Backend that does not execute a test whose outcome the previous test fixed."""

    def __init__(self, backend):
        self.backend = backend
        self.last: dict[int, frozenset] = {}
        self.outcome: dict[frozenset, bool] = {}
        self.executed: list[tuple[tuple[int, int], bool]] = []

    def swap_test(self, i, j, u):
        pair = frozenset((i, j))
        if self.last.get(i) == pair and self.last.get(j) == pair:
            return self.outcome[pair]
        anti = self.backend.swap_test(i, j, u)
        self.executed.append(((i, j), anti))
        self.last[i] = self.last[j] = pair
        self.outcome[pair] = anti
        return anti


class RecoverOnceLimits(Limits):
    def recover(self, k):
        return 1 if k == 2 else super().recover(k)

    def recovery_budget(self, k):
        return Limits.recover(self, k) + math.ceil(2 * k * (k - 1) / (k + 1) * self.log3eta)


def coupled(n: int, seeds: range) -> dict:
    paper_tests = skipped_tests = 0
    for seed in seeds:
        diagram, events = generate_trace(n, EPS, seed)
        tests = [e for e in events if isinstance(e, SwapTest)]
        informative = [(e.pair, e.antisymmetric) for e, d in zip(tests, determined_flags(events)) if not d]
        rng = np.random.default_rng(seed)
        backend = SkipDetermined(DenseQutrits.from_letters(sample_letters(n, DEFAULT_SPECTRUM, rng)))
        if Engine(n, EPS, rng, backend).run() != diagram or backend.executed != informative:
            raise AssertionError(f"n = {n}, seed {seed}: skipping determined tests changed the run")
        paper_tests += len(tests)
        skipped_tests += len(backend.executed)
    return {"runs": len(seeds), "paper": paper_tests / len(seeds), "executed": skipped_tests / len(seeds)}


def uncoupled(n: int, trials: int) -> dict:
    exact = exact_mixture(n)
    counts: Counter = Counter()
    tests = 0
    for t in range(trials):
        rng = np.random.default_rng([SEED, n, t])
        eng = Engine(n, EPS, rng, DenseQutrits.from_letters(sample_letters(n, DEFAULT_SPECTRUM, rng)))
        eng.limits = RecoverOnceLimits(n, EPS)
        counts[eng.run()] += 1
        tests += eng.swap_tests
    tvd = sum(abs(counts.get(lam, 0) / trials - p) for lam, p in exact.items()) / 2 + counts.get(None, 0) / trials / 2
    z = max(abs(counts.get(lam, 0) - trials * p) / math.sqrt(trials * p * (1 - p)) for lam, p in exact.items() if 0 < p < 1)
    return {"trials": trials, "tvd": round(tvd, 4), "max_abs_z": round(z, 2), "mean_tests": tests / trials}


def main() -> None:
    print("experimental, not BJPM26. eps = 0.1")
    print("| n | coupled runs | paper tests/run | executed when determined tests are skipped | saved | "
          "L=1 trials | L=1 tests/run | L=1 tvd | L=1 max abs z |")
    print("|---|---|---|---|---|---|---|---|---|")
    for n, trials in ((3, 2000), (4, 1000), (5, 400), (6, 200)):
        c = coupled(n, range(100))
        u = uncoupled(n, trials)
        print(f"| {n} | {c['runs']} | {c['paper']:.1f} | {c['executed']:.1f} | {1 - c['executed'] / c['paper']:.1%} "
              f"| {u['trials']} | {u['mean_tests']:.1f} | {u['tvd']} | {u['max_abs_z']} |")


if __name__ == "__main__":
    main()
