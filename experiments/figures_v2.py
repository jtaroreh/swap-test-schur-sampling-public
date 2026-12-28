"""Generate publication-ready v2 figures from results/v2/ablation.csv and schur.swap_test.

    .venv/bin/python experiments/figures_v2.py
"""
from __future__ import annotations

import csv
import math
import statistics
import sys
import types
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402

try:
    from benchmark_v2 import _paired_stats  # noqa: E402
except ModuleNotFoundError as exc:
    if exc.name != "qiskit":
        raise
    # .venv omits optional qiskit used only by LightSABRE routing; _paired_stats needs only numpy.
    _stub = types.ModuleType("schur.router_lightsabre")
    for _attr in ("LightSabreOnline", "route_lightsabre_offline", "validate_lightsabre_schedule"):
        setattr(_stub, _attr, None)
    sys.modules["schur.router_lightsabre"] = _stub
    try:
        from benchmark_v2 import _paired_stats  # noqa: E402
    finally:
        sys.modules.pop("schur.router_lightsabre", None)

from schur.swap_test import TEMPLATES, metrics as template_metrics  # noqa: E402
from t_count import t_gates  # noqa: E402
from traces_v2 import NS  # noqa: E402

ABLATION_CSV = ROOT / "results" / "v2" / "ablation.csv"
FIGURES_DIR = ROOT / "results" / "v2" / "figures"
DPI = 300

SPECTRUM_LABELS = {
    "mixed": "mixed (0.6, 0.3, 0.1)",
    "uniform": "uniform (1/3, 1/3, 1/3)",
    "near_pure": "near_pure (0.98, 0.01, 0.01)",
    "pure": "pure (1.0, 0.0, 0.0)",
}

FIG1_SLICES: tuple[tuple[str, float], ...] = (
    ("mixed", 0.1),
    ("uniform", 0.1),
    ("near_pure", 0.1),
    ("pure", 0.1),
)

FIG2_SLICES: tuple[tuple[str, float], ...] = (
    ("mixed", 0.1),
    ("uniform", 0.1),
    ("near_pure", 0.1),
    ("pure", 0.1),
    ("mixed", 0.01),
)

TEMPLATE_ORDER: tuple[str, ...] = (
    "fredkin_naive",
    "parity_margolus",
    "parity_mbu_aligned",
    "parity_square",
    "cruz_murta_bell",
)


@dataclass(frozen=True)
class SeriesStyle:
    variant: str
    label: str
    color: str
    marker: str
    linestyle: str
    zorder: int


VARIANT_STYLES: dict[str, SeriesStyle] = {
    "ls_online_cm": SeriesStyle(
        "ls_online_cm", "ls_online_cm (CM, LightSABRE online)", "#1f4e78", "o", "-", 3
    ),
    "ours_cm_norelabel": SeriesStyle(
        "ours_cm_norelabel", "ours_cm_norelabel (CM, no relabel)", "#7f7f7f", "^", "-", 2
    ),
    "ours_cm_relabel": SeriesStyle(
        "ours_cm_relabel", "ours_cm_relabel (CM + relabel)", "#d95f02", "s", "-", 4
    ),
    "ours_mbu_relabel": SeriesStyle(
        "ours_mbu_relabel", "ours_mbu_relabel (MBU + relabel)", "#1b9e77", "D", "-", 5
    ),
    "ours_mbu_teleport": SeriesStyle(
        "ours_mbu_teleport", "ours_mbu_teleport (MBU + teleport)", "#7570b3", "v", "-", 6
    ),
    "ls_offline_cm": SeriesStyle(
        "ls_offline_cm", "ls_offline_cm (offline diagnostic)", "#222222", "X", "--", 3
    ),
}

FIG1_VARIANTS: tuple[str, ...] = (
    "ls_online_cm",
    "ours_cm_norelabel",
    "ours_cm_relabel",
    "ours_mbu_relabel",
    "ours_mbu_teleport",
    "ls_offline_cm",
)

FIG2_VARIANTS: tuple[str, ...] = ("ours_cm_relabel", "ours_mbu_relabel")

FIG3_RIGHT_VARIANTS: tuple[str, ...] = (
    "ls_online_cm",
    "ours_cm_relabel",
    "ours_mbu_relabel",
    "ours_mbu_teleport",
)


