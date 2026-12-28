"""Qutrit simulation of BJPM26 Algorithm 2 (arXiv:2610.02103).

Runs weak/unitary Schur sampling on rho^{(x)n} two ways and compares the
measured Young-diagram distribution with the exact Schur-Weyl one:

  ideal : each growth step is an exact antisymmetric projective measurement
  swap  : each growth step uses only pairwise SWAP tests (paper Sec. VI)

Usage: python3 schur_sim.py <n> <trials> <ideal|swap> [eps] [seed]
"""
import math
import sys
from collections import Counter

import numpy as np

D = 3
SPECTRUM = np.array([0.6, 0.3, 0.1])


def partitions(n):
    return [
        (a, b, n - a - b)
        for a in range(n, -1, -1)
        for b in range(min(a, n - a), -1, -1)
        if b >= n - a - b >= 0
    ]


def dim_sn_irrep(lam):
    cols = [sum(1 for row in lam if row > j) for j in range(lam[0])]
    hooks = 1
    for i, row in enumerate(lam):
        for j in range(row):
            hooks *= (row - j - 1) + (cols[j] - i - 1) + 1
    return math.factorial(sum(lam)) // hooks


def schur_poly(lam, x):
    num = np.linalg.det([[xi ** (lam[j] + D - 1 - j) for j in range(D)] for xi in x])
    den = np.linalg.det([[xi ** (D - 1 - j) for j in range(D)] for xi in x])
    return num / den


def exact_distribution(n):
    return {lam: dim_sn_irrep(lam) * schur_poly(lam, SPECTRUM) for lam in partitions(n)}


class Run:
    def __init__(self, n, eps, rng):
        self.n, self.rng = n, rng
        dt = min(n, D)
        self.max_calls = math.ceil(6 * n * dt**2 * math.log(4 * math.e * n / eps))
        self.eta = eps / (2 * self.max_calls)
        self.patience = lambda k: math.ceil(n * (k + 1) * math.log(4 * n / eps))
        self.swap_bound = 4 * dt * self.max_calls * math.log(3 / self.eta)
        self.swap_tests = 0
        self.calls = 0
        letters = rng.choice(D, size=n, p=SPECTRUM)
        self.psi = np.zeros((D,) * n)
        self.psi[tuple(letters)] = 1.0

    def swap_test(self, i, j):
        """Projects qudits i, j; returns True on the antisymmetric outcome."""
        self.swap_tests += 1
        swapped = np.swapaxes(self.psi, i, j)
        anti = (self.psi - swapped) / 2
        p_anti = float(np.sum(anti * anti))
        if self.rng.random() < p_anti:
            self.psi = anti / math.sqrt(p_anti)
            return True
        sym = (self.psi + swapped) / 2
        self.psi = sym / np.linalg.norm(sym)
        return False

    def random_pair(self, qudits):
        i, j = self.rng.choice(len(qudits), size=2, replace=False)
        return qudits[i], qudits[j]

    def grow_ideal(self, block, r):
        """Exact measurement {Pi^-_{block+r}, I - Pi^-_{block+r}} via Eq. (43)."""
        k = len(block)
        proj = self.psi - sum(np.swapaxes(self.psi, i, r) for i in block)
        proj = proj / (k + 1)
        p = float(np.sum(proj * proj))
        if self.rng.random() < p:
            self.psi = proj / math.sqrt(p)
            return block + [r], None
        rest = self.psi - proj
        self.psi = rest / np.linalg.norm(rest)
        return block, r

    def grow_swap(self, block, r):
        """Sec. VI protocol: the same measurement from pairwise SWAP tests."""
        k = len(block)
        if k == 1:
            return (block + [r], None) if self.swap_test(block[0], r) else (block, r)
        everyone = block + [r]
        log = math.log(3 / self.eta)
        certify = math.ceil(k * log)
        recover = math.ceil((k - 1) * log)
        budget = recover + math.ceil(2 * k * (k - 1) / (k + 1) * log)

        def eject(i, j):
            return [q for q in everyone if q not in (i, j)] + [i], j

        for _ in range(certify):
            i, j = self.random_pair(everyone)
            if not self.swap_test(i, j):
                block, r = eject(i, j)
                break
        else:
            return everyone, None

        streak = used = 0
        while streak < recover and used < budget:
            i, j = self.random_pair(block)
            used += 1
            if self.swap_test(i, j):
                streak += 1
            else:
                block, r = eject(i, j)
                streak = 0
        return block, r

    def sample(self, mode):
        grow = self.grow_ideal if mode == "ideal" else self.grow_swap
        rest = list(range(self.n))
        blocks = []
        k_max = min(self.n, D)
        while rest:
            block = [rest.pop(self.rng.integers(len(rest)))]
            misses = 0
            while rest and len(block) < k_max and misses < self.patience(len(block)):
                if self.calls >= self.max_calls:
                    return None
                self.calls += 1
                r = rest.pop(self.rng.integers(len(rest)))
                block, back = grow(block, r)
                if back is None:
                    misses = 0
                else:
                    rest.append(back)
                    misses += 1
            blocks.append(block)
            k_max = len(block)
        self.blocks = blocks
        heights = [len(b) for b in blocks]
        return tuple(sum(1 for h in heights if h > row) for row in range(D))

    def worst_block_antisymmetry(self):
        """Largest <SWAP> over pairs inside extracted columns; -1 means exact."""
        worst = -1.0
        for block in self.blocks:
            for a, b in zip(block, block[1:]):
                worst = max(worst, float(np.sum(self.psi * np.swapaxes(self.psi, a, b))))
        return worst


def main():
    n, trials, mode = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    eps = float(sys.argv[4]) if len(sys.argv) > 4 else 0.1
    rng = np.random.default_rng(int(sys.argv[5]) if len(sys.argv) > 5 else 0)
    exact = exact_distribution(n)
    assert abs(sum(exact.values()) - 1) < 1e-9, "exact distribution must sum to 1"

    counts, tests, calls, aborted, worst = Counter(), [], [], 0, -1.0
    for _ in range(trials):
        run = Run(n, eps, rng)
        lam = run.sample(mode)
        if lam is None:
            aborted += 1
            continue
        counts[lam] += 1
        tests.append(run.swap_tests)
        calls.append(run.calls)
        worst = max(worst, run.worst_block_antisymmetry())

    done = trials - aborted
    print(f"n={n} d={D} mode={mode} eps={eps} trials={trials} aborted={aborted}")
    print(f"{'lambda':>12} {'exact':>8} {'measured':>9} {'std err':>8}")
    tv = 0.0
    for lam, p in exact.items():
        q = counts[lam] / done
        tv += abs(p - q) / 2
        print(f"{str(lam):>12} {p:8.4f} {q:9.4f} {math.sqrt(p * (1 - p) / done):8.4f}")
    stray = sum(c for lam, c in counts.items() if lam not in exact)
    print(f"total variation distance {tv:.4f}; samples outside valid diagrams {stray}")
    print(f"worst <SWAP> inside an extracted column {worst:+.6f} (ideal -1)")
    print(f"antisymmetric-measurement calls: mean {np.mean(calls):.0f}, max {max(calls)}, "
          f"cutoff M {run.max_calls}")
    if mode == "swap":
        print(f"SWAP tests: mean {np.mean(tests):.0f}, max {max(tests)}, "
              f"paper bound {run.swap_bound:.0f}")


if __name__ == "__main__":
    main()
