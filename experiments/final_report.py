"""Tables and figures for the report, built from saved benchmark runs.

    .venv/bin/python experiments/final_report.py

Reads results/<variant>.csv (primary suite rows written by hillclimb_bench.py --out) and
results/<variant>_all.json (full sweeps) and writes results/final_table.md,
results/final_table.csv, results/determined_by_stage.csv, and PNG figures under
results/figures/. It measures nothing itself except the determined-test counts per stage,
which it recomputes from the cached traces.

Two baselines are shown on purpose. `baseline_static` is the project's unoptimized
baseline: it executes every SWAP test the project's engine requests. The engine follows
BJPM26 Algorithm 2 and Sec. VI but omits the Sec. VI random permutations, so it is not the
paper's channel on every input (docs/PROTOCOL.md). `skip_naive` is the same router and
template without the SWAP tests whose outcome is already certain. The gap between the two
is protocol specialization at d = 3, not routing.
The weighted columns price every measurement, reset, and conditioned gate at alpha CNOTs,
because the project's cost model makes them free and three kept steps lean on that.
"""
from __future__ import annotations

import csv
import json
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from hillclimb_bench import determined_flags  # noqa: E402
from schur.types import SwapTest  # noqa: E402
from traces import load_trace, primary_cases  # noqa: E402

RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
ALPHAS = (0, 1, 5, 10)

# (variant, short label, what it adds). Order is the order of the tables and figures.
TRACK_A = [
    ("baseline_static", "unoptimized baseline", "every requested test executed, fredkin_naive, restore after every test"),
    ("skip_naive", "specialized baseline", "baseline without determined tests"),
    ("baseline_best_template", "A01", "16-CNOT parity_mbu template"),
    ("skip_best", "A01+A02", "skip determined tests"),
    ("stack_a2", "+A03", "leave qutrits in place"),
    ("stack_a3", "+A07", "free relabel of a just-tested pair"),
    ("stack_a4", "+A06", "2-CNOT moves onto free sites"),
    ("stack_a5", "+A09", "line up the three qutrits of a k = 2 call"),
    ("stack_a6", "+A08", "teleport along free corridors"),
]
TRACK_B = [
    ("baseline_static", "unoptimized baseline", "serial"),
    ("skip_naive", "specialized baseline", "serial, determined tests skipped"),
    ("parallel_best", "A01+B01", "as-soon-as-possible layering"),
    ("stack_b1", "+A02+A03+B02", "skip, leave in place, aligned template"),
    ("stack_b2", "+A07", "free relabel"),
    ("stack_b3", "+A06", "moves"),
    ("stack_b4", "+A09", "line up"),
    ("stack_b6", "+A08, final Track B", "teleport"),
    ("stack_b7", "+B03, depth alternative", "parity_square template: CNOT depth 9, more routing"),
]
EXTRA = [
    ("stack_a6_margolus", "final A with parity_margolus", "17 CNOTs, 3 measurements per test instead of 16 and 5"),
    ("stack_a6t1", "final A + A08b", "every free-site move measurement-based (reverted step)"),
    ("stack_b6t1", "final B + A08b", "same under layering"),
    ("stack_a5_fredkin", "routing steps only", "fredkin_naive template, no teleports: 1 measurement per test, as in skip_naive"),
]
FIELDS = (
    "cnot_total", "cnot_encoding", "cnot_routing", "cnot_depth", "total_depth", "oneq_count",
    "measurement_count", "reset_count", "feedforward_gate_count", "feedforward_rounds",
    "ancilla_count", "qubit_count", "swap_test_count", "tests_requested",
)


def primary_means(variant: str):
    path = RESULTS / f"{variant}.csv"
    if not path.exists():
        return None
    keys = {("grid",) + case for case in primary_cases()}
    rows = []
    with open(path) as fh:
        for r in csv.DictReader(fh):
            key = (r["layout"], int(r["n"]), float(r["eps"]), int(r["seed"]), r["spectrum"])
            if key in keys:
                rows.append(r)
    if len(rows) != len(keys):
        raise SystemExit(f"{path} has {len(rows)} primary rows, expected {len(keys)}")
    bad = [r for r in rows if r.get("error") or int(r.get("validator_errors") or 0)]
    if bad:
        raise SystemExit(f"{path} has {len(bad)} rows with errors")
    out = {f: statistics.fmean(float(r[f]) for r in rows) for f in FIELDS}
    out["by_n"] = {
        n: statistics.fmean(float(r["cnot_total"]) for r in rows if int(r["n"]) == n) for n in (6, 8, 10)
    }
    return out


def extras(m):
    """Every measurement, reset, and conditioned gate: the operations the cost model makes free."""
    return m["measurement_count"] + m["reset_count"] + m["feedforward_gate_count"]


