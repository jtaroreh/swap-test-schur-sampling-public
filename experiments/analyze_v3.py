"""Statistical analysis of v3 benchmark results into results/v3/summary_v3.md."""
from __future__ import annotations

import csv
import math
import os
from collections import defaultdict
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ABLATION_CSV = ROOT / "results" / "v3" / "ablation_v3.csv"
TELEMETRY_CSV = ROOT / "results" / "v3" / "telemetry_v3.csv"
SUMMARY_MD = ROOT / "results" / "v3" / "summary_v3.md"

N_BOOT = 10_000
RNG_SEED = 12345

TraceKey = tuple[int, str, float, int, int]

LS_SEEDS = ("ls_online_cm_t8_s0", "ls_online_cm_t8_s1", "ls_online_cm_t8_s2")
LS_MEAN3 = "ls_online_cm_t8_mean3"
LS_BEST3 = "ls_online_cm_t8_best3"

SUITE1_ALL_VARIANTS = (
    "ls_online_cm_t8_s0",
    "ls_online_cm_t8_s1",
    "ls_online_cm_t8_s2",
    LS_MEAN3,
    LS_BEST3,
    "ls_online_cm_compact",
    "ls_online_cm_relabel",
    "ls_offline_cm_t8",
    "ours_cm_00_m0",
    "ours_cm_00_m1",
    "ours_cm_01_m1",
    "ours_cm_10_m0",
    "ours_cm_10_m1",
    "ours_cm_11_m1",
    "ours_mbu_00_m1",
    "ours_mbu_10_m1",
    "ours_mbu_11_m1",
)

KEY_VARIANTS = (
    "ls_online_cm_t8_s0",
    LS_MEAN3,
    LS_BEST3,
    "ls_online_cm_compact",
    "ls_online_cm_relabel",
    "ls_offline_cm_t8",
    "ours_cm_00_m0",
    "ours_cm_00_m1",
    "ours_cm_01_m1",
    "ours_cm_10_m0",
    "ours_cm_10_m1",
    "ours_cm_11_m1",
    "ours_mbu_11_m1",
)

SUITE1_SLICES: tuple[tuple[str, float], ...] = (
    ("mixed", 0.1),
    ("uniform", 0.1),
    ("near_pure", 0.1),
    ("pure", 0.1),
    ("mixed", 0.01),
)

SUITE1_NS = (4, 6, 8, 10)
ALL_NS = (4, 6, 8, 10, 12, 16, 24, 32)
MODEL_NS = (12, 16, 24, 32)

TABLE_METRICS = (
    "cnot_routing_3cx",
    "cnot_routing_2cx",
    "cnot_routing_02cx",
    "cnot_total",
    "cnot_depth",
    "total_depth",
    "t_count",
    "measurement_count",
    "reset_count",
    "feedforward_gate_count",
)

NUMERIC_ABLATION_FIELDS = (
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
    "cnot_routing_3cx",
    "cnot_routing_2cx",
    "cnot_routing_02cx",
    "cnot_total_3cx",
    "cnot_total_2cx",
    "cnot_total_02cx",
    "overhead_count",
)


def trace_key(row: dict) -> TraceKey:
    return (
        int(row["suite"]),
        row["spectrum"],
        float(row["eps"]),
        int(row["n"]),
        int(row["seed"]),
    )


def load_ablation(path: Path) -> tuple[list[dict], dict[str, dict[TraceKey, dict]]]:
    with path.open(newline="") as f:
        raw_rows = list(csv.DictReader(f))

    by_variant: dict[str, dict[TraceKey, dict]] = defaultdict(dict)
    parsed_rows: list[dict] = []
    for raw in raw_rows:
        row: dict = dict(raw)
        row["suite"] = int(raw["suite"])
        row["n"] = int(raw["n"])
        row["eps"] = float(raw["eps"])
        row["seed"] = int(raw["seed"])
        row["validator_errors"] = int(raw["validator_errors"] or 0)
        for field in (
            "tests_requested",
            "tests_determined",
            "swap_test_count",
            "cnot_total",
            "cnot_encoding",
            "cnot_routing",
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
            "cnot_routing_3cx",
            "cnot_routing_2cx",
            "cnot_routing_02cx",
        ):
            row[field] = float(raw[field])
        row["routing_per_test"] = float(raw["routing_per_test"])
        row["cnot_total_3cx"] = row["cnot_encoding"] + row["cnot_routing_3cx"]
        row["cnot_total_2cx"] = row["cnot_encoding"] + row["cnot_routing_2cx"]
        row["cnot_total_02cx"] = row["cnot_encoding"] + row["cnot_routing_02cx"]
        row["overhead_count"] = (
            row["measurement_count"]
            + row["reset_count"]
            + row["feedforward_gate_count"]
        )
        key = trace_key(row)
        by_variant[row["variant"]][key] = row
        parsed_rows.append(row)

    seed_keys = sorted(
        set(by_variant[LS_SEEDS[0]])
        & set(by_variant[LS_SEEDS[1]])
        & set(by_variant[LS_SEEDS[2]])
    )
    for key in seed_keys:
        rows3 = [by_variant[v][key] for v in LS_SEEDS]
        base = {
            "suite": rows3[0]["suite"],
            "spectrum": rows3[0]["spectrum"],
            "eps": rows3[0]["eps"],
            "n": rows3[0]["n"],
            "seed": rows3[0]["seed"],
            "template": rows3[0]["template"],
            "layout": rows3[0]["layout"],
            "role": "online_agg",
        }
        mean_row = dict(base, variant=LS_MEAN3)
        best_row = dict(base, variant=LS_BEST3)
        for field in NUMERIC_ABLATION_FIELDS:
            vals = [r[field] for r in rows3]
            mean_row[field] = float(np.mean(vals))
            best_row[field] = float(np.min(vals))
        by_variant[LS_MEAN3][key] = mean_row
        by_variant[LS_BEST3][key] = best_row

    return parsed_rows, by_variant


