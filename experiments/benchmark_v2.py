"""Controlled v2 ablation benchmark comparing LightSABRE and our dynamic routers."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402
from schur.cost import count  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.router_dynamic import LeaveInPlace  # noqa: E402
from schur.router_lightsabre import (  # noqa: E402
    LightSabreOnline,
    route_lightsabre_offline,
    validate_lightsabre_schedule,
)
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.router_teleport import Teleported  # noqa: E402
from schur.swap_test import TEMPLATES  # noqa: E402
from schur.types import SwapTest  # noqa: E402
from schur.validator import validate  # noqa: E402
from traces_v2 import NS, SPECTRA, TraceCase, cases_for_suite, did_hit_cutoff, ensure_cached, load_trace  # noqa: E402

RESULTS_V2 = ROOT / "results" / "v2"
MANIFEST_PATH = ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text())

T_GATES = frozenset({"t", "tdg", "ry_pi4", "ry_mpi4"})
ALPHAS = (0, 1, 5, 10)
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 12_345

CSV_COLUMNS = (
    "suite",
    "variant",
    "role",
    "template",
    "layout",
    "n",
    "eps",
    "seed",
    "spectrum",
    "cutoff",
    "tests_requested",
    "tests_determined",
    "swap_test_count",
    "cnot_total",
    "cnot_encoding",
    "cnot_routing",
    "routing_per_test",
    "cnot_depth",
    "total_depth",
    "t_count",
    "measurement_count",
    "reset_count",
    "feedforward_gate_count",
    "weighted_alpha_0",
    "weighted_alpha_1",
    "weighted_alpha_5",
    "weighted_alpha_10",
    "qubit_count",
    "validator_errors",
    "first_validator_error",
    "error",
)


@dataclass(frozen=True)
class VariantSpec:
    name: str
    role: str
    template: str
    validator: str
    is_offline: bool
    build: Callable


def _build_ls_online_cm(n: int, layout: str):
    return SkipDetermined(LightSabreOnline(n, layout=layout, seed=0))


def _build_ours_cm_norelabel(n: int, layout: str):
    return SkipDetermined(LeaveInPlace(n, "cruz_murta_bell", layout, relabel=False, moves=True, line_up=True))


def _build_ours_cm_relabel(n: int, layout: str):
    return SkipDetermined(LeaveInPlace(n, "cruz_murta_bell", layout, relabel=True, moves=True, line_up=True))


def _build_ours_mbu_norelabel(n: int, layout: str):
    return SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=False, moves=True, line_up=True))


def _build_ours_mbu_relabel(n: int, layout: str):
    return SkipDetermined(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True))


def _build_ours_mbu_teleport(n: int, layout: str):
    return SkipDetermined(
        Teleported(LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=True, moves=True, line_up=True))
    )


def _build_ls_offline_cm(expected, n: int, layout: str):
    return route_lightsabre_offline(expected, n, layout=layout, seed=0)


VARIANTS: tuple[VariantSpec, ...] = (
    VariantSpec("ls_online_cm", "online", "cruz_murta_bell", "lightsabre", False, _build_ls_online_cm),
    VariantSpec("ours_cm_norelabel", "online", "cruz_murta_bell", "manifest", False, _build_ours_cm_norelabel),
    VariantSpec("ours_cm_relabel", "online", "cruz_murta_bell", "manifest", False, _build_ours_cm_relabel),
    VariantSpec("ours_mbu_norelabel", "online", "parity_mbu_aligned", "manifest", False, _build_ours_mbu_norelabel),
    VariantSpec("ours_mbu_relabel", "online", "parity_mbu_aligned", "manifest", False, _build_ours_mbu_relabel),
    VariantSpec("ours_mbu_teleport", "online", "parity_mbu_aligned", "manifest", False, _build_ours_mbu_teleport),
    VariantSpec("ls_offline_cm", "offline_oracle", "cruz_murta_bell", "lightsabre", True, _build_ls_offline_cm),
)
VARIANT_MAP = {v.name: v for v in VARIANTS}
ONLINE_VARIANTS = tuple(v.name for v in VARIANTS if not v.is_offline)
OFFLINE_VARIANTS = tuple(v.name for v in VARIANTS if v.is_offline)

T_PER_TEST = {
    name: sum(g.name in T_GATES for layer in TEMPLATES[name].layers for g in layer)
    for name in ("cruz_murta_bell", "parity_mbu_aligned")
}


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _run_job(job: tuple[str, str, TraceCase]) -> tuple[dict[str, object], float]:
    suite, variant_name, (n, eps, seed, spectrum) = job
    spec = VARIANT_MAP[variant_name]
    layout = "grid"
    diagram, events = load_trace(n, eps, seed, spectrum)
    tests = [e.pair for e in events if isinstance(e, SwapTest)]
    flags = determined_flags(events)
    expected = [pair for pair, skip in zip(tests, flags) if not skip]

    row: dict[str, object] = {col: "" for col in CSV_COLUMNS}
    row.update(
        suite=suite,
        variant=spec.name,
        role=spec.role,
        template=spec.template,
        layout=layout,
        n=n,
        eps=eps,
        seed=seed,
        spectrum=spectrum,
        cutoff=did_hit_cutoff(n, diagram, events),
        tests_requested=len(tests),
        tests_determined=sum(flags),
        validator_errors=0,
        first_validator_error="",
        error="",
    )

    t0 = time.perf_counter()
    try:
        if spec.is_offline:
            schedule = spec.build(expected, n, layout)
        else:
            schedule = replay(events, spec.build(n, layout))
        metrics = count(schedule)
        if spec.validator == "lightsabre":
            val_errors = validate_lightsabre_schedule(schedule, expected)
        else:
            val_errors = validate(schedule, expected, MANIFEST).errors
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
        return row, time.perf_counter() - t0

    elapsed = time.perf_counter() - t0
    executed = metrics["swap_test_count"]
    routing = metrics["cnot_routing"]
    extras = metrics["measurement_count"] + metrics["reset_count"] + metrics["feedforward_gate_count"]

    row.update(
        swap_test_count=executed,
        cnot_total=metrics["cnot_total"],
        cnot_encoding=metrics["cnot_encoding"],
        cnot_routing=routing,
        routing_per_test=routing / executed if executed > 0 else 0.0,
        cnot_depth=metrics["cnot_depth"],
        total_depth=metrics["total_depth"],
        t_count=executed * T_PER_TEST[spec.template],
        measurement_count=metrics["measurement_count"],
        reset_count=metrics["reset_count"],
        feedforward_gate_count=metrics["feedforward_gate_count"],
        qubit_count=metrics["qubit_count"],
        validator_errors=len(val_errors),
        first_validator_error=val_errors[0] if val_errors else "",
    )
    for alpha in ALPHAS:
        row[f"weighted_alpha_{alpha}"] = metrics["cnot_total"] + alpha * extras
    return row, elapsed


def _bootstrap_ci(
    values: Sequence[float],
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[float, float, float]:
    arr = np.asarray(values, dtype=float)
    if len(arr) == 0:
        return math.nan, math.nan, math.nan
    mean_val = float(np.mean(arr))
    if len(arr) == 1:
        return mean_val, mean_val, mean_val
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_resamples, len(arr)))
    boot_means = arr[idx].mean(axis=1)
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return mean_val, float(lo), float(hi)


def _mean_or_nan(rows: list[dict[str, object]], key: str) -> float:
    if not rows:
        return math.nan
    return statistics.fmean(float(r[key]) for r in rows)


def _fmt(val: float, digits: int = 1) -> str:
    if math.isnan(val):
        return "nan"
    return f"{val:,.{digits}f}"


def _variant_summary_row(name: str, rows: list[dict[str, object]]) -> str:
    spec = VARIANT_MAP[name]
    good = [r for r in rows if not r["error"]]
    failures = sum(1 for r in rows if r["error"] or int(r["validator_errors"] or 0) > 0)
    tests = _mean_or_nan(good, "swap_test_count")
    routing = _mean_or_nan(good, "cnot_routing")
    r_per_test = routing / tests if tests and not math.isnan(tests) and tests > 0 else math.nan
    return (
        f"| `{name}` | `{spec.template}` | {len(rows)} | {failures} | "
        f"{_fmt(tests)} | {_fmt(_mean_or_nan(good, 'cnot_total'))} | "
        f"{_fmt(_mean_or_nan(good, 'cnot_encoding'))} | {_fmt(routing)} | {_fmt(r_per_test, 2)} | "
        f"{_fmt(_mean_or_nan(good, 'cnot_depth'))} | {_fmt(_mean_or_nan(good, 'total_depth'))} | "
        f"{_fmt(_mean_or_nan(good, 't_count'))} | {_fmt(_mean_or_nan(good, 'measurement_count'))} | "
        f"{_fmt(_mean_or_nan(good, 'reset_count'))} | {_fmt(_mean_or_nan(good, 'feedforward_gate_count'))} | "
        f"{_fmt(_mean_or_nan(good, 'weighted_alpha_0'))} | {_fmt(_mean_or_nan(good, 'weighted_alpha_1'))} | "
        f"{_fmt(_mean_or_nan(good, 'weighted_alpha_5'))} | {_fmt(_mean_or_nan(good, 'weighted_alpha_10'))} |"
    )


def _paired_stats(
    by_variant: dict[str, dict[int, dict[str, object]]],
    lhs: str,
    rhs: str,
    metric: str = "cnot_total",
) -> dict[str, object]:
    lhs_rows = by_variant.get(lhs, {})
    rhs_rows = by_variant.get(rhs, {})
    shared_seeds = sorted(set(lhs_rows) & set(rhs_rows))
    deltas = []
    lhs_vals = []
    rhs_vals = []
    for seed in shared_seeds:
        rl, rr = lhs_rows[seed], rhs_rows[seed]
        if rl["error"] or rr["error"]:
            continue
        vl = float(rl[metric])
        vr = float(rr[metric])
        lhs_vals.append(vl)
        rhs_vals.append(vr)
        deltas.append(vl - vr)
    mean_d, lo, hi = _bootstrap_ci(deltas)
    wins = sum(d > 0 for d in deltas)
    ties = sum(d == 0 for d in deltas)
    losses = sum(d < 0 for d in deltas)
    n_pairs = len(deltas)
    win_rate = wins / n_pairs if n_pairs > 0 else math.nan
    rel = (statistics.fmean(rhs_vals) / statistics.fmean(lhs_vals) - 1.0) if lhs_vals and statistics.fmean(lhs_vals) > 0 else math.nan
    return {
        "pairs": n_pairs,
        "mean_delta": mean_d,
        "ci_low": lo,
        "ci_high": hi,
        "rel_change": rel,
        "wins": wins,
        "ties": ties,
        "losses": losses,
        "win_rate": win_rate,
    }


def _slice_sort_key(key: tuple[str, float, int]) -> tuple[int, int, int]:
    spectrum, eps, n = key
    spectrum_order = list(SPECTRA).index(spectrum)
    eps_order = 0 if eps == 0.1 else 1
    return (eps_order, spectrum_order, n)


def render_summary(
    suite: str,
    rows: list[dict[str, object]],
    elapsed: float,
    variant_cpu_seconds: dict[str, float],
    n_cpu_seconds: dict[int, float],
) -> str:
    total_errors = sum(1 for r in rows if r["error"])
    total_val_errors = sum(1 for r in rows if not r["error"] and int(r["validator_errors"] or 0) > 0)
    slices: dict[tuple[str, float, int], list[dict[str, object]]] = {}
    for r in rows:
        slices.setdefault((str(r["spectrum"]), float(r["eps"]), int(r["n"])), []).append(r)

    lines = [
        f"# Benchmark v2 Summary ({suite})",
        "",
        f"- Wall-clock runtime: {elapsed:.2f}s",
        f"- Total jobs: {len(rows)}",
        f"- Router exceptions: {total_errors}",
        f"- Validator failures: {total_val_errors}",
        f"- Bootstrap CI: {BOOTSTRAP_RESAMPLES:,} resamples over independent traces, RNG seed {BOOTSTRAP_SEED} (95% percentile CI)",
        "- Grouping rule: every `(spectrum, eps, n)` slice is reported separately; `n in {4, 6, 8, 10}` is never pooled.",
        "- Diagnostic separation: `ls_offline_cm` (non-causal full-trace lookahead) is isolated in its own section per slice.",
        "",
        "## Runtime Breakdown (sum of per-job durations across workers)",
        "",
        "| Variant | Sum job seconds |",
        "|---|---:|",
        *(f"| `{v.name}` | {variant_cpu_seconds.get(v.name, 0.0):.2f} |" for v in VARIANTS),
        "",
        "| n | Sum job seconds |",
        "|---:|---:|",
        *(f"| {n} | {n_cpu_seconds.get(n, 0.0):.2f} |" for n in NS if n in n_cpu_seconds),
        "",
        "## Slice Results",
        "",
    ]

    metrics_head = (
        "| variant | template | runs | failures | tests | cnot_total | cnot_encoding | "
        "cnot_routing | r(n)=R(n)/N(n) | cnot_depth | total_depth | t_count | measurements | "
        "resets | conditioned | alpha=0 | alpha=1 | alpha=5 | alpha=10 |"
    )
    metrics_sep = "|" + "---|" * (metrics_head.count("|") - 1)

    for slice_key in sorted(slices, key=_slice_sort_key):
        spectrum, eps, n = slice_key
        s_rows = slices[slice_key]
        by_variant_list: dict[str, list[dict[str, object]]] = {}
        by_variant_seed: dict[str, dict[int, dict[str, object]]] = {}
        for r in s_rows:
            v = str(r["variant"])
            by_variant_list.setdefault(v, []).append(r)
            by_variant_seed.setdefault(v, {})[int(r["seed"])] = r

        ref_rows = by_variant_list[ONLINE_VARIANTS[0]]
        ref_good = [r for r in ref_rows if not r["error"]]
        cutoff_cnt = sum(1 for r in ref_rows if r["cutoff"])
        mean_req = _mean_or_nan(ref_rows, "tests_requested")
        mean_exec = _mean_or_nan(ref_good, "swap_test_count")
        qubits = int(ref_good[0]["qubit_count"]) if ref_good else 0

        lines.extend([
            f"### spectrum={spectrum}, eps={eps}, n={n}",
            "",
            f"Traces: {len(ref_rows)}, cutoffs: {cutoff_cnt}, mean tests requested: {_fmt(mean_req)}, "
            f"mean tests executed N(n): {_fmt(mean_exec)}, grid qubits: {qubits}.",
            "",
            "#### Online Routers",
            "",
            metrics_head,
            metrics_sep,
            *(_variant_summary_row(v, by_variant_list[v]) for v in ONLINE_VARIANTS),
            "",
            "#### Paired Comparison vs `ls_online_cm` (`Delta_i = C_{ls_online_cm, i} - C_{ours, i}` on `cnot_total`)",
            "",
            "| variant | pairs | mean_delta | ci_95_low | ci_95_high | rel_change | wins | ties | losses | win_rate |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])

        for v in ONLINE_VARIANTS[1:]:
            st = _paired_stats(by_variant_seed, "ls_online_cm", v, "cnot_total")
            rel_s = f"{100.0 * st['rel_change']:+.1f}%" if not math.isnan(st["rel_change"]) else "nan"
            wr_s = f"{100.0 * st['win_rate']:.1f}%" if not math.isnan(st["win_rate"]) else "nan"
            lines.append(
                f"| `{v}` | {st['pairs']} | {_fmt(st['mean_delta'])} | {_fmt(st['ci_low'])} | "
                f"{_fmt(st['ci_high'])} | {rel_s} | {st['wins']} | {st['ties']} | {st['losses']} | {wr_s} |"
            )

        lines.extend([
            "",
            "#### Paired Relabeling Gain and Teleport Trade-Off",
            "",
            "| contrast (`lhs - rhs`) | metric | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])

        contrasts = [
            ("ours_cm_norelabel", "ours_cm_relabel", "cnot_total"),
            ("ours_mbu_norelabel", "ours_mbu_relabel", "cnot_total"),
            ("ours_mbu_relabel", "ours_mbu_teleport", "cnot_total"),
            ("ours_mbu_relabel", "ours_mbu_teleport", "weighted_alpha_1"),
            ("ours_mbu_relabel", "ours_mbu_teleport", "weighted_alpha_5"),
            ("ours_mbu_relabel", "ours_mbu_teleport", "weighted_alpha_10"),
        ]
        for lhs, rhs, metric in contrasts:
            st = _paired_stats(by_variant_seed, lhs, rhs, metric)
            wr_s = f"{100.0 * st['win_rate']:.1f}%" if not math.isnan(st["win_rate"]) else "nan"
            lines.append(
                f"| `{lhs} - {rhs}` | `{metric}` | {st['pairs']} | {_fmt(st['mean_delta'])} | "
                f"{_fmt(st['ci_low'])} | {_fmt(st['ci_high'])} | {st['wins']} | {st['ties']} | {st['losses']} | {wr_s} |"
            )

        lines.extend([
            "",
            "#### Offline Oracle Diagnostic (non-causal full-trace lookahead — not an online router)",
            "",
            metrics_head,
            metrics_sep,
            *(_variant_summary_row(v, by_variant_list[v]) for v in OFFLINE_VARIANTS),
            "",
            "| diagnostic contrast (`lhs - rhs`) | pairs | mean_delta | ci_95_low | ci_95_high | wins | ties | losses | win_rate |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ])
        for lhs, rhs in (("ls_online_cm", "ls_offline_cm"), ("ls_offline_cm", "ours_cm_relabel")):
            st = _paired_stats(by_variant_seed, lhs, rhs, "cnot_total")
            wr_s = f"{100.0 * st['win_rate']:.1f}%" if not math.isnan(st["win_rate"]) else "nan"
            lines.append(
                f"| `{lhs} - {rhs}` | {st['pairs']} | {_fmt(st['mean_delta'])} | {_fmt(st['ci_low'])} | "
                f"{_fmt(st['ci_high'])} | {st['wins']} | {st['ties']} | {st['losses']} | {wr_s} |"
            )
        lines.append("")

    return "\n".join(lines)


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true", help="run the 40-trace pilot suite")
    ap.add_argument("--suite", choices=("pilot", "principal"), default=None)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    if args.pilot and args.suite == "principal":
        ap.error("--pilot cannot be combined with --suite principal")
    suite = "pilot" if args.pilot else (args.suite or "principal")

    cases = cases_for_suite(suite)
    t_start = time.perf_counter()
    ensure_cached(cases, workers=args.workers)
    t_cache = time.perf_counter() - t_start

    jobs = [(suite, v.name, case) for v in VARIANTS for case in cases]
    t_bench_start = time.perf_counter()
    if args.workers <= 1:
        results = [_run_job(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(_run_job, jobs, chunksize=1))
    elapsed = time.perf_counter() - t_start
    bench_elapsed = time.perf_counter() - t_bench_start

    rows = [r for r, _ in results]
    variant_cpu: dict[str, float] = {}
    n_cpu: dict[int, float] = {}
    for row, dur in results:
        v = str(row["variant"])
        n = int(row["n"])
        variant_cpu[v] = variant_cpu.get(v, 0.0) + dur
        n_cpu[n] = n_cpu.get(n, 0.0) + dur

    variant_order = {v.name: idx for idx, v in enumerate(VARIANTS)}
    rows.sort(
        key=lambda r: (
            _slice_sort_key((str(r["spectrum"]), float(r["eps"]), int(r["n"]))),
            variant_order[str(r["variant"])],
            int(r["seed"]),
        )
    )

    csv_name = "pilot_ablation.csv" if suite == "pilot" else "ablation.csv"
    md_name = "pilot_summary.md" if suite == "pilot" else "ablation_summary.md"
    csv_path = RESULTS_V2 / csv_name
    md_path = RESULTS_V2 / md_name

    _write_csv(csv_path, rows)
    summary_md = render_summary(suite, rows, elapsed, variant_cpu, n_cpu)
    _atomic_write_text(md_path, summary_md)

    total_errors = sum(1 for r in rows if r["error"])
    total_validator_failures = sum(1 for r in rows if not r["error"] and int(r["validator_errors"] or 0) > 0)

    print(
        f"suite={suite} jobs={len(rows)} wall={elapsed:.2f}s (cache={t_cache:.2f}s, bench={bench_elapsed:.2f}s) "
        f"exceptions={total_errors} validator_failures={total_validator_failures}"
    )
    print(f"wrote {csv_path}")
    print(f"wrote {md_path}")
    print("variant_job_seconds:", {k: round(v, 2) for k, v in variant_cpu.items()})
    print("n_job_seconds:", {k: round(n_cpu[k], 2) for k in sorted(n_cpu)})

    if total_errors > 0 or total_validator_failures > 0:
        for r in rows:
            if r["error"] or int(r["validator_errors"] or 0) > 0:
                print(
                    f"FAILURE {r['variant']} spectrum={r['spectrum']} eps={r['eps']} n={r['n']} seed={r['seed']}: "
                    f"{r['error'] or r['first_validator_error']}"
                )
        sys.exit(1)


if __name__ == "__main__":
    main()