def table(rows, base, special):
    head = (
        "| Variant | Step | Mean CNOTs | Encoding | Routing | CNOT depth | Total depth | Measurements | Resets | "
        "Conditioned gates | vs unoptimized baseline (CNOTs) | vs specialized baseline (CNOTs) | "
        + " | ".join(f"Weighted, alpha = {a}" for a in ALPHAS[1:]) + " |"
    )
    lines = [head, "|" + "---|" * (head.count("|") - 1)]
    for variant, label, _ in rows:
        m = primary_means(variant)
        if m is None:
            raise SystemExit(f"results/{variant}.csv is missing; run scripts/reproduce_results.sh")
        weighted = " | ".join(f"{m['cnot_total'] + a * extras(m):,.0f}" for a in ALPHAS[1:])
        lines.append(
            f"| `{variant}` | {label} | {m['cnot_total']:,.1f} | {m['cnot_encoding']:,.1f} | {m['cnot_routing']:,.1f} | "
            f"{m['cnot_depth']:,.1f} | {m['total_depth']:,.1f} | {m['measurement_count']:,.1f} | {m['reset_count']:,.1f} | "
            f"{m['feedforward_gate_count']:,.1f} | {100 * (m['cnot_total'] / base['cnot_total'] - 1):+.1f}% | "
            f"{100 * (m['cnot_total'] / special['cnot_total'] - 1):+.1f}% | {weighted} |"
        )
    return "\n".join(lines)


def determined_by_stage():
    asked, skipped = Counter(), Counter()
    for case in primary_cases():
        _, events = load_trace(*case)
        tests = [e for e in events if isinstance(e, SwapTest)]
        for e, flag in zip(tests, determined_flags(events)):
            asked[e.stage.value] += 1
            skipped[e.stage.value] += flag
    return asked, skipped


def bar_figure(rows, field, ylabel, title, name, floor=None):
    data = [(label, primary_means(v)) for v, label, _ in rows]
    data = [(label, m) for label, m in data if m is not None]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    xs = range(len(data))
    if field == "cnot_total":
        ax.bar(xs, [m["cnot_encoding"] for _, m in data], label="encoding (inside SWAP tests)", color="#4c72b0")
        ax.bar(xs, [m["cnot_routing"] for _, m in data], bottom=[m["cnot_encoding"] for _, m in data],
               label="routing", color="#dd8452")
        ax.legend()
    else:
        ax.bar(xs, [m[field] for _, m in data], color="#55a868")
    if floor is not None:
        ax.axhline(floor[0], color="black", linestyle="--", linewidth=1)
        ax.text(len(data) - 0.5, floor[0] * 1.15, floor[1], ha="right", fontsize=8)
    ax.set_yscale("log")
    ax.set_xticks(list(xs))
    ax.set_xticklabels([label for label, _ in data], rotation=30, ha="right", fontsize=8)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=10)
    fig.tight_layout()
    fig.savefig(FIGURES / name, dpi=150)
    plt.close(fig)