def load_telemetry(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        raw_rows = list(csv.DictReader(f))
    int_fields = [
        "suite",
        "n",
        "seed",
        "tests_requested",
        "tests_determined",
        "swap_test_count",
        "fresh_created_total",
        "fresh_invalidated_overlap",
        "fresh_overwritten_same_pair",
        "fresh_invalidated_external",
        "fresh_surviving_at_end",
        "relabel_opportunities_total",
        "relabel_accepted_total",
        "cost_saved_immediate_total",
        "cnot_saved_immediate_total",
        "active_fresh_sum",
        "active_fresh_steps",
        "lifetime_count",
        "lifetime_max",
    ]
    for phase in ("grow_k1", "certify", "recover", "unknown"):
        int_fields.extend(
            [
                f"fresh_created_{phase}",
                f"fresh_invalidated_overlap_{phase}",
                f"fresh_overwritten_same_pair_{phase}",
                f"fresh_invalidated_external_{phase}",
                f"relabel_opportunities_{phase}",
                f"relabel_accepted_{phase}",
                f"cost_saved_immediate_{phase}",
                f"cnot_saved_immediate_{phase}",
            ]
        )
    rows: list[dict] = []
    for raw in raw_rows:
        row: dict = dict(raw)
        row["eps"] = float(raw["eps"])
        for field in int_fields:
            row[field] = int(raw[field])
        for field in ("mean_active_fresh", "lifetime_mean", "lifetime_median"):
            row[field] = float(raw[field])
        rows.append(row)
    return rows


def filter_keys(
    keys: Sequence[TraceKey],
    suite: int | None = None,
    spectrum: str | None = None,
    eps: float | None = None,
    n: int | None = None,
) -> list[TraceKey]:
    out = []
    for k in keys:
        ks, ksp, keps, kn, _ = k
        if suite is not None and ks != suite:
            continue
        if spectrum is not None and ksp != spectrum:
            continue
        if eps is not None and abs(keps - eps) > 1e-12:
            continue
        if n is not None and kn != n:
            continue
        out.append(k)
    return sorted(out)


def paired_bootstrap(
    diffs: np.ndarray, rng: np.random.Generator, n_boot: int = N_BOOT
) -> tuple[float, float, float]:
    mean_val = float(np.mean(diffs))
    k = len(diffs)
    if k == 0:
        return math.nan, math.nan, math.nan
    if k == 1 or np.all(diffs == diffs[0]):
        return mean_val, mean_val, mean_val
    boot_means = np.empty(n_boot, dtype=np.float64)
    chunk = 1000
    for start in range(0, n_boot, chunk):
        size = min(chunk, n_boot - start)
        idx = rng.integers(0, k, size=(size, k))
        boot_means[start : start + size] = diffs[idx].mean(axis=1)
    lo, hi = np.percentile(boot_means, [2.5, 97.5])
    return mean_val, float(lo), float(hi)


def paired_stats(
    by_variant: dict[str, dict[TraceKey, dict]],
    var_a: str,
    var_b: str,
    metric: str,
    keys: Sequence[TraceKey],
    rng: np.random.Generator,
) -> dict:
    common = [k for k in keys if k in by_variant[var_a] and k in by_variant[var_b]]
    a = np.array([by_variant[var_a][k][metric] for k in common], dtype=np.float64)
    b = np.array([by_variant[var_b][k][metric] for k in common], dtype=np.float64)
    diff = a - b
    mean_diff, lo, hi = paired_bootstrap(diff, rng)
    mean_a = float(np.mean(a))
    mean_b = float(np.mean(b))
    pct = 100.0 * mean_diff / mean_a if mean_a != 0 else math.nan
    return {
        "n_pairs": len(common),
        "mean_a": mean_a,
        "mean_b": mean_b,
        "delta": mean_diff,
        "lo": lo,
        "hi": hi,
        "pct": pct,
    }


def interaction_stats(
    by_variant: dict[str, dict[TraceKey, dict]],
    metric: str,
    keys: Sequence[TraceKey],
    rng: np.random.Generator,
) -> dict:
    needed = ("ours_cm_00_m1", "ours_cm_10_m1", "ours_cm_01_m1", "ours_cm_11_m1")
    common = [k for k in keys if all(k in by_variant[v] for v in needed)]
    g_nolu = np.array(
        [
            by_variant["ours_cm_00_m1"][k][metric]
            - by_variant["ours_cm_10_m1"][k][metric]
            for k in common
        ],
        dtype=np.float64,
    )
    g_lu = np.array(
        [
            by_variant["ours_cm_01_m1"][k][metric]
            - by_variant["ours_cm_11_m1"][k][metric]
            for k in common
        ],
        dtype=np.float64,
    )
    inter = g_nolu - g_lu
    mean_val, lo, hi = paired_bootstrap(inter, rng)
    base = float(np.mean([by_variant["ours_cm_00_m1"][k][metric] for k in common]))
    pct = 100.0 * mean_val / base if base != 0 else math.nan
    return {
        "n_pairs": len(common),
        "mean_a": float(np.mean(g_nolu)),
        "mean_b": float(np.mean(g_lu)),
        "delta": mean_val,
        "lo": lo,
        "hi": hi,
        "pct": pct,
    }


def ols_loglog(ns: Sequence[int], ys: Sequence[float]) -> tuple[float, float, float]:
    x = np.log(np.array(ns, dtype=np.float64))
    y = np.log(np.array(ys, dtype=np.float64))
    x_mean = float(np.mean(x))
    y_mean = float(np.mean(y))
    ss_xx = float(np.sum((x - x_mean) ** 2))
    slope = float(np.sum((x - x_mean) * (y - y_mean)) / ss_xx)
    intercept = y_mean - slope * x_mean
    y_hat = intercept + slope * x
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum((y - y_mean) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return slope, intercept, r2


def fmt_num(val: float, digits: int = 2) -> str:
    if math.isnan(val):
        return "nan"
    return f"{val:,.{digits}f}"


def fmt_ci(delta: float, lo: float, hi: float, digits: int = 2) -> str:
    return f"{delta:+.{digits}f} [{lo:+.{digits}f}, {hi:+.{digits}f}]"


def md_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def mean_metric(
    by_variant: dict[str, dict[TraceKey, dict]],
    variant: str,
    keys: Sequence[TraceKey],
    metric: str,
) -> float:
    vals = [by_variant[variant][k][metric] for k in keys if k in by_variant[variant]]
    return float(np.mean(vals)) if vals else math.nan


def verdict_label(lo: float, hi: float, pos_label: str, neg_label: str) -> str:
    if lo > 0:
        return pos_label
    if hi < 0:
        return neg_label
    return "tie (CI spans 0)"


def build_summary() -> str:
    raw_rows, by_variant = load_ablation(ABLATION_CSV)
    trows = load_telemetry(TELEMETRY_CSV)
    rng = np.random.default_rng(RNG_SEED)

    all_keys = sorted(by_variant["ours_cm_11_m1"].keys())
    s1_keys = filter_keys(all_keys, suite=1)
    s2_keys = filter_keys(all_keys, suite=2)
    s1_mixed_01 = filter_keys(s1_keys, spectrum="mixed", eps=0.1)
    s1_pure_01 = filter_keys(s1_keys, spectrum="pure", eps=0.1)

    lines: list[str] = [
        "# v3 Benchmark Analysis Summary",
        "",
        "All values are computed directly from `results/v3/ablation_v3.csv` and `results/v3/telemetry_v3.csv`.",
        f"Paired bootstrap uses `{N_BOOT:,}` resamples (`np.random.default_rng({RNG_SEED})`), percentile 95% CI `[2.5, 97.5]`, paired strictly on `(suite, spectrum, eps, n, seed)`.",
        "",
        f"For LightSABRE multi-seed aggregation, `{LS_MEAN3}` averages `(s0, s1, s2)` per trace key and `{LS_BEST3}` takes `min(s0, s1, s2)` separately per metric (a lower-bound diagnostic across seeds on each metric).",
        "For `ours_*` variants, `cnot_routing_3cx == cnot_routing_2cx == cnot_routing_02cx`, so `cnot_total_3cx == cnot_total_2cx == cnot_total_02cx`.",
        "",
    ]

    lines.extend(section_integrity(raw_rows, by_variant, trows, s1_keys, s2_keys))
    lines.extend(section_slice_means(by_variant, s1_keys, s1_mixed_01))
    lines.extend(section_factorial(by_variant, s1_keys, s1_mixed_01, s2_keys, rng))
    lines.extend(section_path_c_transfer(by_variant, s1_keys, s2_keys, rng))
    lines.extend(
        section_head_to_head(by_variant, s1_keys, s1_mixed_01, s1_pure_01, s2_keys, rng)
    )
    lines.extend(section_weighted_alpha(by_variant, s1_keys, s1_mixed_01))
    lines.extend(section_telemetry(trows))
    lines.extend(section_scaling(by_variant, all_keys))

    return "\n".join(lines) + "\n"


def section_integrity(
    raw_rows: list[dict],
    by_variant: dict[str, dict[TraceKey, dict]],
    trows: list[dict],
    s1_keys: list[TraceKey],
    s2_keys: list[TraceKey],
) -> list[str]:
    n_errors = sum(1 for r in raw_rows if r["error"])
    n_val_errors = sum(1 for r in raw_rows if r["validator_errors"] > 0)
    n_zero_tests = sum(1 for r in raw_rows if r["swap_test_count"] == 0)
    n_t_errors = sum(1 for r in trows if r["error"])
    n_s1_rows = sum(1 for r in raw_rows if r["suite"] == 1)
    n_s2_rows = sum(1 for r in raw_rows if r["suite"] == 2)
    n_s1_t = sum(1 for r in trows if r["suite"] == 1)
    n_s2_t = sum(1 for r in trows if r["suite"] == 2)
    cnot_id = sum(
        1
        for r in raw_rows
        if r["cnot_total"] == r["cnot_encoding"] + r["cnot_routing"]
    )
    r3_id = sum(1 for r in raw_rows if r["cnot_routing_3cx"] == r["cnot_routing"])
    cons_ok = sum(
        1
        for r in trows
        if r["fresh_created_total"]
        == r["fresh_invalidated_overlap"]
        + r["fresh_overwritten_same_pair"]
        + r["fresh_invalidated_external"]
        + r["fresh_surviving_at_end"]
    )
    ext_total = sum(r["fresh_invalidated_external"] for r in trows)
    unk_total = sum(r["fresh_created_unknown"] for r in trows)
    cm_t_per_test = sorted(
        {
            r["t_count"] / r["swap_test_count"]
            for r in raw_rows
            if r["template"] == "cruz_murta_bell" and r["swap_test_count"] > 0
        }
    )
    mbu_t_per_test = sorted(
        {
            r["t_count"] / r["swap_test_count"]
            for r in raw_rows
            if r["template"] == "parity_mbu_aligned" and r["swap_test_count"] > 0
        }
    )
    raw_variants = sorted({r["variant"] for r in raw_rows})
    s2_variants = sorted({r["variant"] for r in raw_rows if r["suite"] == 2})

    lines = [
        "## 1. Data Integrity Check",
        "",
    ]
    rows = [
        ["`ablation_v3.csv` rows (total / Suite 1 / Suite 2)", f"{len(raw_rows):,} / {n_s1_rows:,} / {n_s2_rows:,}"],
        ["Unique trace keys (Suite 1 / Suite 2)", f"{len(s1_keys):,} / {len(s2_keys):,}"],
        ["Raw variants (Suite 1 / Suite 2)", f"{len(raw_variants)} / {len(s2_variants)}"],
        ["`telemetry_v3.csv` rows (total / Suite 1 / Suite 2)", f"{len(trows):,} / {n_s1_t:,} / {n_s2_t:,}"],
        ["Ablation errors / validator errors / zero-test rows", f"{n_errors} / {n_val_errors} / {n_zero_tests}"],
        ["Telemetry errors", f"{n_t_errors}"],
        ["`cnot_total == cnot_encoding + cnot_routing`", f"{cnot_id:,} / {len(raw_rows):,}"],
        ["`cnot_routing_3cx == cnot_routing`", f"{r3_id:,} / {len(raw_rows):,}"],
        ["Fresh-pair conservation identity exact", f"{cons_ok:,} / {len(trows):,}"],
        ["`fresh_invalidated_external` sum / `unknown` phase created sum", f"{ext_total} / {unk_total}"],
        ["`t_count / swap_test_count` (CM / MBU)", f"{cm_t_per_test} / {mbu_t_per_test}"],
        ["Derived multi-seed variants added in analysis", f"`{LS_MEAN3}`, `{LS_BEST3}` ({len(by_variant[LS_MEAN3]):,} keys)"],
    ]
    lines.extend(md_table(["Check", "Value"], rows))
    lines.append("")
    return lines


def metric_row(
    label_cols: list[str],
    by_variant: dict[str, dict[TraceKey, dict]],
    variant: str,
    keys: Sequence[TraceKey],
) -> list[str]:
    vals = [
        fmt_num(mean_metric(by_variant, variant, keys, m), 2) for m in TABLE_METRICS
    ]
    return label_cols + vals


def section_slice_means(
    by_variant: dict[str, dict[TraceKey, dict]],
    s1_keys: list[TraceKey],
    s1_mixed_01: list[TraceKey],
) -> list[str]:
    headers_base = [
        "r3cx",
        "r2cx",
        "r02cx",
        "cnot_tot",
        "cnot_dep",
        "tot_dep",
        "t_cnt",
        "meas",
        "reset",
        "ff",
    ]
    lines = [
        "## 2. Suite 1 Slice Means",
        "",
        "Column legend: `r3cx`=`cnot_routing_3cx`, `r2cx`=`cnot_routing_2cx`, `r02cx`=`cnot_routing_02cx`, `cnot_tot`=`cnot_total` (3cx), `cnot_dep`=`cnot_depth`, `tot_dep`=`total_depth`, `t_cnt`=`t_count`, `meas`=`measurement_count`, `reset`=`reset_count`, `ff`=`feedforward_gate_count`.",
        "",
        "### 2a. All 15 Raw Variants (+ Multi-Seed Aggregates), `mixed, eps=0.1` Pooled (`n=4..10`, `N=120`)",
        "",
    ]
    rows_2a = [
        metric_row([f"`{v}`", str(len(s1_mixed_01))], by_variant, v, s1_mixed_01)
        for v in SUITE1_ALL_VARIANTS
    ]
    lines.extend(md_table(["variant", "N"] + headers_base, rows_2a))
    lines.append("")

    lines.extend(
        [
            "### 2b. Key Variants by `(spectrum, eps)`, Pooled Over `n=4..10` (`N=120` Each)",
            "",
        ]
    )
    rows_2b: list[list[str]] = []
    for spectrum, eps in SUITE1_SLICES:
        keys = filter_keys(s1_keys, spectrum=spectrum, eps=eps)
        for v in KEY_VARIANTS:
            rows_2b.append(
                metric_row([spectrum, f"{eps:g}", f"`{v}`"], by_variant, v, keys)
            )
    lines.extend(md_table(["spectrum", "eps", "variant"] + headers_base, rows_2b))
    lines.append("")

    lines.extend(
        [
            "### 2c. Key Variants per `(spectrum, n)` at `eps=0.1` (`N=30` Each)",
            "",
        ]
    )
    for spectrum in ("mixed", "uniform", "near_pure", "pure"):
        lines.append(f"#### `{spectrum}`, `eps=0.1`")
        lines.append("")
        rows_2c: list[list[str]] = []
        for n in SUITE1_NS:
            keys = filter_keys(s1_keys, spectrum=spectrum, eps=0.1, n=n)
            for v in KEY_VARIANTS:
                rows_2c.append(metric_row([str(n), f"`{v}`"], by_variant, v, keys))
        lines.extend(md_table(["n", "variant"] + headers_base, rows_2c))
        lines.append("")

    return lines


def section_factorial(
    by_variant: dict[str, dict[TraceKey, dict]],
    s1_keys: list[TraceKey],
    s1_mixed_01: list[TraceKey],
    s2_keys: list[TraceKey],
    rng: np.random.Generator,
) -> list[str]:
    effects: list[tuple[str, str, str, Callable[[Sequence[TraceKey]], dict]]] = [
        (
            "Pure `relabel` (with moves)",
            "`ours_cm_00_m1 - ours_cm_10_m1`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_00_m1", "ours_cm_10_m1", "cnot_routing_3cx", ks, rng
            ),
        ),
        (
            "Pure `relabel` (no moves)",
            "`ours_cm_00_m0 - ours_cm_10_m0`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_00_m0", "ours_cm_10_m0", "cnot_routing_3cx", ks, rng
            ),
        ),
        (
            "Pure `relabel` (with `line_up`, moves)",
            "`ours_cm_01_m1 - ours_cm_11_m1`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_01_m1", "ours_cm_11_m1", "cnot_routing_3cx", ks, rng
            ),
        ),
        (
            "Pure `relabel` on MBU",
            "`ours_mbu_00_m1 - ours_mbu_10_m1`",
            "mixed_01",
            lambda ks: paired_stats(
                by_variant,
                "ours_mbu_00_m1",
                "ours_mbu_10_m1",
                "cnot_routing_3cx",
                ks,
                rng,
            ),
        ),
        (
            "Pure `line_up` (no relabel)",
            "`ours_cm_00_m1 - ours_cm_01_m1`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_00_m1", "ours_cm_01_m1", "cnot_routing_3cx", ks, rng
            ),
        ),
        (
            "Pure `line_up` (with relabel)",
            "`ours_cm_10_m1 - ours_cm_11_m1`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_10_m1", "ours_cm_11_m1", "cnot_routing_3cx", ks, rng
            ),
        ),
        (
            "`relabel x line_up` interaction",
            "`(00_m1 - 10_m1) - (01_m1 - 11_m1)`",
            "all",
            lambda ks: interaction_stats(by_variant, "cnot_routing_3cx", ks, rng),
        ),
        (
            "Pure `moves` (no relabel)",
            "`ours_cm_00_m0 - ours_cm_00_m1`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_00_m0", "ours_cm_00_m1", "cnot_routing_3cx", ks, rng
            ),
        ),
        (
            "Pure `moves` (with relabel)",
            "`ours_cm_10_m0 - ours_cm_10_m1`",
            "all",
            lambda ks: paired_stats(
                by_variant, "ours_cm_10_m0", "ours_cm_10_m1", "cnot_routing_3cx", ks, rng
            ),
        ),
    ]

    lines = [
        "## 3. Pure Factorial & Interaction Effects (Paired Bootstrap CIs)",
        "",
        "Metric is `cnot_routing_3cx` (identical to `cnot_total` deltas for same-template `ours_*` pairs because encoding CNOTs cancel).",
        "Sign convention for main effects: `delta = mean(A - B)` so positive values mean factor `B` saves CNOTs vs `A`.",
        "Sign convention for `relabel x line_up` interaction: `(ours_cm_00_m1 - ours_cm_10_m1) - (ours_cm_01_m1 - ours_cm_11_m1)`. Positive means `line_up` reduces the `relabel` gain (sub-additivity / redundancy); negative means synergy.",
        "",
        "### 3a. Pooled Suite 1 (`N=600`, MBU `mixed, eps=0.1` `N=120`)",
        "",
    ]
    rows_pooled: list[list[str]] = []
    for name, formula, scope, fn in effects:
        ks = s1_mixed_01 if scope == "mixed_01" else s1_keys
        st = fn(ks)
        rows_pooled.append(
            [
                name,
                formula,
                str(st["n_pairs"]),
                fmt_num(st["mean_a"], 2),
                fmt_num(st["mean_b"], 2),
                fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                f"{st['pct']:+.2f}%",
            ]
        )
    lines.extend(
        md_table(
            ["Effect", "Contrast (A - B)", "N", "mean(A)", "mean(B)", "delta [95% CI]", "rel % vs A"],
            rows_pooled,
        )
    )
    lines.append("")

    lines.extend(
        [
            "### 3b. Per `(spectrum, eps)` Slice (Suite 1, `N=120` Each)",
            "",
        ]
    )
    for spectrum, eps in SUITE1_SLICES:
        ks = filter_keys(s1_keys, spectrum=spectrum, eps=eps)
        lines.append(f"#### `{spectrum}, eps={eps:g}` (`N={len(ks)}`)")
        lines.append("")
        rows_slice: list[list[str]] = []
        for name, formula, scope, fn in effects:
            if scope == "mixed_01" and not (spectrum == "mixed" and abs(eps - 0.1) < 1e-12):
                continue
            st = fn(ks)
            rows_slice.append(
                [
                    name,
                    formula,
                    fmt_num(st["mean_a"], 2),
                    fmt_num(st["mean_b"], 2),
                    fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                    f"{st['pct']:+.2f}%",
                ]
            )
        lines.extend(
            md_table(
                ["Effect", "Contrast (A - B)", "mean(A)", "mean(B)", "delta [95% CI]", "rel % vs A"],
                rows_slice,
            )
        )
        lines.append("")

    lines.extend(
        [
            "### 3c. Suite 2 Model-Regime Factorial Check (`n=12..32`, `eps=0.1`)",
            "",
        ]
    )
    rows_s2: list[list[str]] = []
    for spectrum in ("mixed", "pure"):
        ks = filter_keys(s2_keys, spectrum=spectrum, eps=0.1)
        for name, va, vb in (
            ("Pure `relabel` (with moves)", "ours_cm_00_m1", "ours_cm_10_m1"),
            ("Pure `line_up` (with relabel)", "ours_cm_10_m1", "ours_cm_11_m1"),
        ):
            st = paired_stats(by_variant, va, vb, "cnot_routing_3cx", ks, rng)
            rows_s2.append(
                [
                    spectrum,
                    name,
                    str(st["n_pairs"]),
                    fmt_num(st["mean_a"], 2),
                    fmt_num(st["mean_b"], 2),
                    fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                    f"{st['pct']:+.2f}%",
                ]
            )
    lines.extend(
        md_table(
            ["spectrum", "Effect", "N", "mean(A)", "mean(B)", "delta [95% CI]", "rel % vs A"],
            rows_s2,
        )
    )
    lines.append("")
    return lines


