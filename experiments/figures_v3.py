"""Generate publication-grade 300-dpi v3 figures from results/v3 CSV files."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "experiments"))

from analyze_v3 import (
    ABLATION_CSV,
    ALL_NS,
    RNG_SEED,
    SUITE1_NS,
    TELEMETRY_CSV,
    alpha_crossover,
    filter_keys,
    interaction_stats,
    load_ablation,
    load_telemetry,
    mean_metric,
    ols_loglog,
    paired_stats,
)

FIGURES_DIR = ROOT / "results" / "v3" / "figures"
DPI = 300

OKABE_ITO = {
    "black": "#111111",
    "orange": "#E69F00",
    "sky": "#56B4E9",
    "green": "#009E73",
    "yellow": "#F0E442",
    "blue": "#0072B2",
    "vermilion": "#D55E00",
    "purple": "#CC79A7",
    "gray": "#6E7781",
}

SPECTRA = ("mixed", "uniform", "near_pure", "pure")
SPECTRUM_DISPLAY = {
    "mixed": "mixed\n(0.6,0.3,0.1)",
    "uniform": "uniform\n(1/3,1/3,1/3)",
    "near_pure": "near_pure\n(0.98,0.01,0.01)",
    "pure": "pure\n(1,0,0)",
}


def configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.5,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
            "xtick.labelsize": 8.5,
            "ytick.labelsize": 8.5,
            "legend.fontsize": 7.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": "--",
            "grid.linewidth": 0.6,
            "savefig.facecolor": "white",
            "figure.facecolor": "white",
        }
    )


def save_fig(fig: plt.Figure, name: str) -> Path:
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    out = FIGURES_DIR / name
    fig.savefig(out, dpi=DPI, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)
    os.chmod(out, 0o644)
    return out


def make_fig1(by_variant: dict, s1_keys: list, s1_mixed_01: list) -> Path:
    rng = np.random.default_rng(RNG_SEED)
    effects = [
        ("relabel | moves (CM)", paired_stats(by_variant, "ours_cm_00_m1", "ours_cm_10_m1", "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["blue"]),
        ("relabel | no moves (CM)", paired_stats(by_variant, "ours_cm_00_m0", "ours_cm_10_m0", "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["blue"]),
        ("relabel | line_up, moves (CM)", paired_stats(by_variant, "ours_cm_01_m1", "ours_cm_11_m1", "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["blue"]),
        ("relabel | moves (MBU, mixed 0.1)", paired_stats(by_variant, "ours_mbu_00_m1", "ours_mbu_10_m1", "cnot_routing_3cx", s1_mixed_01, rng), OKABE_ITO["green"]),
        ("line_up | no relabel (CM)", paired_stats(by_variant, "ours_cm_00_m1", "ours_cm_01_m1", "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["sky"]),
        ("line_up | relabel (CM)", paired_stats(by_variant, "ours_cm_10_m1", "ours_cm_11_m1", "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["sky"]),
        ("moves | no relabel (CM)", paired_stats(by_variant, "ours_cm_00_m0", "ours_cm_00_m1", "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["orange"]),
        ("relabel × line_up interaction", interaction_stats(by_variant, "cnot_routing_3cx", s1_keys, rng), OKABE_ITO["vermilion"]),
    ]

    fig, (ax_a, ax_b) = plt.subplots(
        1, 2, figsize=(13.0, 5.2), gridspec_kw={"width_ratios": [1.18, 1.0]}
    )

    y_pos = np.arange(len(effects))[::-1]
    means = np.array([e[1]["delta"] for e in effects])
    err_lo = np.array([e[1]["delta"] - e[1]["lo"] for e in effects])
    err_hi = np.array([e[1]["hi"] - e[1]["delta"] for e in effects])
    colors = [e[2] for e in effects]

    ax_a.barh(
        y_pos,
        means,
        color=colors,
        alpha=0.9,
        edgecolor="#222222",
        linewidth=0.6,
        height=0.66,
        zorder=3,
    )
    ax_a.errorbar(
        means,
        y_pos,
        xerr=[err_lo, err_hi],
        fmt="none",
        ecolor="#111111",
        elinewidth=1.2,
        capsize=3.2,
        zorder=4,
    )
    ax_a.axvline(0.0, color="#222222", linewidth=0.9, zorder=2)
    ax_a.set_yticks(y_pos)
    ax_a.set_yticklabels([e[0] for e in effects])
    ax_a.set_xlim(-560, 1270)
    ax_a.set_xlabel("Routing CNOT savings Δ (A − B, 95% paired bootstrap CI)")
    ax_a.set_title("A. Suite 1 Factorial & Interaction Effects (N=600)")
    ax_a.grid(axis="y", visible=False)

    for y, e in zip(y_pos, effects):
        st = e[1]
        if st["delta"] >= 0:
            ax_a.text(
                st["hi"] + 20,
                y,
                f"{st['delta']:+.0f}",
                va="center",
                ha="left",
                fontsize=7.9,
                color="#111111",
            )
        else:
            ax_a.text(
                st["lo"] - 20,
                y,
                f"{st['delta']:+.0f}",
                va="center",
                ha="right",
                fontsize=7.9,
                color="#111111",
            )

    ax_a.text(
        0.98,
        0.04,
        "Interaction < 0: synergy\n(line_up amplifies relabel)",
        transform=ax_a.transAxes,
        fontsize=7.4,
        color=OKABE_ITO["vermilion"],
        va="bottom",
        ha="right",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#dddddd", "alpha": 0.94},
    )

    series = [
        ("LeaveInPlace (3cx)", "ours_cm_00_m1", "ours_cm_10_m1", "cnot_routing_3cx", OKABE_ITO["blue"]),
        ("LightSabreRelabel (3cx)", "ls_online_cm_t8_s0", "ls_online_cm_relabel", "cnot_routing_3cx", OKABE_ITO["vermilion"]),
        ("LightSabreRelabel (2cx)", "ls_online_cm_t8_s0", "ls_online_cm_relabel", "cnot_routing_2cx", OKABE_ITO["orange"]),
        ("LightSabreRelabel (02cx)", "ls_online_cm_t8_s0", "ls_online_cm_relabel", "cnot_routing_02cx", OKABE_ITO["purple"]),
    ]

    x = np.arange(len(SPECTRA))
    width = 0.19
    offsets = np.linspace(-1.5 * width, 1.5 * width, len(series))
    max_hi = 0.0
    min_lo = 0.0
    for idx, (label, va, vb, metric, color) in enumerate(series):
        vals, elo, ehi = [], [], []
        for sp in SPECTRA:
            ks = filter_keys(s1_keys, spectrum=sp, eps=0.1)
            st = paired_stats(by_variant, va, vb, metric, ks, rng)
            vals.append(st["delta"])
            elo.append(st["delta"] - st["lo"])
            ehi.append(st["hi"] - st["delta"])
            max_hi = max(max_hi, st["hi"])
            min_lo = min(min_lo, st["lo"])
        ax_b.bar(
            x + offsets[idx],
            vals,
            width=width,
            color=color,
            alpha=0.9,
            edgecolor="#222222",
            linewidth=0.55,
            label=label,
            zorder=3,
        )
        ax_b.errorbar(
            x + offsets[idx],
            vals,
            yerr=[elo, ehi],
            fmt="none",
            ecolor="#111111",
            elinewidth=1.0,
            capsize=2.3,
            zorder=4,
        )

    ax_b.axhline(0.0, color="#222222", linewidth=0.9, zorder=2)
    ax_b.set_xticks(x)
    ax_b.set_xticklabels([SPECTRUM_DISPLAY[s] for s in SPECTRA], fontsize=8.0)
    ax_b.set_ylim(min(min_lo - 45, -45), max_hi + 95)
    ax_b.set_ylabel("Routing CNOT savings from relabel (A − B)")
    ax_b.set_title("B. Cross-Router Relabel Transfer (ε=0.1, N=120/spectrum)")
    ax_b.grid(axis="x", visible=False)
    ax_b.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.94, edgecolor="#cccccc")

    fig.subplots_adjust(wspace=0.28)
    return save_fig(fig, "fig1_factorial_and_transfer.png")


def make_fig2(by_variant: dict, all_keys: list) -> Path:
    specs = [
        ("ls_online_cm_t8_s0", "cnot_routing_3cx", "cnot_total_3cx", "ls_online_cm_t8_s0 (3cx)", OKABE_ITO["blue"], "o", "-"),
        ("ls_online_cm_t8_s0", "cnot_routing_2cx", "cnot_total_2cx", "ls_online_cm_t8_s0 (2cx)", OKABE_ITO["sky"], "^", "--"),
        ("ls_online_cm_relabel", "cnot_routing_3cx", "cnot_total_3cx", "ls_online_cm_relabel (3cx)", OKABE_ITO["orange"], "s", "-"),
        ("ls_offline_cm_t8", "cnot_routing_3cx", "cnot_total_3cx", "ls_offline_cm_t8 (3cx)", OKABE_ITO["black"], "X", ":"),
        ("ours_cm_11_m1", "cnot_routing_3cx", "cnot_total_3cx", "ours_cm_11_m1", OKABE_ITO["vermilion"], "D", "-"),
        ("ours_mbu_11_m1", "cnot_routing_3cx", "cnot_total_3cx", "ours_mbu_11_m1", OKABE_ITO["green"], "v", "-"),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.6), sharex=True)
    row_spectra = ("mixed", "pure")
    col_info = (
        ("Routing CNOTs (log scale)", 1),
        ("Total CNOTs (log scale)", 2),
    )

    for r_idx, spectrum in enumerate(row_spectra):
        for c_idx, (ylabel, metric_idx) in enumerate(col_info):
            ax = axes[r_idx, c_idx]
            y_min, y_max = float("inf"), 0.0
            for var, r_met, t_met, base_label, color, marker, ls in specs:
                metric = r_met if metric_idx == 1 else t_met
                ys = [
                    mean_metric(
                        by_variant,
                        var,
                        filter_keys(all_keys, spectrum=spectrum, eps=0.1, n=n),
                        metric,
                    )
                    for n in ALL_NS
                ]
                slope, _, _ = ols_loglog(ALL_NS, ys)
                y_min = min(y_min, min(ys))
                y_max = max(y_max, max(ys))
                ax.loglog(
                    ALL_NS,
                    ys,
                    color=color,
                    marker=marker,
                    linestyle=ls,
                    linewidth=1.7,
                    markersize=5.2,
                    label=f"{base_label} (b={slope:.2f})",
                    zorder=4,
                )

            ax.axvline(10.5, color="#555555", linestyle="--", linewidth=1.0, zorder=2)
            ax.set_ylim(y_min * 0.78, y_max * 1.48)
            ax.text(
                6.4,
                y_max * 1.24,
                "Exact faithful",
                ha="center",
                va="center",
                fontsize=7.9,
                color="#444444",
                fontweight="bold",
            )
            ax.text(
                18.5,
                y_max * 1.24,
                "Validated model",
                ha="center",
                va="center",
                fontsize=7.9,
                color="#444444",
                fontweight="bold",
            )
            ax.set_xticks(list(ALL_NS))
            ax.get_xaxis().set_major_formatter(mticker.ScalarFormatter())
            ax.get_xaxis().set_minor_formatter(mticker.NullFormatter())
            ax.set_xlim(3.6, 35.5)
            ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
            ax.set_ylabel(ylabel)
            col_title = "Routing CNOTs" if metric_idx == 1 else "Total CNOTs"
            ax.set_title(f"{spectrum}, ε=0.1: {col_title}")
            if r_idx == 1:
                ax.set_xlabel("Input copies n (log scale)")
            ax.legend(
                loc="lower right",
                frameon=True,
                facecolor="white",
                framealpha=0.92,
                edgecolor="#cccccc",
                fontsize=7.3,
            )

    fig.subplots_adjust(hspace=0.22, wspace=0.24)
    return save_fig(fig, "fig2_scaling_n4_to_n32.png")


def make_fig3(trows: list[dict]) -> Path:
    def grp(spectrum: str, variant: str) -> list[dict]:
        return [
            r
            for r in trows
            if r["suite"] == 1
            and abs(r["eps"] - 0.1) < 1e-12
            and r["spectrum"] == spectrum
            and r["variant"] == variant
        ]

    fig, (ax_a, ax_b, ax_c) = plt.subplots(1, 3, figsize=(15.0, 4.7))
    x = np.arange(len(SPECTRA))
    short_labels = [SPECTRUM_DISPLAY[s] for s in SPECTRA]

    w_a = 0.25
    opp_vals = [
        float(np.mean([r["relabel_opportunities_total"] / r["swap_test_count"] for r in grp(sp, "ours_cm_11_m1")]))
        for sp in SPECTRA
    ]
    acc_ours = [
        float(np.mean([r["relabel_accepted_total"] / r["swap_test_count"] for r in grp(sp, "ours_cm_11_m1")]))
        for sp in SPECTRA
    ]
    acc_ls = [
        float(np.mean([r["relabel_accepted_total"] / r["swap_test_count"] for r in grp(sp, "ls_online_cm_relabel")]))
        for sp in SPECTRA
    ]
    b1 = ax_a.bar(x - w_a, opp_vals, width=w_a, color=OKABE_ITO["gray"], alpha=0.82, edgecolor="#222222", linewidth=0.55, label="opp / test (shared)", zorder=3)
    b2 = ax_a.bar(x, acc_ours, width=w_a, color=OKABE_ITO["blue"], alpha=0.92, edgecolor="#222222", linewidth=0.55, label="acc / test (ours_cm_11_m1)", zorder=3)
    b3 = ax_a.bar(x + w_a, acc_ls, width=w_a, color=OKABE_ITO["orange"], alpha=0.92, edgecolor="#222222", linewidth=0.55, label="acc / test (ls_online_cm_relabel)", zorder=3)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax_a.text(bar.get_x() + bar.get_width() / 2, h + 0.018, f"{h:.2f}", ha="center", va="bottom", fontsize=6.4, rotation=0)
    ax_a.set_xticks(x)
    ax_a.set_xticklabels(short_labels, fontsize=7.4)
    ax_a.set_ylim(0, 1.38)
    ax_a.set_ylabel("Fraction of SWAP tests")
    ax_a.set_title("A. Relabel Opportunity & Acceptance")
    ax_a.grid(axis="x", visible=False)
    ax_a.legend(loc="upper center", bbox_to_anchor=(0.5, 0.99), fontsize=7.0, frameon=True, facecolor="white", framealpha=0.94, edgecolor="#cccccc")

    w_b = 0.34
    offsets_b = (-w_b / 2 - 0.015, w_b / 2 + 0.015)
    phase_meta = (
        ("cnot_saved_immediate_grow_k1", "grow_k1 (k=1)", OKABE_ITO["sky"]),
        ("cnot_saved_immediate_certify", "certify (k=2)", OKABE_ITO["blue"]),
        ("cnot_saved_immediate_recover", "recover (k=2)", OKABE_ITO["vermilion"]),
    )
    router_meta = (
        ("ours_cm_11_m1", "ours_cm_11_m1", ""),
        ("ls_online_cm_relabel", "ls_online_cm_relabel", "///"),
    )
    unknown_sum = sum(
        r["cnot_saved_immediate_unknown"]
        for sp in SPECTRA
        for variant, _, _ in router_meta
        for r in grp(sp, variant)
    )
    if unknown_sum != 0:
        raise ValueError(f"unexpected non-zero cnot_saved_immediate_unknown sum: {unknown_sum}")
    for r_idx, (variant, _, hatch) in enumerate(router_meta):
        bottoms = np.zeros(len(SPECTRA))
        for col, _, color in phase_meta:
            vals = []
            for sp in SPECTRA:
                rows = grp(sp, variant)
                tests = sum(r["swap_test_count"] for r in rows)
                vals.append(sum(r[col] for r in rows) / tests)
            arr = np.array(vals)
            ax_b.bar(
                x + offsets_b[r_idx],
                arr,
                bottom=bottoms,
                width=w_b,
                color=color,
                hatch=hatch,
                alpha=0.92,
                edgecolor="#222222",
                linewidth=0.55,
                zorder=3,
            )
            bottoms += arr
        for xi, tot in zip(x + offsets_b[r_idx], bottoms):
            ax_b.text(xi, tot + 0.07, f"{tot:.2f}", ha="center", va="bottom", fontsize=6.6)

    phase_handles = [Patch(facecolor=c, edgecolor="#222222", label=lbl) for _, lbl, c in phase_meta]
    router_handles = [
        Patch(facecolor="#eeeeee", edgecolor="#222222", hatch="", label="Left: ours_cm_11_m1"),
        Patch(facecolor="#eeeeee", edgecolor="#222222", hatch="///", label="Right: ls_online_cm_relabel"),
    ]
    ax_b.set_xticks(x)
    ax_b.set_xticklabels(short_labels, fontsize=7.4)
    ax_b.set_ylim(0, 4.35)
    ax_b.set_ylabel("Immediate CNOTs saved / test")
    ax_b.set_title("B. Immediate Savings by Phase")
    ax_b.grid(axis="x", visible=False)
    ax_b.legend(handles=phase_handles + router_handles, loc="upper right", fontsize=6.8, frameon=True, facecolor="white", framealpha=0.92, edgecolor="#cccccc")

    w_c = 0.34
    active_vals = [float(np.mean([r["mean_active_fresh"] for r in grp(sp, "ours_cm_11_m1")])) for sp in SPECTRA]
    life_vals = [float(np.mean([r["lifetime_mean"] for r in grp(sp, "ours_cm_11_m1")])) for sp in SPECTRA]
    bc1 = ax_c.bar(x - w_c / 2, active_vals, width=w_c, color=OKABE_ITO["green"], alpha=0.9, edgecolor="#222222", linewidth=0.55, label="mean active fresh pairs |F_t|", zorder=3)
    bc2 = ax_c.bar(x + w_c / 2, life_vals, width=w_c, color=OKABE_ITO["purple"], alpha=0.9, edgecolor="#222222", linewidth=0.55, label="mean lifetime (unrelated tests)", zorder=3)
    for bars in (bc1, bc2):
        for bar in bars:
            h = bar.get_height()
            ax_c.text(bar.get_x() + bar.get_width() / 2, h + 0.03, f"{h:.2f}", ha="center", va="bottom", fontsize=7.0)
    ax_c.set_xticks(x)
    ax_c.set_xticklabels(short_labels, fontsize=7.4)
    ax_c.set_ylim(0, 1.72)
    ax_c.set_ylabel("Count (shared trace stream)")
    ax_c.set_title("C. Active Fresh Pairs & Mean Lifetime")
    ax_c.grid(axis="x", visible=False)
    ax_c.legend(loc="upper right", fontsize=7.2, frameon=True, facecolor="white", framealpha=0.92, edgecolor="#cccccc")

    fig.subplots_adjust(wspace=0.28)
    return save_fig(fig, "fig3_mechanism_telemetry.png")


def make_fig4(by_variant: dict, s1_mixed_01: list) -> Path:
    fig, (ax_a, ax_b) = plt.subplots(
        1, 2, figsize=(12.8, 5.0), gridspec_kw={"width_ratios": [1.22, 1.0]}
    )

    alphas = np.linspace(0.0, 10.0, 201)
    series = [
        ("ours_cm_11_m1", "ours_cm_11_m1 (CM)", OKABE_ITO["vermilion"], "-", 2.0),
        ("ours_mbu_11_m1", "ours_mbu_11_m1 (MBU)", OKABE_ITO["green"], "-", 2.0),
        ("ls_online_cm_t8_s0", "ls_online_cm_t8_s0 (3cx)", OKABE_ITO["blue"], "--", 1.7),
        ("ls_online_cm_relabel", "ls_online_cm_relabel (3cx)", OKABE_ITO["orange"], "-.", 1.7),
        ("ls_offline_cm_t8", "ls_offline_cm_t8 (3cx)", OKABE_ITO["black"], ":", 1.8),
    ]

    for var, label, color, ls, lw in series:
        c_tot = mean_metric(by_variant, var, s1_mixed_01, "cnot_total")
        oh = mean_metric(by_variant, var, s1_mixed_01, "overhead_count")
        ax_a.plot(alphas, c_tot + alphas * oh, color=color, linestyle=ls, linewidth=lw, label=label, zorder=3)

    ax_cm_mbu, _, _ = alpha_crossover(by_variant, s1_mixed_01, "ours_cm_11_m1", "ours_mbu_11_m1")
    ax_ls_mbu, _, _ = alpha_crossover(by_variant, s1_mixed_01, "ls_online_cm_t8_s0", "ours_mbu_11_m1")
    y_cm_mbu = mean_metric(by_variant, "ours_cm_11_m1", s1_mixed_01, "cnot_total") + ax_cm_mbu * mean_metric(by_variant, "ours_cm_11_m1", s1_mixed_01, "overhead_count")
    y_ls_mbu = mean_metric(by_variant, "ls_online_cm_t8_s0", s1_mixed_01, "cnot_total") + ax_ls_mbu * mean_metric(by_variant, "ls_online_cm_t8_s0", s1_mixed_01, "overhead_count")

    ax_a.axvline(ax_cm_mbu, color=OKABE_ITO["vermilion"], linestyle=":", linewidth=1.0, alpha=0.8)
    ax_a.set_xlim(0, 10)
    ax_a.set_ylim(4500, 56000)
    ax_a.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax_a.set_xlabel("Measurement / reset / feedforward weight α")
    ax_a.set_ylabel("Weighted cost: CNOT + α·(meas + reset + ff)")
    ax_a.set_title("A. Weighted-Cost Tradeoff (mixed, ε=0.1, N=120)")
    ax_a.legend(
        loc="lower right",
        bbox_to_anchor=(0.99, 0.01),
        ncol=1,
        frameon=True,
        facecolor="white",
        framealpha=0.94,
        edgecolor="#cccccc",
        fontsize=6.9,
    )

    inset = ax_a.inset_axes([0.10, 0.52, 0.43, 0.40])
    a_zoom = np.linspace(0.0, 0.85, 171)
    for var, _, color, ls, lw in series:
        c_tot = mean_metric(by_variant, var, s1_mixed_01, "cnot_total")
        oh = mean_metric(by_variant, var, s1_mixed_01, "overhead_count")
        inset.plot(a_zoom, c_tot + a_zoom * oh, color=color, linestyle=ls, linewidth=lw * 0.9, zorder=3)
    inset.scatter([ax_cm_mbu], [y_cm_mbu], color=OKABE_ITO["vermilion"], s=34, zorder=5, edgecolor="#111111", linewidth=0.5)
    inset.scatter([ax_ls_mbu], [y_ls_mbu], color=OKABE_ITO["blue"], s=34, zorder=5, edgecolor="#111111", linewidth=0.5)
    inset.annotate(
        f"CM×MBU\nα={ax_cm_mbu:.2f}",
        xy=(ax_cm_mbu, y_cm_mbu),
        xytext=(0.04, 9950),
        fontsize=6.7,
        color=OKABE_ITO["vermilion"],
        arrowprops={"arrowstyle": "->", "color": OKABE_ITO["vermilion"], "lw": 0.8},
    )
    inset.annotate(
        f"LS×MBU\nα={ax_ls_mbu:.2f}",
        xy=(ax_ls_mbu, y_ls_mbu),
        xytext=(0.47, 7450),
        fontsize=6.7,
        color=OKABE_ITO["blue"],
        arrowprops={"arrowstyle": "->", "color": OKABE_ITO["blue"], "lw": 0.8},
    )
    inset.set_xlim(0.0, 0.85)
    inset.set_ylim(7000, 11100)
    inset.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8])
    inset.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    inset.tick_params(labelsize=6.6)
    inset.set_title("Zoom: α ∈ [0, 0.85]", fontsize=7.2, pad=3)
    inset.grid(alpha=0.25, linestyle="--", linewidth=0.5)

    x_n = np.arange(len(SUITE1_NS))
    w = 0.34
    t_cm = [
        mean_metric(by_variant, "ours_cm_11_m1", filter_keys(s1_mixed_01, n=n), "t_count")
        for n in SUITE1_NS
    ]
    t_mbu = [
        mean_metric(by_variant, "ours_mbu_11_m1", filter_keys(s1_mixed_01, n=n), "t_count")
        for n in SUITE1_NS
    ]
    bars_cm = ax_b.bar(x_n - w / 2, t_cm, width=w, color=OKABE_ITO["vermilion"], alpha=0.9, edgecolor="#222222", linewidth=0.6, label="cruz_murta_bell (14 T/test)", zorder=3)
    bars_mbu = ax_b.bar(x_n + w / 2, t_mbu, width=w, color=OKABE_ITO["green"], alpha=0.9, edgecolor="#222222", linewidth=0.6, label="parity_mbu_aligned (8 T/test)", zorder=3)
    for bars in (bars_cm, bars_mbu):
        for bar in bars:
            h = bar.get_height()
            ax_b.text(bar.get_x() + bar.get_width() / 2, h + 130, f"{h:,.0f}", ha="center", va="bottom", fontsize=7.2)

    pct_drop = 100.0 * (np.mean(t_cm) - np.mean(t_mbu)) / np.mean(t_cm)
    ax_b.text(
        0.04,
        0.79,
        f"MBU cuts T-count by {pct_drop:.1f}%",
        transform=ax_b.transAxes,
        fontsize=8.2,
        color=OKABE_ITO["green"],
        fontweight="bold",
        bbox={"boxstyle": "round,pad=0.25", "facecolor": "white", "edgecolor": "#dddddd", "alpha": 0.92},
    )
    ax_b.set_xticks(x_n)
    ax_b.set_xticklabels([f"n={n}" for n in SUITE1_NS])
    ax_b.set_ylim(0, max(t_cm) * 1.18)
    ax_b.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax_b.set_xlabel("Input copies n")
    ax_b.set_ylabel("Mean T-count per run")
    ax_b.set_title("B. T-Count by n (mixed, ε=0.1, N=30/n)")
    ax_b.grid(axis="x", visible=False)
    ax_b.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.94, edgecolor="#cccccc")

    fig.subplots_adjust(wspace=0.24)
    return save_fig(fig, "fig4_pareto_alpha_and_tcount.png")


def main() -> None:
    configure_style()
    _, by_variant = load_ablation(ABLATION_CSV)
    trows = load_telemetry(TELEMETRY_CSV)
    all_keys = sorted(by_variant["ours_cm_11_m1"].keys())
    s1_keys = filter_keys(all_keys, suite=1)
    s1_mixed_01 = filter_keys(s1_keys, spectrum="mixed", eps=0.1)

    outputs = [
        make_fig1(by_variant, s1_keys, s1_mixed_01),
        make_fig2(by_variant, all_keys),
        make_fig3(trows),
        make_fig4(by_variant, s1_mixed_01),
    ]
    for path in outputs:
        print(f"Wrote {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