def _configure_style() -> None:
    plt.rcParams.update(
        {
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.labelsize": 9.5,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 8.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "savefig.facecolor": "white",
            "figure.facecolor": "white",
        }
    )


def load_ablation_rows(path: Path = ABLATION_CSV) -> list[dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"missing {path}")
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    bad = [r for r in rows if r["error"] or int(r["validator_errors"] or 0) > 0]
    if bad:
        raise ValueError(f"{path} contains {len(bad)} failed rows")
    return rows


def index_slices(
    rows: list[dict[str, str]],
) -> dict[tuple[str, float, int], dict[str, dict[int, dict[str, str]]]]:
    indexed: dict[tuple[str, float, int], dict[str, dict[int, dict[str, str]]]] = {}
    for row in rows:
        key = (row["spectrum"], float(row["eps"]), int(row["n"]))
        by_var = indexed.setdefault(key, {})
        by_var.setdefault(row["variant"], {})[int(row["seed"])] = row
    return indexed


def _mean_field(seed_map: dict[int, dict[str, str]], field: str) -> float:
    return statistics.fmean(float(r[field]) for r in seed_map.values())


def _mean_extras(seed_map: dict[int, dict[str, str]]) -> float:
    return statistics.fmean(
        float(r["measurement_count"]) + float(r["reset_count"]) + float(r["feedforward_gate_count"])
        for r in seed_map.values()
    )


def plot_ablation_cnots_by_n(
    indexed: dict[tuple[str, float, int], dict[str, dict[int, dict[str, str]]]],
    out_path: Path,
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.2), sharex=True)
    fmt_thousands = mticker.FuncFormatter(lambda val, _: f"{int(round(val)):,}")

    for ax, (spectrum, eps) in zip(axes.flat, FIG1_SLICES):
        for variant in FIG1_VARIANTS:
            style = VARIANT_STYLES[variant]
            ys = [_mean_field(indexed[(spectrum, eps, n)][variant], "cnot_total") for n in NS]
            ax.plot(
                NS,
                ys,
                label=style.label,
                color=style.color,
                marker=style.marker,
                linestyle=style.linestyle,
                linewidth=1.9 if style.linestyle == "-" else 1.7,
                markersize=5.5,
                zorder=style.zorder,
            )
        ax.set_title(f"{SPECTRUM_LABELS[spectrum]}, eps = {eps}")
        ax.set_xticks(list(NS))
        ax.yaxis.set_major_formatter(fmt_thousands)
        ax.grid(True, linestyle=":", alpha=0.4)

    for ax in axes[1, :]:
        ax.set_xlabel("Number of qutrits n")
    for ax in axes[:, 0]:
        ax.set_ylabel("Mean total CNOTs")

    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=3,
        frameon=True,
        framealpha=0.95,
        bbox_to_anchor=(0.5, 0.015),
    )
    fig.suptitle(
        "V2 Controlled Ablation: Mean Total CNOTs Across System Sizes (30 traces per n)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0.0, 0.095, 1.0, 0.955))
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)