def section_path_c_transfer(
    by_variant: dict[str, dict[TraceKey, dict]],
    s1_keys: list[TraceKey],
    s2_keys: list[TraceKey],
    rng: np.random.Generator,
) -> list[str]:
    metrics = (
        "cnot_routing_3cx",
        "cnot_routing_2cx",
        "cnot_routing_02cx",
        "cnot_total_3cx",
        "cnot_total_2cx",
        "cnot_total_02cx",
    )
    groups: list[tuple[str, list[TraceKey]]] = [("Suite 1 pooled", s1_keys)]
    for spectrum, eps in SUITE1_SLICES:
        groups.append((f"S1 `{spectrum}, eps={eps:g}`", filter_keys(s1_keys, spectrum=spectrum, eps=eps)))
    for spectrum in ("mixed", "pure"):
        groups.append((f"S2 `{spectrum}, eps=0.1`", filter_keys(s2_keys, spectrum=spectrum, eps=0.1)))

    lines = [
        "## 4. Path C Transfer (`LightSabreOnlineRelabel`)",
        "",
        "Contrast: `ls_online_cm_t8_s0 - ls_online_cm_relabel`. Positive delta means symmetry relabeling reduces LightSABRE CNOTs.",
        "",
    ]
    rows: list[list[str]] = []
    flags: list[str] = []
    for label, ks in groups:
        for m in metrics:
            st = paired_stats(by_variant, "ls_online_cm_t8_s0", "ls_online_cm_relabel", m, ks, rng)
            verdict = verdict_label(st["lo"], st["hi"], "relabel helps", "baseline lower")
            rows.append(
                [
                    label,
                    m,
                    str(st["n_pairs"]),
                    fmt_num(st["mean_a"], 2),
                    fmt_num(st["mean_b"], 2),
                    fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                    f"{st['pct']:+.2f}%",
                    verdict,
                ]
            )
            if st["lo"] <= 0:
                flags.append(f"{label} `{m}`: delta {fmt_ci(st['delta'], st['lo'], st['hi'])} ({st['pct']:+.2f}%) -> {verdict}")

    lines.extend(
        md_table(
            ["Slice", "Metric", "N", "mean(t8_s0)", "mean(relabel)", "delta [95% CI]", "rel % vs t8_s0", "Verdict"],
            rows,
        )
    )
    lines.append("")
    if flags:
        lines.append("**Transfer flags (CI includes 0 or favors baseline):**")
        for fl in flags:
            lines.append(f"- {fl}")
        lines.append("")
    else:
        lines.append("Every Suite 1 and Suite 2 slice and metric shows a strictly positive 95% CI favoring `ls_online_cm_relabel` over `ls_online_cm_t8_s0`.")
        lines.append("")
    return lines