def alpha_figure(rows):
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for variant, label, _ in rows:
        m = primary_means(variant)
        if m is None:
            continue
        ax.plot(ALPHAS, [m["cnot_total"] + a * extras(m) for a in ALPHAS], marker="o", label=f"{variant} ({label})")
    ax.set_yscale("log")
    ax.set_xlabel("alpha: CNOT-equivalents charged per measurement, reset, or conditioned gate")
    ax.set_ylabel("mean weighted cost (primary suite)")
    ax.set_title("Sensitivity to the free-measurement assumption (alpha = 0 is the project's cost model)", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(FIGURES / "weighted_cost.png", dpi=150)
    plt.close(fig)


def sweep_figure(variants):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    found = False
    for variant, label in variants:
        path = RESULTS / f"{variant}_all.json"
        if not path.exists():
            continue
        found = True
        groups = json.loads(path.read_text())["sweep"]
        for ax, layout in zip(axes, ("grid", "line")):
            pts = sorted(
                (g["n"], g["mean_cnot_total"]) for g in groups
                if g["layout"] == layout and g["spectrum"] == "mixed" and g["eps"] == 0.1 and "mean_cnot_total" in g
            )
            ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=f"{variant} ({label})")
            ax.set_title(f"{layout} layout, spectrum (0.6, 0.3, 0.1), eps = 0.1, 3 seeds per point", fontsize=9)
            ax.set_xlabel("n (qutrits)")
            ax.set_yscale("log")
    if found:
        axes[0].set_ylabel("mean total CNOTs")
        axes[0].legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(FIGURES / "cnots_vs_n.png", dpi=150)
    plt.close(fig)


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    base, special = primary_means("baseline_static"), primary_means("skip_naive")
    if base is None or special is None:
        raise SystemExit("run the benchmark for baseline_static and skip_naive with --out first")

    asked, skipped = determined_by_stage()
    total_asked, total_skipped = sum(asked.values()), sum(skipped.values())
    with open(RESULTS / "determined_by_stage.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["stage", "tests_requested", "share_of_requested", "determined", "share_of_determined"])
        for stage in sorted(asked):
            w.writerow([stage, asked[stage], f"{asked[stage] / total_asked:.4f}", skipped[stage],
                        f"{skipped[stage] / total_skipped:.4f}"])
        w.writerow(["all", total_asked, "1.0000", total_skipped, "1.0000"])

    with open(RESULTS / "final_table.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["track", "variant", "step", "adds", *FIELDS, *(f"weighted_alpha_{a}" for a in ALPHAS)])
        for track, rows in (("A", TRACK_A), ("B", TRACK_B), ("extra", EXTRA)):
            for variant, label, adds in rows:
                m = primary_means(variant)
                if m is not None:
                    w.writerow([track, variant, label, adds, *(f"{m[f]:.1f}" for f in FIELDS),
                                *(f"{m['cnot_total'] + a * extras(m):.1f}" for a in ALPHAS)])

    stage_lines = "\n".join(
        f"| {stage} | {asked[stage]:,} | {100 * asked[stage] / total_asked:.1f}% | {skipped[stage]:,} | "
        f"{100 * skipped[stage] / total_skipped:.1f}% |" for stage in sorted(asked)
    )
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    text = f"""# Final comparison on the frozen primary suite

Written at commit {commit}. The result files it reads are regenerated by `sh scripts/reproduce_results.sh`.

Every number is **measured**. The source is `results/<variant>.csv`, written by
`.venv/bin/python experiments/hillclimb_bench.py --variant <variant> --suite primary --out results/<variant>.json`,
and this file is written by `.venv/bin/python experiments/final_report.py`. The primary suite is the 2D grid,
n in {{6, 8, 10}}, spectrum (0.6, 0.3, 0.1), eps = 0.1, 8 seeds each (24 traces, {total_asked:,} requested SWAP tests).

Read the two baseline rows first. `baseline_static` is the unoptimized project baseline: every SWAP test the
project's engine requests is executed. `skip_naive` is the same router and template without the tests whose
outcome is already certain. Their gap is protocol specialization at d = 3. The gains below `skip_naive` are
encoding and grid routing gains. The engine omits the paper's Sec. VI random permutations (docs/PROTOCOL.md),
so neither row is the paper's exact channel.

"Weighted" is mean CNOTs plus alpha for every measurement, reset, and conditioned gate. The project's cost model
is alpha = 0. Total depth counts every time step with any gate, not only steps with a CNOT.

## Track A (CNOT count)

{table(TRACK_A, base, special)}

## Track B (CNOT depth)

{table(TRACK_B, base, special)}

## Variants kept for comparison only

{table(EXTRA, base, special)}

## Which requested SWAP tests are already determined

Recomputed from the 24 cached primary traces with the harness rule `determined_flags`.

| Stage | Tests requested | Share of requested | Determined (skipped) | Share of all determined |
|---|---|---|---|---|
{stage_lines}
| all | {total_asked:,} | 100.0% | {total_skipped:,} | 100.0% |

## Figures

- `figures/track_a_cnots.png`: mean CNOTs per step, split into encoding and routing.
- `figures/track_b_depth.png`: mean CNOT depth per step.
- `figures/weighted_cost.png`: weighted cost against alpha.
- `figures/cnots_vs_n.png`: mean CNOTs against n on grid and line, from the full sweeps.
"""
    (RESULTS / "final_table.md").write_text(text)

    final_a = primary_means(TRACK_A[-1][0])
    floor = None
    if final_a is not None:
        floor = (final_a["cnot_encoding"], "floor: executed tests x template CNOTs")
    bar_figure(TRACK_A, "cnot_total", "mean total CNOTs (log scale)",
               "Track A: mean CNOTs on the primary suite, step by step (measured)", "track_a_cnots.png", floor)
    bar_figure(TRACK_B, "cnot_depth", "mean CNOT depth (log scale)",
               "Track B: mean CNOT depth on the primary suite, step by step (measured)", "track_b_depth.png")
    alpha_figure([TRACK_A[0], TRACK_A[1], ("stack_a5", "before teleport", ""), TRACK_A[-1], *EXTRA[:2]])
    sweep_figure([("baseline_static", "unoptimized baseline"), ("skip_naive", "specialized baseline"),
                  (TRACK_A[-1][0], "final Track A"), (TRACK_B[-1][0], "Track B depth alternative")])
    print(f"wrote {RESULTS / 'final_table.md'} and figures in {FIGURES}")


if __name__ == "__main__":
    main()
