"""EXPERIMENTAL, NOT BJPM26. Protocol-level variants of Algorithm 2 that change how r is chosen.

These variants change the protocol, not only its routing. They are quarantined: none of
them is a benchmark variant (experiments/variants.py), and nothing here feeds the hillclimb
metric. BJPM26 Algorithm 2 draws r uniformly from B \\ A (BJPM26 (arXiv:2610.02103v1) lines 1112 to
1137); its analysis gets the symmetry it needs from that choice (lines 1404 to 1409, Eq.
(C2) at lines 3449 to 3453). This script measures what breaks when r is chosen locally.

One command per table, deterministic seeds, rows written to results/protocol_variants.csv:

    .venv/bin/python experiments/protocol_variants.py --table mixture
    .venv/bin/python experiments/protocol_variants.py --table adversarial
    .venv/bin/python experiments/protocol_variants.py --table entangled
    .venv/bin/python experiments/protocol_variants.py --table twirl
    .venv/bin/python experiments/protocol_variants.py --table precise

Policies (each a rule for "which r next", "when to give up", "which pairs in parallel"):
  V0       the engine as is: uniform r, patience R(k).
  V1-<arr> nearest remaining qutrit to the block on <arr>, key (distance, failed tries).
  V1s-<arr> local sweep: key (failed tries, distance). Not in the brief; it separates
           "prefer near" from "never look far".
  V2m<m>-<arr> V1, but every m-th call draws r uniformly (a long-range pick).
  V3-sweep round-robin in label order; give up after one full sweep with no growth.
  V3-R     round-robin in label order with the paper's patience R(k).
  V4-<arr> one parallel round of SWAP tests on a nearest-neighbor matching first; intact
           antisymmetric pairs seed later blocks; then uniform r as in V0.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import math
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import schur_sim  # noqa: E402
from schur.protocol import D, DEFAULT_SPECTRUM, DenseQutrits, Engine, sample_letters  # noqa: E402
from schur.types import BlockStart, CallEnd, CallStart, Stage  # noqa: E402

EPS = 0.1
SEED = 20261121
CSV_PATH = ROOT / "results" / "protocol_variants.csv"


def sites(n: int, arrangement: str) -> list[tuple[int, int]]:
    """Site of qutrit q: a line, or a near-square grid of width ceil(sqrt(n)) in row-major order."""
    if arrangement == "line":
        return [(0, q) for q in range(n)]
    width = math.ceil(math.sqrt(n))
    return [(q // width, q % width) for q in range(n)]


def manhattan(a, b) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def matching_order(n: int, arrangement: str) -> list[int]:
    """Labels in snake order, so consecutive labels are neighbors on either arrangement."""
    pos = sites(n, arrangement)
    return sorted(range(n), key=lambda q: (pos[q][0], pos[q][1] if pos[q][0] % 2 == 0 else -pos[q][1]))


class Uniform:
    """V0. Consumes the random stream exactly as Engine.run does."""

    pairs_first = False

    def __init__(self, n: int, arrangement: str = "line"):
        self.n, self.arrangement = n, arrangement
        self.pos = sites(n, arrangement)

    def new_block(self) -> None:
        pass

    def grew(self) -> None:
        pass

    def failed(self, q: int) -> None:
        pass

    def seed(self, eng, rest: list[int]) -> int:
        return rest.pop(eng.rng.integers(len(rest)))

    def candidate(self, eng, block: list[int], rest: list[int]) -> int:
        return rest.pop(eng.rng.integers(len(rest)))

    def keep_trying(self, eng, block: list[int], misses: int, pool: int) -> bool:
        return misses < eng.limits.patience(len(block))


class LocalFirst(Uniform):
    """V1 (distance first), V1s (tries first), V2 (V1 with every m-th call uniform)."""

    def __init__(self, n, arrangement, tries_first=False, mix_every=0):
        super().__init__(n, arrangement)
        self.tries_first, self.mix_every = tries_first, mix_every
        self.tries: Counter = Counter()

    def new_block(self):
        self.tries = Counter()

    grew = new_block

    def failed(self, q):
        self.tries[q] += 1

    def candidate(self, eng, block, rest):
        # eng.calls already counts this call, so this is "every m-th call".
        if self.mix_every and eng.calls % self.mix_every == 0:
            eng.long_range_picks += 1
            return super().candidate(eng, block, rest)
        keys = []
        for q in rest:
            dist = min(manhattan(self.pos[b], self.pos[q]) for b in block)
            keys.append((self.tries[q], dist) if self.tries_first else (dist, self.tries[q]))
        best = min(keys)
        ties = [i for i, key in enumerate(keys) if key == best]
        return rest.pop(ties[eng.rng.integers(len(ties))])


class RoundRobin(Uniform):
    """V3. Deterministic sweep in label order; the seed is the lowest remaining label."""

    def __init__(self, n, arrangement="line", full_patience=False):
        super().__init__(n, arrangement)
        self.full_patience = full_patience
        self.last = -1

    def _take(self, rest, q):
        rest.remove(q)
        self.last = q
        return q

    def seed(self, eng, rest):
        return self._take(rest, min(rest))

    def candidate(self, eng, block, rest):
        later = [q for q in rest if q > self.last]
        return self._take(rest, min(later) if later else min(rest))

    def keep_trying(self, eng, block, misses, pool):
        if self.full_patience:
            return super().keep_trying(eng, block, misses, pool)
        return misses < pool


class ParallelPairs(Uniform):
    """V4. One round of disjoint nearest-neighbor SWAP tests before Algorithm 2."""

    pairs_first = True


def make_policy(name: str, n: int):
    base, _, arrangement = name.partition("-")
    if base == "V0":
        return Uniform(n)
    if base == "V1":
        return LocalFirst(n, arrangement)
    if base == "V1s":
        return LocalFirst(n, arrangement, tries_first=True)
    if base.startswith("V2m"):
        return LocalFirst(n, arrangement, mix_every=int(base[3:]))
    if base == "V3":
        return RoundRobin(n, full_patience=arrangement == "R")
    if base == "V4":
        return ParallelPairs(n, arrangement)
    raise ValueError(name)


ALL_POLICIES = (
    "V0", "V1-line", "V1-grid", "V1s-line", "V1s-grid",
    "V2m2-line", "V2m4-line", "V2m8-line", "V2m2-grid", "V2m4-grid", "V2m8-grid",
    "V3-sweep", "V3-R", "V4-line", "V4-grid",
)


class PolicyEngine(Engine):
    """Engine.run with the choice of seed, candidate, and stopping rule taken from a policy.

    The SWAP-test protocol for each call (Engine._grow) is unchanged.
    """

    def __init__(self, n, eps, rng, backend, policy, listener=None):
        super().__init__(n, eps, rng, backend, listener)
        self.policy = policy
        self.long_range_picks = 0
        self.parallel_tests = 0
        self.dissolved_pairs = 0

    def _matching_round(self, rest: list[int]) -> list[tuple[int, int]]:
        order = matching_order(self.n, self.policy.arrangement)
        pairs = []
        for a, b in zip(order[0::2], order[1::2]):
            call = self.calls
            self.calls += 1
            self.parallel_tests += 1
            self._emit(CallStart(call, (a,), b))
            anti = self._test(call, Stage.GROW_K1, a, b)
            self._emit(CallEnd(call, (a, b) if anti else (a,), None if anti else b))
            if anti:
                pairs.append((a, b))
        return pairs

    @property
    def rounds(self) -> int:
        return self.swap_tests - self.parallel_tests + (1 if self.parallel_tests else 0)

    def run(self):
        lim, pol = self.limits, self.policy
        rest = list(range(self.n))
        k_max = min(self.n, D)
        pairs = self._matching_round(rest) if pol.pairs_first else []
        while rest:
            if pairs and k_max < 2:
                self.dissolved_pairs += len(pairs)
                pairs = []
            if pairs:
                block = list(pairs.pop(0))
                for q in block:
                    rest.remove(q)
            else:
                block = [pol.seed(self, rest)]
            self._emit(BlockStart(block[0]))
            pol.new_block()
            misses = 0
            while rest and len(block) < k_max and pol.keep_trying(self, block, misses, len(rest)):
                if self.calls >= lim.max_calls:
                    return None
                call = self.calls
                self.calls += 1
                r = pol.candidate(self, block, rest)
                # A test that touches an intact pair breaks its promise; it rejoins the pool.
                kept = [p for p in pairs if r not in p]
                self.dissolved_pairs += len(pairs) - len(kept)
                pairs = kept
                self._emit(CallStart(call, tuple(block), r))
                block, back = self._grow(call, block, r)
                self._emit(CallEnd(call, tuple(block), back))
                if back is None:
                    misses = 0
                    pol.grew()
                else:
                    rest.append(back)
                    misses += 1
                    pol.failed(back)
            self.blocks.append(tuple(block))
            k_max = len(block)
        heights = [len(b) for b in self.blocks]
        return tuple(sum(1 for h in heights if h > row) for row in range(D))


class Relabeled:
    """Classical twirl: logical qutrit q is physical qutrit perm[q]."""

    def __init__(self, backend, perm):
        self.backend, self.perm = backend, perm

    def swap_test(self, i, j, u):
        return self.backend.swap_test(self.perm[i], self.perm[j], u)


def sorted_letters(n: int) -> list[int]:
    """Balanced content placed in order along the line, e.g. 0 0 1 1 2 2 for n = 6."""
    return sorted(q % D for q in range(n))


def singlet_state(n: int) -> np.ndarray:
    """Antisymmetric pairs on neighbors (2i, 2i+1) with letters (i mod 3, i+1 mod 3); |0> if n is odd."""
    psi = np.ones(())
    for i in range(n // 2):
        a, b = i % D, (i + 1) % D
        pair = np.zeros((D, D))
        pair[a, b], pair[b, a] = 1 / math.sqrt(2), -1 / math.sqrt(2)
        psi = np.multiply.outer(psi, pair)
    if n % 2:
        psi = np.multiply.outer(psi, np.eye(D)[0])
    return psi


def haar_state(n: int) -> np.ndarray:
    rng = np.random.default_rng(1000 + n)
    v = rng.normal(size=D**n) + 1j * rng.normal(size=D**n)
    return (v / np.linalg.norm(v)).reshape((D,) * n)


def fixed_state(kind: str, n: int) -> np.ndarray:
    if kind == "sorted":
        psi = np.zeros((D,) * n)
        psi[tuple(sorted_letters(n))] = 1.0
        return psi
    if kind == "singlets":
        return singlet_state(n)
    if kind == "haar":
        return haar_state(n)
    raise ValueError(kind)


@lru_cache(maxsize=None)
def character(lam: tuple, mu: tuple) -> int:
    """chi_lam on cycle type mu, by the Murnaghan-Nakayama rule on beta-sets."""
    if not mu:
        return 1 if sum(lam) == 0 else 0
    m, tail = mu[0], mu[1:]
    length = len(lam)
    beta = [lam[i] + length - 1 - i for i in range(length)]
    total = 0
    for b in beta:
        c = b - m
        if c < 0 or c in beta:
            continue
        sign = (-1) ** sum(1 for x in beta if c < x < b)
        new_beta = sorted([x for x in beta if x != b] + [c], reverse=True)
        new_lam = tuple(p for p in (x - (length - 1 - i) for i, x in enumerate(new_beta)) if p > 0)
        total += sign * character(new_lam, tail)
    return total


def cycle_type(perm) -> tuple:
    seen, lengths = set(), []
    for start in range(len(perm)):
        if start in seen:
            continue
        length, q = 0, start
        while q not in seen:
            seen.add(q)
            q = perm[q]
            length += 1
        lengths.append(length)
    return tuple(sorted(lengths, reverse=True))


def exact_from_state(psi: np.ndarray) -> dict:
    """<psi|Pi_lam|psi> with Pi_lam = (f^lam / n!) sum_pi chi_lam(pi) P_pi, for every lam with <= 3 rows."""
    n = psi.ndim
    overlap = defaultdict(complex)
    for perm in itertools.permutations(range(n)):
        overlap[cycle_type(perm)] += np.vdot(psi, np.transpose(psi, perm))
    probs = {}
    for lam in schur_sim.partitions(n):
        parts = tuple(p for p in lam if p > 0)
        value = sum(character(parts, mu) * ov for mu, ov in overlap.items())
        probs[lam] = float((schur_sim.dim_sn_irrep(lam) * value / math.factorial(n)).real)
    total = sum(probs.values())
    if abs(total - 1) > 1e-9:
        raise AssertionError(f"exact distribution sums to {total}")
    return probs


def exact_mixture(n: int, spectrum=DEFAULT_SPECTRUM) -> dict:
    """dim(P_lam) * s_lam(spectrum)."""
    return {lam: schur_sim.dim_sn_irrep(lam) * schur_sim.schur_poly(lam, spectrum) for lam in schur_sim.partitions(n)}


INPUTS = ("mixture", "sorted", "singlets", "haar")
TWIRLS = ("none", "physical", "classical")


def run_trial(n, kind, twirl, policy_name, rng, psi=None):
    """One run. Returns (diagram, engine, line distance sum, grid distance sum)."""
    if kind == "mixture":
        backend = DenseQutrits.from_letters(sample_letters(n, DEFAULT_SPECTRUM, rng))
    else:
        backend = DenseQutrits(psi.copy())
    perm = list(range(n))
    if twirl == "physical":
        backend = DenseQutrits(np.transpose(backend.psi, rng.permutation(n)).copy())
    elif twirl == "classical":
        perm = [int(q) for q in rng.permutation(n)]
        backend = Relabeled(backend, perm)
    line, grid = sites(n, "line"), sites(n, "grid")
    dist = [0, 0]

    def listen(event):
        if isinstance(event, CallStart):
            r = perm[event.candidate]
            block = [perm[b] for b in event.block]
            dist[0] += min(manhattan(line[b], line[r]) for b in block)
            dist[1] += min(manhattan(grid[b], grid[r]) for b in block)

    engine = PolicyEngine(n, EPS, rng, backend, make_policy(policy_name, n), listen)
    return engine.run(), engine, dist[0], dist[1]


def run_config(spec):
    table, policy_name, kind, twirl, n, trials = spec
    psi = None if kind == "mixture" else fixed_state(kind, n)
    exact = exact_mixture(n) if kind == "mixture" else exact_from_state(psi)
    ids = (INPUTS.index(kind), TWIRLS.index(twirl), ALL_POLICIES.index(policy_name))
    counts: Counter = Counter()
    tests = calls = rounds = line = grid = long_range = dissolved = 0
    for t in range(trials):
        rng = np.random.default_rng([SEED + (table == "precise"), n, *ids, t])
        diagram, eng, dl, dg = run_trial(n, kind, twirl, policy_name, rng, psi)
        counts[diagram] += 1
        tests += eng.swap_tests
        calls += eng.calls
        rounds += eng.rounds
        line += dl
        grid += dg
        long_range += eng.long_range_picks
        dissolved += eng.dissolved_pairs
    tvd, worst_z, worst = 0.0, 0.0, ""
    for lam in set(exact) | set(counts):
        p, c = exact.get(lam, 0.0), counts.get(lam, 0)
        tvd += abs(c / trials - p) / 2
        if p > 1e-15 and p < 1 - 1e-15:
            z = (c - trials * p) / math.sqrt(trials * p * (1 - p))
        elif p > 1 - 1e-15:
            z = 0.0 if c == trials else math.inf
        else:
            z = math.inf if c else 0.0
        if abs(z) > abs(worst_z):
            worst_z, worst = z, "cutoff" if lam is None else "".join(map(str, lam))
    return {
        "table": table, "policy": policy_name, "input": kind, "twirl": twirl, "n": n, "trials": trials,
        "tvd": round(tvd, 4), "max_abs_z": round(abs(worst_z), 2), "worst_diagram": worst,
        "consistent": abs(worst_z) <= 3,
        "mean_tests": round(tests / trials, 2), "mean_calls": round(calls / trials, 2),
        "mean_rounds": round(rounds / trials, 2),
        "dist_line_per_call": round(line / max(calls, 1), 3), "dist_grid_per_call": round(grid / max(calls, 1), 3),
        "long_range_picks": round(long_range / trials, 2), "dissolved_pairs": round(dissolved / trials, 3),
        "counts": " ".join(f"{'cutoff' if k is None else ''.join(map(str, k))}:{v}" for k, v in sorted(counts.items(), key=str)),
        "exact": " ".join(f"{''.join(map(str, k))}:{v:.4f}" for k, v in sorted(exact.items(), key=str)),
    }


MAIN = ("V0", "V1-line", "V1-grid", "V1s-line", "V2m2-line", "V2m4-line", "V2m8-line",
        "V3-sweep", "V3-R", "V4-line", "V4-grid")
TWIRL_SET = ("V0", "V1-line", "V1s-line", "V3-R")
# Trials per n, cut to fit the machine: a run at n = 6 costs about 1200 SWAP tests.
TRIALS = {3: 2000, 4: 1000, 5: 400, 6: 200}
# The variants the screen above cannot settle, rerun on fresh seeds with more trials.
PRECISE = ("V0", "V1s-line", "V2m2-line", "V2m4-line", "V2m8-line", "V3-R", "V4-line", "V4-grid")
PRECISE_TRIALS = {3: 6000, 4: 3000, 5: 1500, 6: 1000}


def table_specs(table: str, trials: int | None = None):
    def spec(policy, kind, twirl, n):
        return (table, policy, kind, twirl, n, trials or TRIALS[n])

    small = (3, 4, 5, 6)
    if table == "mixture":
        return [spec(p, "mixture", "none", n) for n in small for p in MAIN]
    if table == "adversarial":
        return ([spec(p, "sorted", "none", n) for n in small for p in MAIN]
                + [spec(p, "sorted", "physical", n) for n in small for p in TWIRL_SET])
    if table == "entangled":
        return ([spec(p, "singlets", tw, n) for n in (4, 6) for tw, ps in (("none", MAIN), ("physical", TWIRL_SET)) for p in ps]
                + [spec(p, "haar", tw, 4) for tw, ps in (("none", MAIN), ("physical", TWIRL_SET)) for p in ps])
    if table == "twirl":
        return [spec(p, kind, "classical", 4) for kind in ("sorted", "singlets") for p in TWIRL_SET]
    if table == "precise":
        return [(table, p, kind, "none", n, PRECISE_TRIALS[n])
                for n in (6, 5, 4, 3) for kind in ("mixture", "sorted") for p in PRECISE]
    raise ValueError(table)


COLUMNS = ("table", "policy", "input", "twirl", "n", "trials", "tvd", "max_abs_z", "worst_diagram", "consistent",
           "mean_tests", "mean_calls", "mean_rounds", "dist_line_per_call", "dist_grid_per_call",
           "long_range_picks", "dissolved_pairs", "counts", "exact")
SHOWN = COLUMNS[1:-2]


def save(table: str, rows: list[dict]) -> None:
    old = []
    if CSV_PATH.exists():
        with CSV_PATH.open() as f:
            old = [r for r in csv.DictReader(f) if r["table"] != table]
    with CSV_PATH.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(old + rows)


def markdown(rows: list[dict]) -> str:
    lines = ["| " + " | ".join(SHOWN) + " |", "|" + "---|" * len(SHOWN)]
    for r in rows:
        cells = [("**FAIL**" if not r[c] else "ok") if c == "consistent" else str(r[c]) for c in SHOWN]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--table", required=True, choices=("mixture", "adversarial", "entangled", "twirl", "precise"))
    parser.add_argument("--trials", type=int, default=None, help="override TRIALS for every n")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    specs = table_specs(args.table, args.trials)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run_config, specs))
    save(args.table, rows)
    print(f"experimental, not BJPM26. table {args.table}: {len(rows)} configurations, eps = {EPS}, seed {SEED}")
    print(markdown(rows))


if __name__ == "__main__":
    main()