def section_head_to_head(
    by_variant: dict[str, dict[TraceKey, dict]],
    s1_keys: list[TraceKey],
    s1_mixed_01: list[TraceKey],
    s1_pure_01: list[TraceKey],
    s2_keys: list[TraceKey],
    rng: np.random.Generator,
) -> list[str]:
    ls_metrics = (
        "cnot_routing_3cx",
        "cnot_routing_2cx",
        "cnot_routing_02cx",
        "cnot_total_3cx",
        "cnot_total_2cx",
        "cnot_total_02cx",
    )
    ls_opponents = (
        LS_MEAN3,
        LS_BEST3,
        "ls_online_cm_compact",
        "ls_offline_cm_t8",
        "ls_online_cm_relabel",
    )
    mbu_metrics = ("cnot_routing", "cnot_total", "cnot_depth", "total_depth", "t_count")

    lines = [
        "## 5. Hardened Head-to-Head Comparisons",
        "",
        "Contrast: `opponent - ours_cm_11_m1` (positive means `ours_cm_11_m1` uses fewer resources; negative means opponent wins).",
        "",
        "### 5a. LightSABRE Variants vs `ours_cm_11_m1` (Suite 1 Pooled & per `(spectrum, eps)`)",
        "",
    ]
    honesty_flags: list[str] = []

    groups_ls: list[tuple[str, list[TraceKey]]] = [("S1 pooled", s1_keys)]
    for spectrum, eps in SUITE1_SLICES:
        groups_ls.append((f"S1 `{spectrum}, eps={eps:g}`", filter_keys(s1_keys, spectrum=spectrum, eps=eps)))

    rows_5a: list[list[str]] = []
    for label, ks in groups_ls:
        for opp in ls_opponents:
            for m in ls_metrics:
                st = paired_stats(by_variant, opp, "ours_cm_11_m1", m, ks, rng)
                verdict = verdict_label(st["lo"], st["hi"], "ours wins", "LS wins")
                rows_5a.append(
                    [
                        label,
                        f"`{opp}`",
                        m,
                        fmt_num(st["mean_a"], 2),
                        fmt_num(st["mean_b"], 2),
                        fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                        f"{st['pct']:+.2f}%",
                        verdict,
                    ]
                )
                if st["lo"] <= 0:
                    honesty_flags.append(
                        f"{label} `{opp}` vs `ours_cm_11_m1` on `{m}`: {fmt_ci(st['delta'], st['lo'], st['hi'])} ({st['pct']:+.2f}%) -> {verdict}"
                    )
    lines.extend(
        md_table(
            ["Slice", "Opponent", "Metric", "mean(opp)", "mean(ours)", "delta [95% CI]", "rel % vs opp", "Verdict"],
            rows_5a,
        )
    )
    lines.append("")

    lines.extend(
        [
            "### 5b. Per-`n` Head-to-Head: `mixed, eps=0.1` and `pure, eps=0.1` (`N=30` Each)",
            "",
        ]
    )
    rows_5b: list[list[str]] = []
    for spectrum, base_keys in (("mixed", s1_mixed_01), ("pure", s1_pure_01)):
        for n in SUITE1_NS:
            ks = filter_keys(base_keys, n=n)
            for opp in ls_opponents:
                for m in ls_metrics:
                    st = paired_stats(by_variant, opp, "ours_cm_11_m1", m, ks, rng)
                    verdict = verdict_label(st["lo"], st["hi"], "ours wins", "LS wins")
                    rows_5b.append(
                        [
                            spectrum,
                            str(n),
                            f"`{opp}`",
                            m,
                            fmt_num(st["mean_a"], 2),
                            fmt_num(st["mean_b"], 2),
                            fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                            f"{st['pct']:+.2f}%",
                            verdict,
                        ]
                    )
                    if st["lo"] <= 0:
                        honesty_flags.append(
                            f"S1 `{spectrum}, eps=0.1, n={n}` `{opp}` vs `ours_cm_11_m1` on `{m}`: {fmt_ci(st['delta'], st['lo'], st['hi'])} ({st['pct']:+.2f}%) -> {verdict}"
                        )
    lines.extend(
        md_table(
            ["spectrum", "n", "Opponent", "Metric", "mean(opp)", "mean(ours)", "delta [95% CI]", "rel % vs opp", "Verdict"],
            rows_5b,
        )
    )
    lines.append("")

    lines.extend(
        [
            "### 5c. Suite 2 Model-Regime Head-to-Head (`n=12..32`, `eps=0.1`)",
            "",
        ]
    )
    rows_5c: list[list[str]] = []
    for spectrum in ("mixed", "pure"):
        ks = filter_keys(s2_keys, spectrum=spectrum, eps=0.1)
        for opp in ("ls_online_cm_t8_s0", "ls_online_cm_relabel", "ls_offline_cm_t8"):
            for m in ls_metrics:
                st = paired_stats(by_variant, opp, "ours_cm_11_m1", m, ks, rng)
                verdict = verdict_label(st["lo"], st["hi"], "ours wins", "LS wins")
                rows_5c.append(
                    [
                        spectrum,
                        f"`{opp}`",
                        m,
                        str(st["n_pairs"]),
                        fmt_num(st["mean_a"], 2),
                        fmt_num(st["mean_b"], 2),
                        fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                        f"{st['pct']:+.2f}%",
                        verdict,
                    ]
                )
                if st["lo"] <= 0:
                    honesty_flags.append(
                        f"S2 `{spectrum}, eps=0.1` `{opp}` vs `ours_cm_11_m1` on `{m}`: {fmt_ci(st['delta'], st['lo'], st['hi'])} ({st['pct']:+.2f}%) -> {verdict}"
                    )
    lines.extend(
        md_table(
            ["spectrum", "Opponent", "Metric", "N", "mean(opp)", "mean(ours)", "delta [95% CI]", "rel % vs opp", "Verdict"],
            rows_5c,
        )
    )
    lines.append("")

    lines.extend(
        [
            "### 5d. `ours_cm_11_m1` vs `ours_mbu_11_m1`",
            "",
            "Contrast: `ours_cm_11_m1 - ours_mbu_11_m1` (positive means `ours_mbu_11_m1` is lower).",
            "",
        ]
    )
    rows_5d: list[list[str]] = []
    mbu_groups: list[tuple[str, list[TraceKey]]] = [("S1 pooled", s1_keys)]
    for spectrum, eps in SUITE1_SLICES:
        mbu_groups.append((f"S1 `{spectrum}, eps={eps:g}`", filter_keys(s1_keys, spectrum=spectrum, eps=eps)))
    for n in SUITE1_NS:
        mbu_groups.append((f"S1 `mixed, eps=0.1, n={n}`", filter_keys(s1_mixed_01, n=n)))
    for n in SUITE1_NS:
        mbu_groups.append((f"S1 `pure, eps=0.1, n={n}`", filter_keys(s1_pure_01, n=n)))
    for label, ks in mbu_groups:
        for m in mbu_metrics:
            st = paired_stats(by_variant, "ours_cm_11_m1", "ours_mbu_11_m1", m, ks, rng)
            verdict = verdict_label(st["lo"], st["hi"], "MBU lower", "CM lower")
            rows_5d.append(
                [
                    label,
                    m,
                    str(st["n_pairs"]),
                    fmt_num(st["mean_a"], 2),
                    fmt_num(st["mean_b"], 2),
                    fmt_ci(st["delta"], st["lo"], st["hi"], 2),
                    f"{st['pct']:+.2f}%",
                    verdict,
                ]
            )
    lines.extend(
        md_table(
            ["Slice", "Metric", "N", "mean(CM)", "mean(MBU)", "delta [95% CI]", "rel % vs CM", "Verdict"],
            rows_5d,
        )
    )
    lines.append("")

    lines.extend(
        [
            "### 5e. Scientific Honesty Flags (Slices Where Any LightSABRE Variant Ties or Beats `ours_cm_11_m1`)",
            "",
        ]
    )
    if honesty_flags:
        for fl in honesty_flags:
            lines.append(f"- {fl}")
    else:
        lines.append("- None: `ours_cm_11_m1` beat every LightSABRE variant with 95% CI strictly above 0 on every tested slice and metric.")
    lines.append("")
    return lines


