"""Validate model_trace(..., mode="faithful") against exact Engine(..., mode="faithful") traces.

Reuses the 30 cached exact faithful traces in results/v2/traces/ strictly read-only
(never writes to results/v2/traces/), and generates any remaining exact traces in memory.

Run under .venv-qiskit/bin/python:

    .venv-qiskit/bin/python experiments/validate_trace_model_faithful.py
"""
from __future__ import annotations

import argparse
import math
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "experiments"))

from schur.cost import count  # noqa: E402
from schur.protocol import generate_trace  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.router_dynamic import LeaveInPlace  # noqa: E402
from schur.router_lightsabre import LightSabreOnline  # noqa: E402
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.telemetry import RelabelTelemetry  # noqa: E402
from schur.trace_model import model_trace  # noqa: E402
from schur.types import SwapTest, TraceEvent  # noqa: E402
from traces_v2 import SPECTRA, did_hit_cutoff, trace_path  # noqa: E402

DEFAULT_SPECTRA = ("mixed", "uniform", "pure")
DEFAULT_NS = (4, 6, 8, 10)
DEFAULT_ROUTE_NS = (6, 8, 10)
DEFAULT_OUT = ROOT / "results" / "v3" / "trace_model_faithful_validation.md"

CRIT1_REL_TOL = 0.05
CRIT1_Z_TOL = 2.0
CRIT2_REL_TOL = 0.06
BOOTSTRAP_SEED = 12345


def post_skip_swap_tests(events: list[TraceEvent]) -> int:
    """Count SWAP tests executed after SkipDetermined removes repeated-pair tests.

    Matches SkipDetermined.known (and experiments/hillclimb_bench.py:determined_flags):
    a test of (i, j) is skipped iff the last test touching i and the last test touching j
    were both tests of {i, j}.
    """
    last: dict[int, frozenset[int]] = {}
    executed = 0
    for event in events:
        if not isinstance(event, SwapTest):
            continue
        pair = frozenset(event.pair)
        if not all(last.get(q) == pair for q in event.pair):
            executed += 1
        for q in event.pair:
            last[q] = pair
    return executed


def load_exact_readonly(n: int, eps: float, seed: int, spectrum: str):
    """Read cached exact faithful trace from results/v2/traces/ if present; never write there."""
    path = trace_path(n, eps, seed, spectrum)
    if path.exists():
        return pickle.loads(path.read_bytes()), True
    return generate_trace(n, eps, seed, SPECTRA[spectrum], mode="faithful"), False


def _route_one(n: int, events: list[TraceEvent]) -> dict[str, int]:
    expected_tests = post_skip_swap_tests(events)

    tel = RelabelTelemetry()
    lip_inner = LeaveInPlace(
        n,
        "cruz_murta_bell",
        "grid",
        relabel=True,
        moves=True,
        line_up=True,
        telemetry=tel,
    )
    lip_sched = replay(events, SkipDetermined(lip_inner))
    lip_cost = count(lip_sched)
    if lip_cost["swap_test_count"] != expected_tests:
        raise AssertionError(
            f"LeaveInPlace swap_test_count={lip_cost['swap_test_count']} != post_skip={expected_tests}"
        )

    ls_inner = LightSabreOnline(n, "grid", seed=0, trials=8)
    ls_sched = replay(events, SkipDetermined(ls_inner))
    ls_cost = count(ls_sched)
    if ls_cost["swap_test_count"] != expected_tests:
        raise AssertionError(
            f"LightSabreOnline swap_test_count={ls_cost['swap_test_count']} != post_skip={expected_tests}"
        )

    return {
        "swap_test_count": expected_tests,
        "lip_cnot_routing": int(lip_cost["cnot_routing"]),
        "lip_cnot_total": int(lip_cost["cnot_total"]),
        "lip_relabel_accepted": int(sum(tel.relabel_accepted.values())),
        "ls_cnot_routing": int(ls_cost["cnot_routing"]),
        "ls_cnot_total": int(ls_cost["cnot_total"]),
    }