def plot_paired_delta_ci(
    indexed: dict[tuple[str, float, int], dict[str, dict[int, dict[str, str]]]],
    out_path: Path,
) -> dict[tuple[str, float, int, str], dict[str, object]]:
    fig, axes = plt.subplots(2, 3, figsize=(13.2, 6.8), sharey=True)
    fmt_thousands = mticker.FuncFormatter(lambda val, _: f"{int(round(val)):,}")
    offsets = {"ours_cm_relabel": -0.14, "ours_mbu_relabel": 0.14}
    stats_cache: dict[tuple[str, float, int, str], dict[str, object]] = {}

    data_axes = [axes[0, 0], axes[0, 1], axes[0, 2], axes[1, 0], axes[1, 1]]
    for ax, (spectrum, eps) in zip(data_axes, FIG2_SLICES):
        ax.axvline(0.0, color="#333333", linestyle="--", linewidth=1.1, zorder=1)
        x_lo, x_hi = 0.0, 0.0
        for y_idx, n in enumerate(NS):
            by_variant = indexed[(spectrum, eps, n)]
            for variant in FIG2_VARIANTS:
                st = _paired_stats(by_variant, "ls_online_cm", variant, "cnot_total")
                stats_cache[(spectrum, eps, n, variant)] = st
                mean_d = float(st["mean_delta"])
                lo = float(st["ci_low"])
                hi = float(st["ci_high"])
                x_lo = min(x_lo, lo)
                x_hi = max(x_hi, hi)
                style = VARIANT_STYLES[variant]
                ax.errorbar(
                    mean_d,
                    y_idx + offsets[variant],
                    xerr=[[mean_d - lo], [hi - mean_d]],
                    fmt=style.marker,
                    color=style.color,
                    ecolor=style.color,
                    elinewidth=1.7,
                    capsize=3.5,
                    markersize=5.5,
                    label=style.label if (spectrum, eps) == FIG2_SLICES[0] and y_idx == 0 else "",
                    zorder=style.zorder,
                )
        span = max(x_hi - x_lo, 1.0)
        ax.set_xlim(x_lo - 0.10 * span, x_hi + 0.10 * span)
        ax.set_ylim(-0.55, len(NS) - 0.45)
        ax.set_yticks(list(range(len(NS))))
        ax.set_yticklabels([f"n = {n}" for n in NS])
        ax.xaxis.set_major_formatter(fmt_thousands)
        ax.xaxis.set_major_locator(mticker.MaxNLocator(4))
        ax.set_title(f"{SPECTRUM_LABELS[spectrum]}\neps = {eps}")
        ax.grid(True, axis="x", linestyle=":", alpha=0.4)

    for ax in (axes[0, 2], axes[1, 0], axes[1, 1]):
        ax.set_xlabel("Paired CNOT savings vs ls_online_cm (Delta)")

    legend_ax = axes[1, 2]
    legend_ax.axis("off")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    legend_ax.legend(
        handles,
        labels,
        loc="center",
        frameon=True,
        framealpha=0.95,
        bbox_to_anchor=(0.5, 0.62),
    )
    legend_ax.text(
        0.5,
        0.24,
        "Delta = C(ls_online_cm) - C(ours)\n"
        "Positive values favor ours (fewer CNOTs)\n"
        "Error bars: 95% bootstrap CI (10,000 resamples)",
        ha="center",
        va="center",
        fontsize=8.5,
        color="#333333",
        transform=legend_ax.transAxes,
        bbox={"boxstyle": "round,pad=0.45", "facecolor": "#f7f7f7", "edgecolor": "#cccccc"},
    )

    fig.suptitle(
        "Paired CNOT Savings vs LightSABRE Online Across All (Spectrum, eps) Slices",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.945))
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return stats_cache