def alpha_crossover(
    by_variant: dict[str, dict[TraceKey, dict]],
    keys: Sequence[TraceKey],
    var_a: str,
    var_b: str,
) -> tuple[float, float, float]:
    c_a = mean_metric(by_variant, var_a, keys, "cnot_total")
    c_b = mean_metric(by_variant, var_b, keys, "cnot_total")
    o_a = mean_metric(by_variant, var_a, keys, "overhead_count")
    o_b = mean_metric(by_variant, var_b, keys, "overhead_count")
    denom = o_b - o_a
    if denom == 0:
        return math.nan, c_a - c_b, o_b - o_a
    return (c_a - c_b) / denom, c_a - c_b, o_b - o_a


def section_weighted_alpha(
    by_variant: dict[str, dict[TraceKey, dict]],
    s1_keys: list[TraceKey],
    s1_mixed_01: list[TraceKey],
) -> list[str]:
    variants = (
        "ours_cm_11_m1",
        "ours_mbu_11_m1",
        "ls_online_cm_t8_s0",
        "ls_online_cm_relabel",
        "ls_offline_cm_t8",
    )
    alphas = (0, 1, 5, 10)
    lines = [
        "## 6. Weighted Cost & `alpha` Break-Even",
        "",
        "`weighted(alpha) = cnot_total + alpha * (measurement_count + reset_count + feedforward_gate_count)` (3cx total).",
        "",
    ]
    for title, ks in (
        ("6a. `mixed, eps=0.1` (`N=120`)", s1_mixed_01),
        ("6b. Suite 1 Pooled (`N=600`)", s1_keys),
    ):
        lines.append(f"### {title}")
        lines.append("")
        rows: list[list[str]] = []
        for v in variants:
            c_tot = mean_metric(by_variant, v, ks, "cnot_total")
            oh = mean_metric(by_variant, v, ks, "overhead_count")
            t_cnt = mean_metric(by_variant, v, ks, "t_count")
            ws = [fmt_num(c_tot + a * oh, 2) for a in alphas]
            rows.append([f"`{v}`", fmt_num(c_tot, 2), fmt_num(oh, 2), fmt_num(t_cnt, 2)] + ws)
        lines.extend(
            md_table(
                ["variant", "cnot_total", "meas+reset+ff", "t_count", "alpha=0", "alpha=1", "alpha=5", "alpha=10"],
                rows,
            )
        )
        lines.append("")

        cross_rows: list[list[str]] = []
        for va, vb in (
            ("ours_cm_11_m1", "ours_mbu_11_m1"),
            ("ls_online_cm_t8_s0", "ours_mbu_11_m1"),
            ("ls_online_cm_relabel", "ours_mbu_11_m1"),
            ("ls_offline_cm_t8", "ours_mbu_11_m1"),
        ):
            alpha_x, d_cnot, d_oh = alpha_crossover(by_variant, ks, va, vb)
            if math.isnan(alpha_x):
                note = "equal overhead (no finite crossover)"
            elif d_oh > 0:
                note = "B lower below alpha_cross" if alpha_x > 0 else "B never beats A for alpha >= 0"
            else:
                note = "B lower above alpha_cross" if alpha_x > 0 else "B always lower for alpha >= 0"
            cross_rows.append(
                [
                    f"`{va}` vs `{vb}`",
                    fmt_num(d_cnot, 2),
                    fmt_num(d_oh, 2),
                    fmt_num(alpha_x, 4),
                    note,
                ]
            )
        lines.extend(
            md_table(
                ["Pair (A vs B)", "mean(CNOT_A - CNOT_B)", "mean(OH_B - OH_A)", "alpha_cross", "Interpretation"],
                cross_rows,
            )
        )
        lines.append("")
    return lines


