"""Validate the large-n trace model against the engine, then use it for scaling curves.

Validation (engine traces from experiments/traces.py, model traces from schur.trace_model):

    .venv/bin/python experiments/scaling_model.py --validate --out results/scaling_model_validation

Scaling (MODEL-GENERATED traces for n > 10, replayed through router variants):

    .venv/bin/python experiments/scaling_model.py --variants baseline_static,baseline_best_template --out results/scaling_model

Variant names are read from experiments/variants.py at run time (default: all of them). `--ns 80,100 --append`
adds runs to an existing results/scaling_model_runs.csv; `--summarize-only` rebuilds the summary, fits, and plot.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402
from schur.cost import count  # noqa: E402
from schur.protocol import Limits  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.trace_model import model_trace  # noqa: E402
from schur.types import BlockDone, CallStart, Stage, SwapTest  # noqa: E402
from schur.validator import validate  # noqa: E402
from traces import SPECTRA, load_trace  # noqa: E402
from variants import VARIANTS  # noqa: E402

MANIFEST = json.loads((ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json").read_text())
EPS = 0.1
VALIDATION_NS = (3, 4, 5, 6, 8, 10)
VALIDATION_SPECTRA = ("mixed", "uniform")
ENGINE_RUNS = {3: 200, 4: 200, 5: 200, 6: 200, 8: 100, 10: 16}
MODEL_RUNS = 300
COST_RUNS = 16
COST_VARIANT = "baseline_best_template"
SCALAR = ("calls", "tests", "grow_k1", "certify", "recover", "determined_share", "blocks_h1", "blocks_h2", "blocks_h3")
SCALING_NS = (12, 16, 24, 32, 48, 64, 80, 100)
LINE_NS = (12, 16, 24, 32)
VALIDATE_UP_TO = 32
# Measured, one baseline_static grid replay: n = 32 takes 9 s and 1.5 GB resident (validation adds 16 s),
# n = 64 takes 35 s and 3.0 GB. Above LARGE_N runs get fewer seeds and one worker, so two large replays
# never share the 17 GB machine.
LARGE_N = 32


def features(events) -> dict:
    tests = [e for e in events if isinstance(e, SwapTest)]
    heights = [len(e.block) for e in events if isinstance(e, BlockDone)]
    out = {
        "calls": sum(isinstance(e, CallStart) for e in events),
        "tests": len(tests),
        "determined_share": sum(determined_flags(events)) / max(1, len(tests)),
    }
    for stage in Stage:
        out[stage.value] = sum(t.stage == stage for t in tests)
    for h in (1, 2, 3):
        out[f"blocks_h{h}"] = heights.count(h)
    return out


def trace_for(source: str, n: int, seed: int, spectrum: str):
    if source == "engine":
        return load_trace(n, EPS, seed, spectrum)
    return model_trace(n, EPS, seed, SPECTRA[spectrum])


def feature_job(args):
    source, n, seed, spectrum, with_cost = args
    diagram, events = trace_for(source, n, seed, spectrum)
    row = {"source": source, "n": n, "seed": seed, "spectrum": spectrum, "cutoff": diagram is None, **features(events)}
    if with_cost:
        row["cost_cnots"] = count(replay(events, VARIANTS[COST_VARIANT].factory(n, "grid")))["cnot_total"]
    return row


def compare(eng: list[float], mod: list[float]) -> dict:
    me, mm = statistics.fmean(eng), statistics.fmean(mod)
    se, sm = statistics.stdev(eng), statistics.stdev(mod)
    se_comb = math.sqrt(se**2 / len(eng) + sm**2 / len(mod))
    delta = mm - me
    within_se = abs(delta) <= 3 * se_comb
    within_5pct = me != 0 and abs(delta) <= 0.05 * abs(me)
    sd_ratio = sm / se if se > 0 else (1.0 if sm == 0 else math.inf)
    return {
        "engine_runs": len(eng), "model_runs": len(mod), "engine_mean": me, "model_mean": mm,
        "engine_sd": se, "model_sd": sm, "delta": delta, "se_combined": se_comb,
        "mean_pass": within_se or within_5pct or (se_comb == 0 and delta == 0),
        "sd_ratio": sd_ratio,
        "sd_pass": (0.8 <= sd_ratio <= 1.25) if len(eng) >= 50 else None,
    }


CRITERION = (
    "Stated before the comparison was run. A mean passes if |model - engine| <= 3 combined standard errors "
    "(sqrt(sd_e^2/N_e + sd_m^2/N_m)) or <= 5% of the engine mean. A standard deviation passes if "
    "model_sd / engine_sd is in [0.8, 1.25]; it is judged only when the engine side has at least 50 runs "
    "(n <= 8), and reported unjudged otherwise. cost_cnots is the total CNOT count of the trace replayed "
    f"through {COST_VARIANT} on the grid, on the first {COST_RUNS} runs of each side."
)


FAILURE_NOTES = [
    "",
    "## Reading the failures (written after the run; the criterion above is unchanged)",
    "",
    "- All three standard-deviation failures are mixed, n = 8, where the engine side has 100 runs. Tests per run are "
    "bimodal there: a run whose diagram has no column of height 2 (lambda_2 = lambda_3) needs about 100 to 200 tests, "
    "every other run about 2200 (supplementary table). The standard deviation is set by the weight of the low mode. "
    "Its exact value is P(lambda_2 = lambda_3) = 0.1226 (measured: `schur_sim.exact_distribution(8)`). The engine runs "
    "show 0.19 (19 of 100, about 2 binomial SE high) and the model runs show 0.10 (about 1.2 SE low). The model draws "
    "the diagram exactly (RSK, tested in tests/test_trace_model.py), so this is mostly sampling noise in the 100 engine "
    "runs, not a model defect. It is still a failure under the stated criterion.",
    "- Known model defect, not caught by the criterion (supplementary table): the low-cost groups (under 250 mean "
    "engine tests) whose diagram has a column of height 3 differ from the engine by -14 to +90 percent in tests per "
    "run. The worst is n = 4, blocks (1, 0, 1): 32.0 engine tests against 60.7 (mixed). The gap shrinks with n "
    "(-4 and -3 percent at mixed n = 6 and 8). These runs depend on the k = 2 growth rate, which comes from the "
    "permutation-invariant approximation (item 5 of the trace_model docstring). Every group above 500 mean tests "
    "agrees within 1.8 percent.",
]


def write_markdown(csv_path: Path, md_path: Path) -> None:
    with open(csv_path) as fh:
        table = list(csv.DictReader(fh))
    mean_fail = [t for t in table if t["mean_pass"] != "True"]
    sd_fail = [t for t in table if t["sd_pass"] == "False"]
    lines = [
        "# Trace-model validation (model-generated traces against engine traces)",
        "",
        "Model: `src/schur/trace_model.py` (MODEL-GENERATED traces). Engine: `schur.protocol.generate_trace` "
        "through `experiments/traces.py`. eps = 0.1. Seeds 0 to N-1 on both sides.",
        "",
        "Measured with `.venv/bin/python experiments/scaling_model.py --validate --out results/scaling_model_validation` "
        "(per-run features in `results/scaling_model_validation_runs.csv`).",
        "",
        f"Pass criterion. {CRITERION}",
        "",
        f"Result: {len(table)} comparisons, {len(mean_fail)} mean failures, {len(sd_fail)} standard-deviation failures.",
        "",
        "| spectrum | n | metric | N engine | N model | engine mean | model mean | delta | 3 SE | mean | engine sd | model sd | sd ratio | sd |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in table:
        f = lambda k: f"{float(t[k]):.4g}"  # noqa: E731
        sd = {"True": "pass", "False": "FAIL", "": "not judged", "None": "not judged"}[t["sd_pass"]]
        lines.append(
            f"| {t['spectrum']} | {t['n']} | {t['metric']} | {t['engine_runs']} | {t['model_runs']} | {f('engine_mean')} | "
            f"{f('model_mean')} | {f('delta')} | {3 * float(t['se_combined']):.3g} | {'pass' if t['mean_pass'] == 'True' else 'FAIL'} | "
            f"{f('engine_sd')} | {f('model_sd')} | {f('sd_ratio')} | {sd} |"
        )
    lines += FAILURE_NOTES
    lines += per_diagram_lines(csv_path.parent / (csv_path.stem + "_runs.csv"))
    md_path.write_text("\n".join(lines) + "\n")


def per_diagram_lines(runs_path: Path) -> list[str]:
    """Supplementary, not part of the pass criterion: means conditioned on the extracted diagram."""
    with open(runs_path) as fh:
        runs = list(csv.DictReader(fh))
    groups: dict[tuple, dict[str, list]] = {}
    for r in runs:
        key = (r["spectrum"], int(r["n"]), (r["blocks_h1"], r["blocks_h2"], r["blocks_h3"]))
        groups.setdefault(key, {"engine": [], "model": []})[r["source"]].append(r)
    lines = [
        "",
        "## Supplementary: conditioned on the extracted diagram",
        "",
        "Not part of the pass criterion. Groups with at least 10 runs on each side. The diagram is given as the "
        "number of blocks of height (1, 2, 3). This separates the in-run dynamics from the diagram mix, which "
        "both sides draw at random.",
        "",
        "| spectrum | n | blocks (h1, h2, h3) | N engine | N model | engine tests | model tests | engine determined share | model determined share |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for (spectrum, n, blocks), g in sorted(groups.items()):
        e, m = g["engine"], g["model"]
        if len(e) < 10 or len(m) < 10:
            continue
        mean = lambda rs, k: statistics.fmean(float(r[k]) for r in rs)  # noqa: E731
        lines.append(f"| {spectrum} | {n} | ({', '.join(blocks)}) | {len(e)} | {len(m)} | {mean(e, 'tests'):.1f} | {mean(m, 'tests'):.1f} | "
                     f"{mean(e, 'determined_share'):.3f} | {mean(m, 'determined_share'):.3f} |")
    return lines


def run_validation(out: Path, workers: int) -> None:
    jobs = []
    for spectrum in VALIDATION_SPECTRA:
        for n in VALIDATION_NS:
            jobs += [("engine", n, s, spectrum, s < COST_RUNS) for s in range(ENGINE_RUNS[n])]
            jobs += [("model", n, s, spectrum, s < COST_RUNS) for s in range(MODEL_RUNS)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(feature_job, jobs, chunksize=4))
    table = []
    for spectrum in VALIDATION_SPECTRA:
        for n in VALIDATION_NS:
            group = [r for r in rows if r["n"] == n and r["spectrum"] == spectrum]
            for metric in SCALAR + ("cost_cnots",):
                eng = [r[metric] for r in group if r["source"] == "engine" and metric in r]
                mod = [r[metric] for r in group if r["source"] == "model" and metric in r]
                table.append({"spectrum": spectrum, "n": n, "metric": metric, **compare(eng, mod)})
    with open(out.with_suffix(".csv"), "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    with open(out.parent / (out.name + "_runs.csv"), "w", newline="") as fh:
        keys = sorted({k for r in rows for k in r})
        writer = csv.DictWriter(fh, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)
    write_markdown(out.with_suffix(".csv"), out.with_suffix(".md"))
    fails = [t for t in table if not t["mean_pass"] or t["sd_pass"] is False]
    print(f"{len(table)} comparisons, {sum(not t['mean_pass'] for t in table)} mean failures, "
          f"{sum(t['sd_pass'] is False for t in table)} sd failures")
    for t in fails:
        print(f"FAIL {t['spectrum']} n={t['n']} {t['metric']}: engine {t['engine_mean']:.4g} (sd {t['engine_sd']:.3g}) "
              f"model {t['model_mean']:.4g} (sd {t['model_sd']:.3g}), delta {t['delta']:.3g}, 3SE {3 * t['se_combined']:.3g}, sd ratio {t['sd_ratio']:.3g}")


def scaling_job(args):
    variant, layout, n, seed, check = args
    diagram, events = model_trace(n, EPS, seed, SPECTRA["mixed"])
    tests = [e.pair for e in events if isinstance(e, SwapTest)]
    flags = determined_flags(events)
    spec = VARIANTS[variant]
    expected = [p for p, skip in zip(tests, flags) if not (skip and spec.skips_determined)]
    started = time.time()
    schedule = replay(events, spec.factory(n, layout))
    row = {"source": "model-generated", "variant": variant, "layout": layout, "n": n, "seed": seed,
           "cutoff": diagram is None, "calls": sum(isinstance(e, CallStart) for e in events),
           "tests_requested": len(tests), "tests_determined": sum(flags), **count(schedule),
           "replay_seconds": round(time.time() - started, 2), "validator_errors": "", "first_validator_error": ""}
    if check:
        started = time.time()
        result = validate(schedule, expected, MANIFEST)
        row["validator_errors"] = len(result.errors)
        row["first_validator_error"] = result.errors[0] if result.errors else ""
        row["validate_seconds"] = round(time.time() - started, 2)
    row.setdefault("validate_seconds", "")
    return row


def fit_exponent(ns, ys) -> float:
    xs = [math.log(n) for n in ns]
    ls = [math.log(y) for y in ys]
    mx, my = statistics.fmean(xs), statistics.fmean(ls)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ls)) / sum((x - mx) ** 2 for x in xs)


def paper_swap_bound(n: int) -> float:
    """N_SWAP bound of Eqs. (98), (104) in the arithmetic of protocol.Limits (docs/PROTOCOL.md, "The qutrit case")."""
    return Limits(n, EPS).swap_bound


def stream_rows(small, large, workers):
    for jobs, w in ((small, workers), (large, 1)):
        if jobs:
            with ProcessPoolExecutor(max_workers=w) as pool:
                yield from pool.map(scaling_job, jobs, chunksize=1)


def run_scaling(variants: list[str], out: Path, seeds: int, large_seeds: int, workers: int, ns: tuple[int, ...],
                append: bool) -> None:
    jobs = []
    for variant in variants:
        for n in ns:
            for seed in range(seeds if n <= LARGE_N else large_seeds):
                jobs.append((variant, "grid", n, seed, seed == 0 and n <= VALIDATE_UP_TO))
                if n in LINE_NS:
                    jobs.append((variant, "line", n, seed, False))
    if not jobs:
        # Without a new row, the summary would be rebuilt from the old runs file and look like a fresh run.
        sys.exit(f"no runs to do: --seeds {seeds} and --large-seeds {large_seeds} give no seed for n in {list(ns)}")
    jobs.sort(key=lambda j: j[2])
    small = [j for j in jobs if j[2] <= LARGE_N]
    large = [j for j in jobs if j[2] > LARGE_N]
    runs_path = out.parent / (out.name + "_runs.csv")
    earlier: list[dict] = []
    if append and runs_path.exists():
        with open(runs_path, newline="") as fh:
            earlier = list(csv.DictReader(fh))
    fh = writer = None
    try:
        for row in stream_rows(small, large, workers):
            if writer is None:
                # Leave the old file alone until a new row exists, then swap in the earlier rows atomically.
                # Earlier runs may predate a cost column, so the header is the union of both.
                fields = list(earlier[0]) if earlier else []
                fields += [k for k in row if k not in fields]
                tmp_path = runs_path.with_name(runs_path.name + ".tmp")
                with open(tmp_path, "w", newline="") as tmp:
                    tmp_writer = csv.DictWriter(tmp, fieldnames=fields, restval="")
                    tmp_writer.writeheader()
                    tmp_writer.writerows(earlier)
                os.replace(tmp_path, runs_path)
                fh = open(runs_path, "a", newline="")
                writer = csv.DictWriter(fh, fieldnames=fields, restval="")
            writer.writerow(row)
            fh.flush()
            print(f"done {row['variant']} {row['layout']} n={row['n']} seed={row['seed']} replay {row['replay_seconds']}s "
                  f"validate {row['validate_seconds']}s errors {row['validator_errors']}", flush=True)
    finally:
        if fh is not None:
            fh.close()
    summarize(out)


def read_runs(path: Path) -> list[dict]:
    with open(path) as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        for k, v in r.items():
            if k not in ("source", "variant", "layout", "first_validator_error", "cutoff") and v != "":
                r[k] = float(v) if "." in v else int(v)
    return rows


def summarize(out: Path) -> None:
    """Summarize every variant in <out>_runs.csv, in the order the variants first appear there."""
    rows = read_runs(out.parent / (out.name + "_runs.csv"))
    variants = list(dict.fromkeys(r["variant"] for r in rows))
    ns = sorted({r["n"] for r in rows})
    metrics = ("cnot_total", "cnot_encoding", "cnot_routing", "cnot_depth", "tests_requested", "tests_determined",
               "swap_test_count", "qubit_count", "calls")
    summary = []
    for variant in variants:
        for layout in ("grid", "line"):
            for n in ns:
                group = [r for r in rows if r["variant"] == variant and r["layout"] == layout and r["n"] == n]
                if not group:
                    continue
                checked = [r for r in group if r["validator_errors"] != ""]
                s = {"source": "model-generated", "variant": variant, "layout": layout, "n": n, "runs": len(group),
                     "validated": len(checked), "validator_failures": sum(r["validator_errors"] > 0 for r in checked)}
                s.update({f"mean_{m}": statistics.fmean(r[m] for r in group) for m in metrics})
                s["routing_per_test"] = s["mean_cnot_routing"] / s["mean_swap_test_count"]
                s["paper_swap_bound"] = paper_swap_bound(n)
                summary.append(s)
    with open(out.with_suffix(".csv"), "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    checked = [r for r in rows if r["validator_errors"] != ""]
    print(f"MODEL-GENERATED scaling, {len(rows)} runs, {sum(r['validator_errors'] > 0 for r in checked)} validator failures "
          f"({len(checked)} validated)")
    for s in summary:
        print(f"{s['variant']} {s['layout']} n={s['n']}: CNOTs {s['mean_cnot_total']:.0f} (enc {s['mean_cnot_encoding']:.0f}, "
              f"route {s['mean_cnot_routing']:.0f}), depth {s['mean_cnot_depth']:.0f}, tests {s['mean_swap_test_count']:.0f} "
              f"of {s['mean_tests_requested']:.0f}, qubits {s['mean_qubit_count']:.0f}, routing/test {s['routing_per_test']:.1f}")
    write_fits(summary, variants, out.parent / (out.name + "_fits.md"))
    plot(summary, variants, out.with_suffix(".png"))


def write_fits(summary, variants, path: Path) -> None:
    lines = [
        "# Scaling exponents from MODEL-GENERATED traces",
        "",
        "Every point is a mean over model-generated traces (`src/schur/trace_model.py`), spectrum (0.6, 0.3, 0.1), "
        "eps = 0.1. Exponents are least-squares slopes of log y against log n over the n listed (fit).",
        "",
        "| variant | layout | n range | CNOTs | encoding | routing | CNOT depth | tests executed | routing per test |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    ref_ns = []
    for variant in variants:
        for layout in ("grid", "line"):
            pts = [s for s in summary if s["variant"] == variant and s["layout"] == layout]
            if len(pts) < 2:
                continue
            ns = [s["n"] for s in pts]
            ref_ns = ref_ns or ns
            slope = lambda key: fit_exponent(ns, [max(s[key], 1e-9) for s in pts])  # noqa: E731
            lines.append(f"| {variant} | {layout} | {ns[0]} to {ns[-1]} | {slope('mean_cnot_total'):.3f} | {slope('mean_cnot_encoding'):.3f} | "
                         f"{slope('mean_cnot_routing'):.3f} | {slope('mean_cnot_depth'):.3f} | {slope('mean_swap_test_count'):.3f} | "
                         f"{slope('routing_per_test'):.3f} |")
    coverage: dict[int, dict[tuple, list[str]]] = {}
    for s in summary:
        if s["layout"] == "grid":
            counts = (s["runs"], s["validated"], s["validator_failures"])
            coverage.setdefault(s["n"], {}).setdefault(counts, []).append(s["variant"])
    parts = []
    for n, by_counts in sorted(coverage.items()):
        for (runs, checked, bad), names in sorted(by_counts.items()):
            # Name the variants only when variants at this n differ in their counts.
            label = f" ({', '.join(names)})" if len(by_counts) > 1 else ""
            parts.append(f"n = {n}{label}: {runs} runs, {checked} validated, {bad} validator failures")
    lines += ["", "Coverage per n (grid, each variant over its own n range): " + "; ".join(parts) + "."]
    if ref_ns:
        bound = fit_exponent(ref_ns, [paper_swap_bound(n) for n in ref_ns])
        nlog2 = fit_exponent(ref_ns, [n * math.log(n / EPS) ** 2 for n in ref_ns])
        lines += [
            "",
            f"References over n = {ref_ns[0]} to {ref_ns[-1]} (same fit):",
            "",
            f"- Paper bound on SWAP tests, 12 M ln(6M/eps) with M = ceil(54 n ln(4en/eps)) (Eqs. (98), (104); docs/PROTOCOL.md "
            f"\"The qutrit case\"), local slope {bound:.3f}.",
            f"- n ln^2(n/eps), the O(.) form of that bound, local slope {nlog2:.3f}.",
            "- Grid distance between two random sites of a sqrt(n) by sqrt(n) grid grows like n^0.5 (my derivation), so routing per "
            "test on the grid is expected near slope 0.5 for a router that routes each test from home; on a line, near 1.",
        ]
    path.write_text("\n".join(lines) + "\n")


def plot(summary, variants, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    for variant in variants:
        for layout, style in (("grid", "-o"), ("line", "--s")):
            pts = [s for s in summary if s["variant"] == variant and s["layout"] == layout]
            if not pts:
                continue
            ns = [s["n"] for s in pts]
            ax1.loglog(ns, [s["mean_cnot_total"] for s in pts], style, label=f"{variant} ({layout})")
            ax2.loglog(ns, [s["routing_per_test"] for s in pts], style, label=f"{variant} ({layout})")
    ax1.set_xlabel("n (qutrits)")
    ax1.set_ylabel("mean total CNOTs")
    ax2.set_xlabel("n (qutrits)")
    ax2.set_ylabel("routing CNOTs per executed SWAP test")
    for ax in (ax1, ax2):
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("MODEL-GENERATED traces (n > 10 are model-generated, not engine runs); spectrum (0.6, 0.3, 0.1), eps = 0.1")
    fig.tight_layout()
    fig.savefig(path, dpi=120)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--report-only", action="store_true", help="with --validate: rewrite the .md from the .csv")
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--large-seeds", type=int, default=1, help=f"seeds for n > {LARGE_N}")
    ap.add_argument("--ns", default=",".join(map(str, SCALING_NS)))
    ap.add_argument("--append", action="store_true", help="add runs to <out>_runs.csv instead of replacing it")
    ap.add_argument("--summarize-only", action="store_true",
                    help="rebuild .csv, _fits.md and .png from every variant in <out>_runs.csv; no replay")
    ap.add_argument("--workers", type=int, default=2, choices=(1, 2), help="at most 2: machine safety")
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if a.validate and a.report_only:
        write_markdown(out.with_suffix(".csv"), out.with_suffix(".md"))
        return
    if a.validate:
        run_validation(out, a.workers)
        return
    names = [v for v in a.variants.split(",") if v]
    unknown = [v for v in names if v not in VARIANTS]
    if unknown:
        sys.exit(f"unknown variants {unknown}; known: {sorted(VARIANTS)}")
    if a.summarize_only:
        summarize(out)
    else:
        run_scaling(names, out, a.seeds, a.large_seeds, a.workers, tuple(int(x) for x in a.ns.split(",")), a.append)


if __name__ == "__main__":
    main()