def plot_template_and_alpha_tradeoff(
    indexed: dict[tuple[str, float, int], dict[str, dict[int, dict[str, str]]]],
    out_path: Path,
) -> dict[str, dict[str, float]]:
    fig, (ax_left, ax_right) = plt.subplots(1, 2, figsize=(13.6, 5.3))
    fmt_thousands = mticker.FuncFormatter(lambda val, _: f"{int(round(val)):,}")

    # Left: per-test template breakdown derived directly from schur.swap_test.
    rows = []
    for name in TEMPLATE_ORDER:
        t = TEMPLATES[name]
        m = template_metrics(t)
        rows.append(
            {
                "name": name,
                "cnots": int(m["cnot_count"]),
                "cnot_depth": int(m["cnot_depth"]),
                "t_gates": t_gates(name),
                "extras": int(m["measurements"]) + int(m["resets"]) + int(m["conditioned"]),
            }
        )

    bar_specs = (
        ("cnots", "CNOTs", "#1f4e78"),
        ("cnot_depth", "CNOT depth", "#d95f02"),
        ("t_gates", "T gates", "#7570b3"),
        ("extras", "Meas + Reset + Cond", "#1b9e77"),
    )
    xs = np.arange(len(TEMPLATE_ORDER), dtype=float)
    width = 0.19
    for idx, (field, label, color) in enumerate(bar_specs):
        offset = (idx - 1.5) * width
        vals = [r[field] for r in rows]
        bars = ax_left.bar(xs + offset, vals, width=width, label=label, color=color, edgecolor="white", linewidth=0.5)
        for bar, val in zip(bars, vals):
            ax_left.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 0.5,
                str(val),
                ha="center",
                va="bottom",
                fontsize=7.5,
            )

    ax_left.set_xticks(xs)
    ax_left.set_xticklabels([name.replace("_", "\n", 1) for name in TEMPLATE_ORDER], fontsize=8.5)
    ax_left.set_ylim(0, 39)
    ax_left.set_ylabel("Count per executed SWAP test")
    ax_left.set_title("Per-Test Template Resource Footprint (schur.swap_test)")
    ax_left.grid(True, axis="y", linestyle=":", alpha=0.4)
    ax_left.legend(loc="upper right", frameon=True, framealpha=0.95)

    # Right: weighted cost at mixed, eps=0.1, n=10 across alpha in [0, 10].
    slice_map = indexed[("mixed", 0.1, 10)]
    alpha_grid = np.linspace(0.0, 10.0, 101)
    alpha_marks = np.array([0.0, 1.0, 5.0, 10.0])
    tradeoff_summary: dict[str, dict[str, float]] = {}

    for variant in FIG3_RIGHT_VARIANTS:
        style = VARIANT_STYLES[variant]
        base_cnot = _mean_field(slice_map[variant], "cnot_total")
        extra_ops = _mean_extras(slice_map[variant])
        tradeoff_summary[variant] = {
            "cnot_total": base_cnot,
            "extras": extra_ops,
            "alpha_0": base_cnot,
            "alpha_1": base_cnot + 1.0 * extra_ops,
            "alpha_5": base_cnot + 5.0 * extra_ops,
            "alpha_10": base_cnot + 10.0 * extra_ops,
        }
        ax_right.plot(
            alpha_grid,
            base_cnot + alpha_grid * extra_ops,
            label=style.label,
            color=style.color,
            linestyle=style.linestyle,
            linewidth=2.0,
            zorder=style.zorder,
        )
        ax_right.plot(
            alpha_marks,
            base_cnot + alpha_marks * extra_ops,
            linestyle="none",
            marker=style.marker,
            color=style.color,
            markersize=5.5,
            zorder=style.zorder + 1,
        )

    ax_right.set_xlim(-0.25, 10.25)
    ax_right.set_ylim(0, 105_000)
    ax_right.set_xticks([0, 1, 2, 4, 6, 8, 10])
    ax_right.yaxis.set_major_formatter(fmt_thousands)
    ax_right.set_xlabel("alpha (CNOT-equivalents per measurement, reset, or conditioned gate)")
    ax_right.set_ylabel("Mean weighted cost: CNOTs + alpha * (meas + reset + cond)")
    ax_right.set_title("Weighted-Cost Trade-Off (mixed, eps = 0.1, n = 10)")
    ax_right.grid(True, linestyle=":", alpha=0.4)
    ax_right.legend(loc="lower right", frameon=True, framealpha=0.95)

    # Zoomed inset near alpha in [0, 0.5] where MBU vs CM and teleport crossovers occur.
    axins = ax_right.inset_axes([0.07, 0.56, 0.36, 0.38])
    zoom_alphas = np.linspace(0.0, 0.5, 51)
    for variant in FIG3_RIGHT_VARIANTS:
        style = VARIANT_STYLES[variant]
        base_cnot = tradeoff_summary[variant]["cnot_total"]
        extra_ops = tradeoff_summary[variant]["extras"]
        axins.plot(
            zoom_alphas,
            base_cnot + zoom_alphas * extra_ops,
            color=style.color,
            linestyle=style.linestyle,
            linewidth=1.6,
        )
    axins.set_xlim(0.0, 0.5)
    axins.set_ylim(11_000, 16_200)
    axins.set_xticks([0.0, 0.25, 0.5])
    axins.yaxis.set_major_formatter(fmt_thousands)
    axins.tick_params(labelsize=7.5)
    axins.set_title("Low-alpha crossover", fontsize=8)
    axins.grid(True, linestyle=":", alpha=0.35)
    ax_right.indicate_inset_zoom(axins, edgecolor="#666666", alpha=0.7)

    fig.suptitle(
        "Template Primitives vs System-Level Measurement/Feedforward Cost",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.945))
    fig.savefig(out_path, dpi=DPI)
    plt.close(fig)
    return tradeoff_summary