def _eval_case(args: tuple[int, float, int, str, bool]) -> dict:
    n, eps, seed, spectrum, do_route = args

    (exact_diag, exact_events), cached = load_exact_readonly(n, eps, seed, spectrum)
    model_diag, model_events = model_trace(n, eps, seed, SPECTRA[spectrum], mode="faithful")

    out = {
        "n": n,
        "eps": eps,
        "seed": seed,
        "spectrum": spectrum,
        "cached": int(cached),
        "exact_swap_tests": post_skip_swap_tests(exact_events),
        "model_swap_tests": post_skip_swap_tests(model_events),
        "exact_raw_tests": sum(1 for e in exact_events if isinstance(e, SwapTest)),
        "model_raw_tests": sum(1 for e in model_events if isinstance(e, SwapTest)),
        "exact_cutoff": int(did_hit_cutoff(n, exact_diag, exact_events)),
        "model_cutoff": int(did_hit_cutoff(n, model_diag, model_events)),
    }

    if do_route:
        out["exact_route"] = _route_one(n, exact_events)
        out["model_route"] = _route_one(n, model_events)
    return out


def bootstrap_mean_ci(
    values: np.ndarray, n_boot: int, rng: np.random.Generator
) -> tuple[float, float]:
    """Percentile 95% bootstrap CI for the sample mean."""
    n = values.size
    if n == 0:
        return (float("nan"), float("nan"))
    if n == 1:
        v = float(values[0])
        return (v, v)
    idx = rng.integers(0, n, size=(n_boot, n))
    means = values[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def parse_int_list(raw: str) -> tuple[int, ...]:
    return tuple(int(x.strip()) for x in raw.split(",") if x.strip())


def parse_str_list(raw: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in raw.split(",") if x.strip())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n-traces", type=int, default=100)
    ap.add_argument("--n-route", type=int, default=20)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--eps", type=float, default=0.1)
    ap.add_argument("--bootstrap", type=int, default=10000)
    ap.add_argument("--spectra", type=str, default=",".join(DEFAULT_SPECTRA))
    ap.add_argument("--ns", type=str, default=",".join(str(x) for x in DEFAULT_NS))
    ap.add_argument("--route-ns", type=str, default=",".join(str(x) for x in DEFAULT_ROUTE_NS))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--strict", action="store_true", help="Exit nonzero on OVERALL: FAIL.")
    args = ap.parse_args()

    spectra = parse_str_list(args.spectra)
    ns = parse_int_list(args.ns)
    route_ns = set(parse_int_list(args.route_ns))

    for s in spectra:
        if s not in SPECTRA:
            raise SystemExit(f"unknown spectrum {s!r}; expected one of {tuple(SPECTRA)}")

    tasks: list[tuple[int, float, int, str, bool]] = []
    for spectrum in spectra:
        for n in ns:
            for seed in range(args.n_traces):
                do_route = (spectrum == "mixed") and (n in route_ns) and (seed < args.n_route)
                tasks.append((n, args.eps, seed, spectrum, do_route))

    t0 = time.perf_counter()
    if args.workers <= 1:
        rows = [_eval_case(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            rows = list(pool.map(_eval_case, tasks, chunksize=4))
    elapsed = time.perf_counter() - t0

    by_slice: dict[tuple[str, int], list[dict]] = {}
    for r in rows:
        by_slice.setdefault((r["spectrum"], r["n"]), []).append(r)

    cached_count = sum(r["cached"] for r in rows)
    total_exact_cutoffs = sum(r["exact_cutoff"] for r in rows)
    total_model_cutoffs = sum(r["model_cutoff"] for r in rows)

    crit1_rows: list[dict] = []
    for spectrum in spectra:
        for n in ns:
            srows = by_slice[(spectrum, n)]
            exact_vals = np.array([r["exact_swap_tests"] for r in srows], dtype=float)
            model_vals = np.array([r["model_swap_tests"] for r in srows], dtype=float)
            N = len(srows)
            ddof = 1 if N > 1 else 0
            mean_e = float(exact_vals.mean())
            mean_m = float(model_vals.mean())
            var_e = float(exact_vals.var(ddof=ddof))
            var_m = float(model_vals.var(ddof=ddof))
            diff = mean_m - mean_e
            rel_err = abs(diff) / max(mean_e, 1e-12)
            combined_se = math.sqrt(var_e / N + var_m / N)
            z = abs(diff) / combined_se if combined_se > 0 else (0.0 if diff == 0 else float("inf"))
            passed = (rel_err <= CRIT1_REL_TOL) or (abs(diff) <= CRIT1_Z_TOL * combined_se)
            crit1_rows.append({
                "spectrum": spectrum,
                "n": n,
                "N": N,
                "mean_exact": mean_e,
                "mean_model": mean_m,
                "diff": diff,
                "rel_err": rel_err,
                "combined_se": combined_se,
                "z": z,
                "exact_cutoffs": sum(r["exact_cutoff"] for r in srows),
                "model_cutoffs": sum(r["model_cutoff"] for r in srows),
                "passed": passed,
            })

    boot_rng = np.random.default_rng(BOOTSTRAP_SEED)
    route_specs = (
        ("LeaveInPlace", "cnot_routing", "lip_cnot_routing"),
        ("LeaveInPlace", "relabel_accepted", "lip_relabel_accepted"),
        ("LightSabreOnline", "cnot_routing", "ls_cnot_routing"),
    )
    crit2_rows: list[dict] = []
    info_rows: list[dict] = []
    for n in sorted(route_ns):
        if ("mixed", n) not in by_slice:
            continue
        rrows = [r for r in by_slice[("mixed", n)] if "exact_route" in r]
        if not rrows:
            continue
        for router_name, metric_name, key in route_specs:
            exact_vals = np.array([r["exact_route"][key] for r in rrows], dtype=float)
            model_vals = np.array([r["model_route"][key] for r in rrows], dtype=float)
            mean_e = float(exact_vals.mean())
            mean_m = float(model_vals.mean())
            lo_e, hi_e = bootstrap_mean_ci(exact_vals, args.bootstrap, boot_rng)
            lo_m, hi_m = bootstrap_mean_ci(model_vals, args.bootstrap, boot_rng)
            rel_err = abs(mean_m - mean_e) / max(mean_e, 1e-12)
            overlap = (lo_m <= hi_e) and (lo_e <= hi_m)
            passed = (rel_err <= CRIT2_REL_TOL) or overlap
            crit2_rows.append({
                "n": n,
                "N": len(rrows),
                "router": router_name,
                "metric": metric_name,
                "mean_exact": mean_e,
                "lo_e": lo_e,
                "hi_e": hi_e,
                "mean_model": mean_m,
                "lo_m": lo_m,
                "hi_m": hi_m,
                "rel_err": rel_err,
                "overlap": overlap,
                "exact_cutoffs": sum(r["exact_cutoff"] for r in rrows),
                "model_cutoffs": sum(r["model_cutoff"] for r in rrows),
                "passed": passed,
            })

        info_rows.append({
            "n": n,
            "N": len(rrows),
            "exact_swap": float(np.mean([r["exact_route"]["swap_test_count"] for r in rrows])),
            "model_swap": float(np.mean([r["model_route"]["swap_test_count"] for r in rrows])),
            "exact_lip_total": float(np.mean([r["exact_route"]["lip_cnot_total"] for r in rrows])),
            "model_lip_total": float(np.mean([r["model_route"]["lip_cnot_total"] for r in rrows])),
            "exact_ls_total": float(np.mean([r["exact_route"]["ls_cnot_total"] for r in rrows])),
            "model_ls_total": float(np.mean([r["model_route"]["ls_cnot_total"] for r in rrows])),
        })

    crit1_pass = all(r["passed"] for r in crit1_rows)
    crit2_pass = all(r["passed"] for r in crit2_rows)
    overall_pass = crit1_pass and crit2_pass
    verdict = "PASS" if overall_pass else "FAIL"

    lines = [
        "# Faithful-Mode Trace Model Validation",
        "",
        "Compares `schur.trace_model.model_trace(..., mode=\"faithful\")` against exact",
        "`schur.protocol.generate_trace(..., mode=\"faithful\")` (reusing cached traces from",
        "`results/v2/traces/` strictly read-only).",
        "",
        "## Setup",
        "",
        f"- `eps`: `{args.eps}`",
        f"- `spectra`: `{', '.join(spectra)}`",
        f"- `ns` (Criterion 1): `{', '.join(str(n) for n in ns)}`",
        f"- `n_traces` per `(spectrum, n)` slice: `{args.n_traces}` ({len(rows)} exact + {len(rows)} model traces total)",
        f"- Cached exact traces reused (read-only): `{cached_count}` / `{len(rows)}`",
        f"- `route_ns` (Criterion 2, `mixed`, `eps={args.eps}`): `{', '.join(str(n) for n in sorted(route_ns))}`, `n_route={args.n_route}`",
        f"- Bootstrap resamples: `{args.bootstrap}` (seed `{BOOTSTRAP_SEED}`, percentile 95% CI)",
        "- RNG stream independence: exact uses `default_rng(seed)` (`[seed, 0]`); model uses `default_rng([seed, 2])` and `default_rng([seed, 1])`.",
        f"- Total cutoff hits: exact = `{total_exact_cutoffs}`, model = `{total_model_cutoffs}`",
        f"- Wall time: `{elapsed:.2f}s` (`workers={args.workers}`)",
        "",
        "## Criterion 1: Post-`SkipDetermined` `swap_test_count`",
        "",
        f"Pass rule per slice: `rel_err <= {CRIT1_REL_TOL:.2f}` OR `|mean_model - mean_exact| <= {CRIT1_Z_TOL:.1f} * combined_se`.",
        "",
        "| spectrum | n | N | mean_exact | mean_model | diff | rel_err | combined_se | z | cutoffs (E/M) | status |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |",
    ]
    for r in crit1_rows:
        z_str = f"{r['z']:.2f}" if math.isfinite(r["z"]) else "inf"
        status = "PASS" if r["passed"] else "FAIL"
        lines.append(
            f"| {r['spectrum']} | {r['n']} | {r['N']} | {r['mean_exact']:.2f} | {r['mean_model']:.2f} | "
            f"{r['diff']:+.2f} | {r['rel_err']*100:.2f}% | {r['combined_se']:.2f} | {z_str} | "
            f"{r['exact_cutoffs']}/{r['model_cutoffs']} | {status} |"
        )

    lines.extend([
        "",
        f"Criterion 1 summary: **{sum(r['passed'] for r in crit1_rows)}/{len(crit1_rows)} slices PASS** (`{'PASS' if crit1_pass else 'FAIL'}`)",
        "",
        "## Criterion 2: Downstream Routing (`mixed`, `eps=" + str(args.eps) + "`)",
        "",
        "Routers:",
        "- `SkipDetermined(LeaveInPlace(n, \"cruz_murta_bell\", \"grid\", relabel=True, moves=True, line_up=True, telemetry=tel))`",
        "- `SkipDetermined(LightSabreOnline(n, \"grid\", seed=0, trials=8))`",
        "",
        f"Pass rule per metric: `rel_err <= {CRIT2_REL_TOL:.2f}` OR 95% bootstrap CIs overlap (`lo_m <= hi_e and lo_e <= hi_m`).",
        "",
        "| n | N | router | metric | mean_exact | exact 95% CI | mean_model | model 95% CI | rel_err | CI overlap | cutoffs (E/M) | status |",
        "| ---: | ---: | --- | --- | ---: | --- | ---: | --- | ---: | :---: | :---: | :---: |",
    ])
    for r in crit2_rows:
        status = "PASS" if r["passed"] else "FAIL"
        overlap_str = "yes" if r["overlap"] else "no"
        lines.append(
            f"| {r['n']} | {r['N']} | {r['router']} | {r['metric']} | {r['mean_exact']:.2f} | "
            f"[{r['lo_e']:.2f}, {r['hi_e']:.2f}] | {r['mean_model']:.2f} | "
            f"[{r['lo_m']:.2f}, {r['hi_m']:.2f}] | {r['rel_err']*100:.2f}% | {overlap_str} | "
            f"{r['exact_cutoffs']}/{r['model_cutoffs']} | {status} |"
        )

    lines.extend([
        "",
        f"Criterion 2 summary: **{sum(r['passed'] for r in crit2_rows)}/{len(crit2_rows)} metrics PASS** (`{'PASS' if crit2_pass else 'FAIL'}`)",
        "",
        "## Informational Routing Totals (not gated)",
        "",
        "| n | N | swap_tests (E/M) | LeaveInPlace cnot_total (E/M) | LightSabreOnline cnot_total (E/M) |",
        "| ---: | ---: | :---: | :---: | :---: |",
    ])
    for r in info_rows:
        lines.append(
            f"| {r['n']} | {r['N']} | {r['exact_swap']:.2f} / {r['model_swap']:.2f} | "
            f"{r['exact_lip_total']:.2f} / {r['model_lip_total']:.2f} | "
            f"{r['exact_ls_total']:.2f} / {r['model_ls_total']:.2f} |"
        )

    lines.extend([
        "",
        f"OVERALL: {verdict}",
        "",
    ])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines))
    print(f"Wrote {args.out} ({elapsed:.2f}s, exact_cutoffs={total_exact_cutoffs}, model_cutoffs={total_model_cutoffs})")
    print(f"Criterion 1: {sum(r['passed'] for r in crit1_rows)}/{len(crit1_rows)} PASS")
    print(f"Criterion 2: {sum(r['passed'] for r in crit2_rows)}/{len(crit2_rows)} PASS")
    print(f"OVERALL: {verdict}")

    if args.strict and not overall_pass:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
