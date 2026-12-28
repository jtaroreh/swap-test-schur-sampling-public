"""Frozen benchmark for the routing and encoding hillclimb.

One command emits the metric for one router variant:

    .venv/bin/python experiments/hillclimb_bench.py --variant baseline_static --suite primary

Primary metric (Track A): mean total CNOT count over the primary cases, which are the
2D grid, n in {6, 8, 10}, spectrum (0.6, 0.3, 0.1), eps = 0.1, 8 seeds each. Lower is
better. Guardrails: mean CNOT depth and qubit_count <= 4n. Track B reads mean CNOT depth
from the same run.

Every variant replays the same cached traces (experiments/traces.py), so the difference
between two variants is exact for these traces. Each schedule is checked by the
independent validator against the tests the protocol asked for. A variant that skips
tests whose outcome is already determined must skip exactly the tests that
`determined_flags` marks, which is computed here and not by the router.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from schur.cost import count  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.types import SwapTest  # noqa: E402
from schur.validator import validate  # noqa: E402
from traces import ALL_NS, PRIMARY_NS, load_trace, primary_cases, sweep_cases  # noqa: E402
from variants import VARIANTS  # noqa: E402

MANIFEST_PATH = ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text())
MIN_TEMPLATE_CNOTS = min(t["cnot_count"] for t in MANIFEST["templates"])
METRICS = (
    "cnot_total", "cnot_encoding", "cnot_routing", "cnot_depth", "serial_cnot_depth",
    "scheduling_gain", "total_depth", "oneq_count", "measurement_count", "feedforward_rounds",
    "ancilla_count", "qubit_count", "swap_test_count", "swap_macro_count",
    "tests_requested", "tests_determined",
)


def determined_flags(events) -> list[bool]:
    """For each SwapTest in order: True iff its outcome is already certain.

    A SWAP test is a projective measurement. If the last test that touched either qutrit
    of the pair was a test of this same pair, no operation has acted on the pair since, so
    repeating the test returns the same outcome with probability 1.
    """
    last: dict[int, frozenset] = {}
    flags = []
    for event in events:
        if not isinstance(event, SwapTest):
            continue
        pair = frozenset(event.pair)
        flags.append(all(last.get(q) == pair for q in event.pair))
        for q in event.pair:
            last[q] = pair
    return flags


def run_case(args):
    variant, layout, (n, eps, seed, spectrum), check = args
    spec = VARIANTS[variant]
    row = {"variant": variant, "layout": layout, "n": n, "eps": eps, "seed": seed, "spectrum": spectrum}
    diagram, events = load_trace(n, eps, seed, spectrum)
    tests = [e.pair for e in events if isinstance(e, SwapTest)]
    flags = determined_flags(events)
    expected = [p for p, skip in zip(tests, flags) if not (skip and spec.skips_determined)]
    row.update(cutoff=diagram is None, tests_requested=len(tests), tests_determined=sum(flags))
    try:
        schedule = replay(events, spec.factory(n, layout))
    except Exception as exc:  # a router crash is a benchmark error, counted and reported
        row.update(error=f"{type(exc).__name__}: {exc}")
        return row
    row.update(count(schedule))
    row["macros"] = len(schedule.macros)
    row["gates"] = sum(len(layer) for m in schedule.macros for layer in m.layers)
    row["over_budget"] = row["qubit_count"] > 4 * n
    if check:
        result = validate(schedule, expected, MANIFEST)
        row["validator_errors"] = len(result.errors)
        row["first_validator_error"] = result.errors[0] if result.errors else ""
        row["max_split_steps"] = result.max_split_steps
    return row


def mean(rows, key):
    return statistics.fmean(r[key] for r in rows)


def summarize(rows):
    good = [r for r in rows if "error" not in r]
    out = {
        "cases": len(rows),
        "router_exceptions": len(rows) - len(good),
        "validator_failures": sum(r.get("validator_errors", 0) > 0 for r in good),
        "validated_cases": sum("validator_errors" in r for r in good),
        "cutoff_traces": sum(r["cutoff"] for r in rows),
        "over_qubit_budget": sum(r["over_budget"] for r in good),
    }
    if good:
        out.update({f"mean_{k}": mean(good, k) for k in METRICS})
        out["work_macros"] = sum(r["macros"] for r in good)
        out["work_gates"] = sum(r["gates"] for r in good)
        out["work_swap_tests_executed"] = sum(r["swap_test_count"] for r in good)
        out["work_swap_tests_requested"] = sum(r["tests_requested"] for r in good)
        out["floor_requested"] = MIN_TEMPLATE_CNOTS * mean(good, "tests_requested")
        out["floor_executed"] = MIN_TEMPLATE_CNOTS * mean(good, "swap_test_count")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=sorted(VARIANTS))
    ap.add_argument("--suite", default="primary", choices=("primary", "sweep", "all"))
    ap.add_argument("--no-validate", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", help="write the JSON summary and a per-case CSV next to it")
    a = ap.parse_args()

    jobs = []
    if a.suite in ("primary", "all"):
        jobs += [(a.variant, "grid", case, not a.no_validate) for case in primary_cases()]
    if a.suite in ("sweep", "all"):
        jobs += [(a.variant, layout, case, not a.no_validate) for layout in ("grid", "line") for case in sweep_cases()]
    jobs = list(dict.fromkeys(jobs))
    started = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        rows = list(pool.map(run_case, jobs, chunksize=1))
    elapsed = time.time() - started

    primary_keys = {("grid", case) for case in primary_cases()}
    def key(r):
        return (r["layout"], (r["n"], r["eps"], r["seed"], r["spectrum"]))

    primary = [r for r in rows if key(r) in primary_keys]
    report = {"variant": a.variant, "suite": a.suite, "min_template_cnots": MIN_TEMPLATE_CNOTS, "seconds": round(elapsed, 1)}
    if primary:
        report["primary"] = summarize(primary)
        report["primary_by_n"] = {str(n): summarize([r for r in primary if r["n"] == n]) for n in PRIMARY_NS}
    if a.suite in ("sweep", "all"):
        sweep_keys = {(layout, case) for layout in ("grid", "line") for case in sweep_cases()}
        sweep = [r for r in rows if key(r) in sweep_keys]
        groups = {}
        for r in sweep:
            groups.setdefault((r["layout"], r["spectrum"], r["eps"], r["n"]), []).append(r)
        report["sweep"] = [
            {"layout": lay, "spectrum": sp, "eps": eps, "n": n, **summarize(rs)}
            for (lay, sp, eps, n), rs in sorted(groups.items())
        ]
        report["sweep_total"] = summarize(sweep)

    errors = [r for r in rows if "error" in r or r.get("validator_errors", 0)]
    print(f"variant {a.variant}  suite {a.suite}  cases {len(rows)}  seconds {elapsed:.1f}")
    for name in ("primary", "sweep_total"):
        if name not in report:
            continue
        s = report[name]
        print(f"[{name}] work: {s['cases']} traces, {s.get('work_swap_tests_requested', 0)} tests requested, "
              f"{s.get('work_swap_tests_executed', 0)} executed, {s.get('work_macros', 0)} macros, {s.get('work_gates', 0)} gates")
        print(f"[{name}] errors: {s['router_exceptions']} router exceptions, {s['validator_failures']} validator failures "
              f"({s['validated_cases']} validated), {s['cutoff_traces']} cutoff traces, {s['over_qubit_budget']} over 4n qubits")
        if "mean_cnot_total" in s:
            print(f"[{name}] mean CNOTs {s['mean_cnot_total']:.1f} = encoding {s['mean_cnot_encoding']:.1f} + routing {s['mean_cnot_routing']:.1f}"
                  f"  ({100 * s['mean_cnot_routing'] / s['mean_cnot_total']:.1f}% routing)")
            print(f"[{name}] mean CNOT depth {s['mean_cnot_depth']:.1f}  (serial {s['mean_serial_cnot_depth']:.1f}, scheduling gain {s['mean_scheduling_gain']:.1f})")
            print(f"[{name}] floor {MIN_TEMPLATE_CNOTS} CNOTs x tests: requested {s['floor_requested']:.1f}, executed {s['floor_executed']:.1f}")
            print(f"[{name}] secondary: 1Q {s['mean_oneq_count']:.1f}, measurements {s['mean_measurement_count']:.1f}, "
                  f"feedforward rounds {s['mean_feedforward_rounds']:.1f}, ancillas {s['mean_ancilla_count']:.1f}, qubits {s['mean_qubit_count']:.1f}")
    if "primary_by_n" in report:
        for n, s in report["primary_by_n"].items():
            print(f"[primary n={n}] CNOTs {s['mean_cnot_total']:.1f} (enc {s['mean_cnot_encoding']:.1f}, route {s['mean_cnot_routing']:.1f}), "
                  f"depth {s['mean_cnot_depth']:.1f}, tests {s['mean_swap_test_count']:.1f} of {s['mean_tests_requested']:.1f}")
    if "sweep" in report:
        def pick(layout, n):
            rs = [g for g in report["sweep"] if g["layout"] == layout and g["n"] == n and g["spectrum"] == "mixed" and g["eps"] == 0.1]
            return rs[0]["mean_cnot_total"] if rs and "mean_cnot_total" in rs[0] else float("nan")
        print(f"[sensitivity] grid mixed eps=0.1: n=4 {pick('grid', 4):.1f} vs n=8 {pick('grid', 8):.1f} CNOTs; "
              f"n=8 line {pick('line', 8):.1f} vs grid {pick('grid', 8):.1f}")
    for r in errors[:5]:
        print("ERROR", r["layout"], r["n"], r["seed"], r["spectrum"], r.get("error") or r.get("first_validator_error"))
    if "primary" in report and "mean_cnot_total" in report["primary"]:
        print(f"METRIC mean_total_cnots {report['primary']['mean_cnot_total']:.1f}  mean_cnot_depth {report['primary']['mean_cnot_depth']:.1f}")

    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=1))
        keys = sorted({k for r in rows for k in r})
        with open(out.with_suffix(".csv"), "w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=keys)
            writer.writeheader()
            writer.writerows(rows)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
