"""T gates per SWAP-test template and per benchmark run.

    .venv/bin/python experiments/t_count.py

Counts the T and T-dagger gates of every compiled template, with each fixed Ry(+-pi/4) as one
T (src/schur/gates.py), and multiplies by the mean number of executed SWAP tests in
results/<variant>.csv (plus results/v2/ablation.csv when present). Routing macros use CNOTs,
Hadamards, measurements, resets, and Pauli corrections, so routing adds no T gate. Writes
results/v2/t_count.md.
"""
from __future__ import annotations

import csv
import statistics
import sys
from pathlib import Path

_EXP_DIR = Path(__file__).resolve().parent
if str(_EXP_DIR) not in sys.path:
    sys.path.insert(0, str(_EXP_DIR))

from final_report import RESULTS, primary_means  # noqa: E402
from schur.swap_test import TEMPLATES  # noqa: E402

T_GATES = {"t", "tdg", "ry_pi4", "ry_mpi4"}
ROWS = [
    ("baseline_static", "fredkin_naive"),
    ("skip_naive", "fredkin_naive"),
    ("stack_a5_fredkin", "fredkin_naive"),
    ("stack_a6_margolus", "parity_margolus"),
    ("stack_a6", "parity_mbu_aligned"),
]


def t_gates(template: str) -> int:
    return sum(g.name in T_GATES for layer in TEMPLATES[template].layers for g in layer)


def _v2_ablation_by_n(variant: str) -> dict[int, float]:
    path = RESULTS / "v2" / "ablation.csv"
    if not path.exists():
        return {}
    by_n: dict[int, list[float]] = {}
    with open(path) as fh:
        for r in csv.DictReader(fh):
            if r.get("variant") == variant and r.get("spectrum") == "mixed" and float(r.get("eps", 0)) == 0.1:
                by_n.setdefault(int(r["n"]), []).append(float(r["swap_test_count"]))
    return {n: statistics.fmean(vals) for n, vals in sorted(by_n.items())}


def main():
    assert t_gates("cruz_murta_bell") == 14
    lines = [
        "# T gates (a second metric, not the project's primary one)",
        "",
        "Written by `.venv/bin/python experiments/t_count.py`. Template counts are **measured** from",
        "`src/schur/swap_test.py`. Per-run values are **measured** test counts times template counts.",
        "Routing uses no T gate, so this metric does not see it.",
        "",
        "| Template | T gates per test |",
        "|---|---|",
        *(f"| `{name}` | {t_gates(name)} |" for name in TEMPLATES),
        "",
        "## Legacy v1 primary suite (`mode=\"legacy\"`, n in {6, 8, 10}, 24 traces)",
        "",
        "| Variant | Template | Mean executed tests | Mean T gates per run | vs specialized baseline |",
        "|---|---|---|---|---|",
    ]
    special = primary_means("skip_naive")["swap_test_count"] * t_gates("fredkin_naive")
    for variant, template in ROWS:
        tests = primary_means(variant)["swap_test_count"]
        total = tests * t_gates(template)
        lines.append(f"| `{variant}` | `{template}` | {tests:,.1f} | {total:,.1f} | {100 * (total / special - 1):+.1f}% |")

    cm_by_n = _v2_ablation_by_n("ours_cm_relabel")
    mbu_by_n = _v2_ablation_by_n("ours_mbu_relabel")
    if cm_by_n and mbu_by_n:
        lines += [
            "",
            "## Faithful v2 suite (`mode=\"faithful\"`, spectrum=(0.6, 0.3, 0.1), eps=0.1, 30 traces per n)",
            "",
            "| n | Mean executed tests | `ours_cm_relabel` (`cruz_murta_bell`, 14 T/test) | `ours_mbu_relabel` (`parity_mbu_aligned`, 8 T/test) | MBU vs CM |",
            "|---:|---:|---:|---:|---:|",
        ]
        for n in sorted(cm_by_n):
            tests = cm_by_n[n]
            t_cm = tests * t_gates("cruz_murta_bell")
            t_mbu = mbu_by_n[n] * t_gates("parity_mbu_aligned")
            lines.append(f"| {n} | {tests:,.1f} | {t_cm:,.1f} | {t_mbu:,.1f} | {100 * (t_mbu / t_cm - 1):+.1f}% |")

    out = RESULTS / "v2" / "t_count.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