def section_telemetry(trows: list[dict]) -> list[str]:
    variants = (
        "ours_cm_11_m1",
        "ours_cm_10_m1",
        "ours_mbu_11_m1",
        "ls_online_cm_relabel",
    )
    spectra = ("mixed", "uniform", "near_pure", "pure")

    def summarize_group(rows: list[dict]) -> dict:
        opp_rate = float(
            np.mean([r["relabel_opportunities_total"] / r["swap_test_count"] for r in rows])
        )
        acc_rate_test = float(
            np.mean([r["relabel_accepted_total"] / r["swap_test_count"] for r in rows])
        )
        opp_sum = sum(r["relabel_opportunities_total"] for r in rows)
        acc_sum = sum(r["relabel_accepted_total"] for r in rows)
        cond_acc = acc_sum / opp_sum if opp_sum else math.nan
        tests_sum = sum(r["swap_test_count"] for r in rows)
        cnot_tot = sum(r["cnot_saved_immediate_total"] for r in rows)
        cnot_grow = sum(r["cnot_saved_immediate_grow_k1"] for r in rows)
        cnot_cert = sum(r["cnot_saved_immediate_certify"] for r in rows)
        cnot_rec = sum(r["cnot_saved_immediate_recover"] for r in rows)
        cnot_unk = sum(r["cnot_saved_immediate_unknown"] for r in rows)
        k1_frac = cnot_grow / cnot_tot if cnot_tot else math.nan
        k2_frac = (cnot_cert + cnot_rec) / cnot_tot if cnot_tot else math.nan
        return {
            "n_rows": len(rows),
            "opp_rate": opp_rate,
            "acc_rate_test": acc_rate_test,
            "cond_acc": cond_acc,
            "tests_sum": tests_sum,
            "cnot_tot": cnot_tot,
            "cnot_grow": cnot_grow,
            "cnot_cert": cnot_cert,
            "cnot_rec": cnot_rec,
            "cnot_unk": cnot_unk,
            "k1_frac": k1_frac,
            "k2_frac": k2_frac,
            "mean_active": float(np.mean([r["mean_active_fresh"] for r in rows])),
            "life_mean": float(np.mean([r["lifetime_mean"] for r in rows])),
            "life_median": float(np.mean([r["lifetime_median"] for r in rows])),
            "life_max_max": max(r["lifetime_max"] for r in rows),
            "life_max_mean": float(np.mean([r["lifetime_max"] for r in rows])),
            "created": sum(r["fresh_created_total"] for r in rows),
            "inv_overlap": sum(r["fresh_invalidated_overlap"] for r in rows),
            "overwritten": sum(r["fresh_overwritten_same_pair"] for r in rows),
            "inv_ext": sum(r["fresh_invalidated_external"] for r in rows),
            "surviving": sum(r["fresh_surviving_at_end"] for r in rows),
        }

    lines = [
        "## 7. Mechanism Telemetry (`telemetry_v3.csv`)",
        "",
        "Aggregation: `opp/test`, `acc/test`, `mean |F_t|`, and `life_mean` are trace-level means (macro); `acc/opp`, `per_test`, `k=1 share`, and `k=2 share` are ratios of sums (micro); `life_median` is the mean of per-trace medians. `LeaveInPlace` minimizes macro count (`_cost`), so individual per-phase `cnot_saved_immediate` entries can be `-1` under `moves=True` (4 occurrences in `ours_cm_11_m1` `grow_k1`, 0 negative row totals).",
        "",
        "### 7a. Opportunity, Acceptance, Lifetime & Active Fresh Pairs (Suite 1, `eps=0.1`, `N=120` Each)",
        "",
    ]
    rows_7a: list[list[str]] = []
    rows_7b: list[list[str]] = []
    rows_7c: list[list[str]] = []
    for spectrum in spectra:
        for v in variants:
            grp = [
                r
                for r in trows
                if r["suite"] == 1
                and abs(r["eps"] - 0.1) < 1e-12
                and r["spectrum"] == spectrum
                and r["variant"] == v
            ]
            s = summarize_group(grp)
            rows_7a.append(
                [
                    spectrum,
                    f"`{v}`",
                    f"{s['opp_rate']:.4f}",
                    f"{s['cond_acc']:.4f}",
                    f"{s['acc_rate_test']:.4f}",
                    f"{s['mean_active']:.4f}",
                    f"{s['life_mean']:.4f}",
                    f"{s['life_median']:.2f}",
                    f"{s['life_max_max']} ({s['life_max_mean']:.2f})",
                ]
            )
            rows_7b.append(
                [
                    spectrum,
                    f"`{v}`",
                    f"{s['cnot_tot']:,}",
                    f"{s['cnot_tot'] / s['tests_sum']:.4f}",
                    f"{s['cnot_grow']:,}",
                    f"{s['cnot_cert']:,}",
                    f"{s['cnot_rec']:,}",
                    f"{s['cnot_unk']:,}",
                    f"{100 * s['k1_frac']:.1f}%",
                    f"{100 * s['k2_frac']:.1f}%",
                ]
            )
            rows_7c.append(
                [
                    spectrum,
                    f"`{v}`",
                    f"{s['created']:,}",
                    f"{s['inv_overlap']:,}",
                    f"{s['overwritten']:,}",
                    f"{s['inv_ext']:,}",
                    f"{s['surviving']:,}",
                ]
            )

    lines.extend(
        md_table(
            [
                "spectrum",
                "variant",
                "opp/test",
                "acc/opp",
                "acc/test",
                "mean |F_t|",
                "life_mean",
                "life_median",
                "life_max (mean)",
            ],
            rows_7a,
        )
    )
    lines.append("")
    lines.extend(
        [
            "### 7b. Immediate `cnot_saved_immediate` Split by Phase (Suite 1, `eps=0.1`)",
            "",
        ]
    )
    lines.extend(
        md_table(
            [
                "spectrum",
                "variant",
                "total",
                "per_test",
                "grow_k1",
                "certify",
                "recover",
                "unknown",
                "k=1 share",
                "k=2 share",
            ],
            rows_7b,
        )
    )
    lines.append("")
    lines.extend(
        [
            "### 7c. Fresh-Pair Churn Conservation Totals (Suite 1, `eps=0.1`)",
            "",
        ]
    )
    lines.extend(
        md_table(
            [
                "spectrum",
                "variant",
                "created",
                "inv_overlap",
                "overwritten",
                "inv_external",
                "surviving",
            ],
            rows_7c,
        )
    )
    lines.append("")

    lines.extend(
        [
            "### 7d. Suite 2 Mechanism Telemetry (`n=12..32`, `eps=0.1`, `N=30` Each)",
            "",
        ]
    )
    rows_7d: list[list[str]] = []
    for spectrum in ("mixed", "pure"):
        for v in variants:
            grp = [
                r
                for r in trows
                if r["suite"] == 2
                and abs(r["eps"] - 0.1) < 1e-12
                and r["spectrum"] == spectrum
                and r["variant"] == v
            ]
            s = summarize_group(grp)
            rows_7d.append(
                [
                    spectrum,
                    f"`{v}`",
                    f"{s['opp_rate']:.4f}",
                    f"{s['cond_acc']:.4f}",
                    f"{s['acc_rate_test']:.4f}",
                    f"{s['cnot_tot'] / s['tests_sum']:.4f}",
                    f"{100 * s['k1_frac']:.1f}%",
                    f"{100 * s['k2_frac']:.1f}%",
                    f"{s['mean_active']:.4f}",
                    f"{s['life_mean']:.4f}",
                ]
            )
    lines.extend(
        md_table(
            [
                "spectrum",
                "variant",
                "opp/test",
                "acc/opp",
                "acc/test",
                "saved/test",
                "k=1 share",
                "k=2 share",
                "mean |F_t|",
                "life_mean",
            ],
            rows_7d,
        )
    )
    lines.append("")
    return lines