def _print_summary(
    rows: list[dict[str, str]],
    indexed: dict[tuple[str, float, int], dict[str, dict[int, dict[str, str]]]],
    paired_stats: dict[tuple[str, float, int, str], dict[str, object]],
    tradeoff_summary: dict[str, dict[str, float]],
) -> None:
    print(f"Loaded {len(rows)} rows from {ABLATION_CSV}")
    print("\nTemplate metrics (schur.swap_test):")
    for name in TEMPLATE_ORDER:
        m = template_metrics(TEMPLATES[name])
        extras = int(m["measurements"]) + int(m["resets"]) + int(m["conditioned"])
        print(
            f"  {name:20s} cnots={m['cnot_count']:2d} cnot_depth={m['cnot_depth']:2d} "
            f"t_gates={t_gates(name):2d} meas+reset+cond={extras:2d}"
        )

    print("\nFigure 1 mean cnot_total by slice and n:")
    for spectrum, eps in FIG1_SLICES:
        print(f"  slice=({spectrum}, eps={eps}):")
        for n in NS:
            vals = {v: _mean_field(indexed[(spectrum, eps, n)][v], "cnot_total") for v in FIG1_VARIANTS}
            line = ", ".join(f"{v}={vals[v]:.1f}" for v in FIG1_VARIANTS)
            print(f"    n={n:2d}: {line}")

    print("\nFigure 2 paired Delta = C(ls_online_cm) - C(ours) with 95% bootstrap CI:")
    for spectrum, eps in FIG2_SLICES:
        print(f"  slice=({spectrum}, eps={eps}):")
        for n in NS:
            parts = []
            for v in FIG2_VARIANTS:
                st = paired_stats[(spectrum, eps, n, v)]
                parts.append(
                    f"{v}: {float(st['mean_delta']):.1f} "
                    f"[{float(st['ci_low']):.1f}, {float(st['ci_high']):.1f}] "
                    f"(rel={100.0 * float(st['rel_change']):+.1f}%, win={100.0 * float(st['win_rate']):.1f}%)"
                )
            print(f"    n={n:2d}: " + " | ".join(parts))

    print("\nFigure 3 weighted cost at mixed, eps=0.1, n=10:")
    for v in FIG3_RIGHT_VARIANTS:
        s = tradeoff_summary[v]
        print(
            f"  {v:20s} cnot={s['cnot_total']:8.1f} extras={s['extras']:7.1f} "
            f"alpha=0:{s['alpha_0']:8.1f} alpha=1:{s['alpha_1']:8.1f} "
            f"alpha=5:{s['alpha_5']:8.1f} alpha=10:{s['alpha_10']:8.1f}"
        )

    cm = tradeoff_summary["ours_cm_relabel"]
    mbu = tradeoff_summary["ours_mbu_relabel"]
    tp = tradeoff_summary["ours_mbu_teleport"]
    a_cm_mbu = (cm["cnot_total"] - mbu["cnot_total"]) / (mbu["extras"] - cm["extras"])
    a_mbu_tp = (mbu["cnot_total"] - tp["cnot_total"]) / (tp["extras"] - mbu["extras"])
    print(f"  crossover alpha(ours_cm_relabel vs ours_mbu_relabel) = {a_cm_mbu:.3f}")
    print(f"  crossover alpha(ours_mbu_relabel vs ours_mbu_teleport) = {a_mbu_tp:.3f}")
    assert not math.isnan(a_cm_mbu) and not math.isnan(a_mbu_tp)


def main() -> None:
    _configure_style()
    rows = load_ablation_rows()
    indexed = index_slices(rows)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    out1 = FIGURES_DIR / "v2_ablation_cnots_by_n.png"
    out2 = FIGURES_DIR / "v2_paired_delta_ci.png"
    out3 = FIGURES_DIR / "v2_template_and_alpha_tradeoff.png"

    plot_ablation_cnots_by_n(indexed, out1)
    paired_stats = plot_paired_delta_ci(indexed, out2)
    tradeoff_summary = plot_template_and_alpha_tradeoff(indexed, out3)

    _print_summary(rows, indexed, paired_stats, tradeoff_summary)
    print("\nWrote figures:")
    for path in (out1, out2, out3):
        print(f"  {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
