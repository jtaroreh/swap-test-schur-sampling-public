"""Compare all compiled SWAP-test templates and write results/v2/template_comparison.md.

    .venv/bin/python experiments/compare_templates.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

from schur.swap_test import TEMPLATES, metrics  # noqa: E402
from t_count import t_gates  # noqa: E402

CM_EXPECTED = {
    "cnot_count": 17,
    "cnot_depth": 9,
    "depth": 29,
    "t_count": 14,
    "measurements": 2,
    "resets": 2,
    "conditioned": 0,
    "ancillas": 2,
}


def collect_rows() -> list[dict[str, object]]:
    assert len(TEMPLATES) == 6, f"expected 6 templates, got {len(TEMPLATES)}"
    rows = []
    for name, t in TEMPLATES.items():
        m = dict(metrics(t))
        assert (m["cnot_count"], m["cnot_depth"]) == (t.cnot_count, t.cnot_depth), name
        m["name"] = name
        m["t_count"] = t_gates(name)
        m["in_place"] = t.final_roles == t.roles
        m["outcome_cbits"] = len(t.outcome_cbits)
        m["summary"] = t.summary
        rows.append(m)
    cm = next(r for r in rows if r["name"] == "cruz_murta_bell")
    for key, expected in CM_EXPECTED.items():
        assert cm[key] == expected, f"cruz_murta_bell {key}: expected {expected}, got {cm[key]}"
    return rows


def render_markdown(rows: list[dict[str, object]]) -> str:
    lines = [
        "# SWAP-test template comparison",
        "",
        "Written by `.venv/bin/python experiments/compare_templates.py` from `schur.swap_test.TEMPLATES`.",
        "",
        "| Template | CNOTs | CNOT depth | Total depth | 1Q gates | T-count | Measurements | Resets | Conditioned | Ancillas | Tile | In-place | Outcome cbits |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|",
    ]
    for r in rows:
        tile = f"{r['tile'][0]}x{r['tile'][1]}"
        in_place = "yes" if r["in_place"] else "no"
        lines.append(
            f"| `{r['name']}` | {r['cnot_count']} | {r['cnot_depth']} | {r['depth']} | "
            f"{r['single_qubit']} | {r['t_count']} | {r['measurements']} | {r['resets']} | "
            f"{r['conditioned']} | {r['ancillas']} | {tile} | {in_place} | {r['outcome_cbits']} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    rows = collect_rows()
    text = render_markdown(rows)
    out = ROOT / "results" / "v2" / "template_comparison.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