def section_scaling(
    by_variant: dict[str, dict[TraceKey, dict]], all_keys: list[TraceKey]
) -> list[str]:
    scaling_vars = (
        "ls_online_cm_t8_s0",
        "ls_online_cm_relabel",
        "ls_offline_cm_t8",
        "ours_cm_00_m1",
        "ours_cm_10_m1",
        "ours_cm_11_m1",
        "ours_mbu_11_m1",
    )
    lines = [
        "## 8. Scaling Table & Log-Log Exponents (`n=4..32`, `eps=0.1`)",
        "",
        "Suite 1 (`n=4..10`, `N=30`/n) uses exact faithful execution; Suite 2 (`n=12,16` `N=10`/n; `n=24,32` `N=5`/n) uses the validated trace model.",
        "OLS log-log fits (`log(mean_y) = a + b log(n)`) are computed on per-`n` means so every `n` has equal weight.",
        "",
    ]

    for spectrum in ("mixed", "pure"):
        lines.append(f"### 8a. Per-`n` Means: `{spectrum}, eps=0.1`")
        lines.append("")
        rows_n: list[list[str]] = []
        for n in ALL_NS:
            ks = filter_keys(all_keys, spectrum=spectrum, eps=0.1, n=n)
            suite_tag = "S1" if n <= 10 else "S2"
            swap_mean = mean_metric(by_variant, "ours_cm_11_m1", ks, "swap_test_count")
            for v in scaling_vars:
                r3 = mean_metric(by_variant, v, ks, "cnot_routing_3cx")
                r2 = mean_metric(by_variant, v, ks, "cnot_routing_2cx")
                r02 = mean_metric(by_variant, v, ks, "cnot_routing_02cx")
                rpt = mean_metric(by_variant, v, ks, "routing_per_test")
                tot = mean_metric(by_variant, v, ks, "cnot_total")
                rows_n.append(
                    [
                        suite_tag,
                        str(n),
                        str(len(ks)),
                        fmt_num(swap_mean, 1),
                        f"`{v}`",
                        fmt_num(r3, 2),
                        fmt_num(r2, 2),
                        fmt_num(r02, 2),
                        fmt_num(rpt, 3),
                        fmt_num(tot, 2),
                    ]
                )
        lines.extend(
            md_table(
                [
                    "Suite",
                    "n",
                    "N",
                    "swap_tests",
                    "variant",
                    "r3cx",
                    "r2cx",
                    "r02cx",
                    "routing/test",
                    "cnot_total",
                ],
                rows_n,
            )
        )
        lines.append("")

        lines.append(f"### 8b. OLS Log-Log Exponents: `{spectrum}, eps=0.1`")
        lines.append("")
        rows_fit: list[list[str]] = []
        for v in scaling_vars:
            for metric in ("cnot_routing_3cx", "cnot_routing_2cx", "cnot_routing_02cx", "cnot_total"):
                if not v.startswith("ls_") and metric in ("cnot_routing_2cx", "cnot_routing_02cx"):
                    continue
                ys_all = [
                    mean_metric(
                        by_variant, v, filter_keys(all_keys, spectrum=spectrum, eps=0.1, n=n), metric
                    )
                    for n in ALL_NS
                ]
                ys_mod = [
                    mean_metric(
                        by_variant, v, filter_keys(all_keys, spectrum=spectrum, eps=0.1, n=n), metric
                    )
                    for n in MODEL_NS
                ]
                s_all, _, r2_all = ols_loglog(ALL_NS, ys_all)
                s_mod, _, r2_mod = ols_loglog(MODEL_NS, ys_mod)
                rows_fit.append(
                    [
                        f"`{v}`",
                        metric,
                        f"{s_all:.3f}",
                        f"{r2_all:.4f}",
                        f"{s_mod:.3f}",
                        f"{r2_mod:.4f}",
                    ]
                )
        lines.extend(
            md_table(
                [
                    "variant",
                    "metric",
                    "slope (n=4..32)",
                    "R^2 (n=4..32)",
                    "slope (n=12..32)",
                    "R^2 (n=12..32)",
                ],
                rows_fit,
            )
        )
        lines.append("")

    return lines


def main() -> None:
    md = build_summary()
    SUMMARY_MD.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_MD.write_text(md, encoding="utf-8")
    os.chmod(SUMMARY_MD, 0o644)
    print(f"Wrote {SUMMARY_MD} ({SUMMARY_MD.stat().st_size:,} bytes, {len(md.splitlines())} lines)")


if __name__ == "__main__":
    main()
