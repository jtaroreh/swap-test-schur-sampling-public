"""Faithful-mode protocol traces cached under results/v2/traces/."""
from __future__ import annotations

import argparse
import os
import pickle
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from schur.protocol import generate_trace  # noqa: E402
from schur.types import BlockDone  # noqa: E402

CACHE = ROOT / "results" / "v2" / "traces"

SPECTRA: dict[str, tuple[float, float, float]] = {
    "mixed": (0.6, 0.3, 0.1),
    "uniform": (1 / 3, 1 / 3, 1 / 3),
    "near_pure": (0.98, 0.01, 0.01),
    "pure": (1.0, 0.0, 0.0),
}
NS = (4, 6, 8, 10)
TraceCase = tuple[int, float, int, str]


def trace_path(n: int, eps: float, seed: int, spectrum: str) -> Path:
    if spectrum not in SPECTRA:
        raise KeyError(f"unknown spectrum {spectrum!r}; expected one of {tuple(SPECTRA)}")
    return CACHE / f"n{n}_eps{eps}_seed{seed}_{spectrum}.pkl"


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def did_hit_cutoff(n: int, diagram, events) -> bool:
    """Return True iff a legacy or faithful trace terminated at the max_calls cutoff."""
    return diagram is None or sum(len(e.block) for e in events if isinstance(e, BlockDone)) < n


def load_trace(n: int, eps: float, seed: int, spectrum: str):
    path = trace_path(n, eps, seed, spectrum)
    if path.exists():
        return pickle.loads(path.read_bytes())
    result = generate_trace(n, eps, seed, SPECTRA[spectrum], mode="faithful")
    _atomic_write(path, pickle.dumps(result))
    return result


def _load_case(case: TraceCase):
    return load_trace(*case)


def pilot_cases() -> list[TraceCase]:
    return [(n, 0.1, seed, "mixed") for n in NS for seed in range(10)]


def principal_cases() -> list[TraceCase]:
    return [
        (n, 0.1, seed, spectrum)
        for spectrum in SPECTRA
        for n in NS
        for seed in range(30)
    ] + [
        (n, 0.01, seed, "mixed")
        for n in NS
        for seed in range(30)
    ]


def cases_for_suite(suite: str) -> list[TraceCase]:
    if suite == "pilot":
        return pilot_cases()
    if suite == "principal":
        return principal_cases()
    raise ValueError(f"unknown suite {suite!r}; expected 'pilot' or 'principal'")


def ensure_cached(cases: Iterable[TraceCase], workers: int = 2) -> None:
    missing = [c for c in cases if not trace_path(*c).exists()]
    if not missing:
        return
    if workers <= 1:
        for c in missing:
            load_trace(*c)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        list(pool.map(_load_case, missing, chunksize=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="principal", choices=("pilot", "principal"))
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    cases = cases_for_suite(args.suite)
    if args.workers <= 1:
        results = [_load_case(c) for c in cases]
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(_load_case, cases, chunksize=1))
    aborted = sum(did_hit_cutoff(case[0], diagram, events) for case, (diagram, events) in zip(cases, results))
    print(f"{len(cases)} {args.suite} traces cached in {CACHE}, {aborted} hit the cutoff")


if __name__ == "__main__":
    main()
