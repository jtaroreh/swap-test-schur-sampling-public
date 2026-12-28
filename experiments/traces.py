"""Frozen protocol traces for the hillclimb benchmark.

Each trace is one seeded run of the abstract engine (schur.protocol.generate_trace).
Routers are compared on the same traces, so a cost difference between two routers is
exact, not sampling noise. Traces are cached under .cache/traces because the dense
backend needs about a CPU second per run at n = 10.
"""
from __future__ import annotations

import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from schur.protocol import generate_trace  # noqa: E402

CACHE = ROOT / ".cache" / "traces"

SPECTRA = {
    "mixed": (0.6, 0.3, 0.1),
    "uniform": (1 / 3, 1 / 3, 1 / 3),
    "pure": (1.0, 0.0, 0.0),
}
PRIMARY_NS = (6, 8, 10)
ALL_NS = (3, 4, 5, 6, 8, 10)
PRIMARY_SEEDS = tuple(range(8))
SWEEP_SEEDS = tuple(range(3))


def load_trace(n: int, eps: float, seed: int, spectrum: str):
    """Returns (young_diagram, events). The diagram is None if the run hit the cutoff M."""
    path = CACHE / f"n{n}_eps{eps}_seed{seed}_{spectrum}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    result = generate_trace(n, eps, seed, SPECTRA[spectrum])
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(result))
    return result


def primary_cases():
    return [(n, 0.1, seed, "mixed") for n in PRIMARY_NS for seed in PRIMARY_SEEDS]


def sweep_cases():
    return [
        (n, eps, seed, spectrum)
        for spectrum in SPECTRA
        for eps in (0.1, 0.01)
        for n in ALL_NS
        for seed in SWEEP_SEEDS
    ]


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    cases = sorted(set(primary_cases() + sweep_cases()))
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(load_trace, *zip(*cases)))
    aborted = sum(diagram is None for diagram, _ in results)
    print(f"{len(cases)} traces cached in {CACHE}, {aborted} hit the cutoff")
