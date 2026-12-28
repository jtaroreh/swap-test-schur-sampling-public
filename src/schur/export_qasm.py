"""OpenQASM 3.0 exporter and pure-Python round-trip parser for SWAP-test templates."""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Optional

from .swap_test import TEMPLATES, Template, metrics
from .types import Gate, Site

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = ROOT / "artifacts" / "circuits"

T_GATES = frozenset({"t", "tdg", "ry_pi4", "ry_mpi4"})
STDGATES = frozenset({"x", "y", "z", "h", "s", "sdg", "t", "tdg", "sx", "cx"})
BUILTIN_OPS = frozenset({"measure", "reset"})

# Circuit-order decompositions (first-to-last) with exact global phase 1 vs schur.gates.GATES.
CUSTOM_GATES: dict[str, tuple[str, ...]] = {
    "sxdg": ("h", "sdg", "h"),
    "ry_pi4": ("sdg", "h", "t", "h", "s"),
    "ry_mpi4": ("sdg", "h", "tdg", "h", "s"),
}

ParsedOp = tuple[str, tuple[int, ...], Optional[int], tuple[int, ...]]

_ROLE_COMMENT_RE = re.compile(
    r"^//\s*q\[(\d+)\]:\s*role=([A-Za-z0-9_]+),\s*initial=\((-?\d+),\s*(-?\d+)\),\s*final=\((-?\d+),\s*(-?\d+)\)\s*$"
)
_GATE_HEADER_RE = re.compile(r"^gate\s+([A-Za-z_]\w*)\b")
_QREG_RE = re.compile(r"^qubit\[(\d+)\]\s+[A-Za-z_]\w*\s*$")
_CREG_RE = re.compile(r"^bit\[(\d+)\]\s+[A-Za-z_]\w*\s*$")
_MEAS_RE = re.compile(r"^c\[(\d+)\]\s*=\s*measure\s+q\[(\d+)\]\s*$")
_RESET_RE = re.compile(r"^reset\s+q\[(\d+)\]\s*$")
_CX_RE = re.compile(r"^cx\s+q\[(\d+)\]\s*,\s*q\[(\d+)\]\s*$")
_ONEQ_RE = re.compile(r"^([A-Za-z_]\w*)\s+q\[(\d+)\]\s*$")
_IF_RE = re.compile(r"^if\s*\(([^)]+)\)\s*\{(.*)\}\s*$", re.DOTALL)


def _format_gate(g: Gate, idx: dict[Site, int]) -> str:
    if g.name == "measure":
        stmt = f"c[{g.cbit}] = measure q[{idx[g.sites[0]]}];"
    elif g.name == "reset":
        stmt = f"reset q[{idx[g.sites[0]]}];"
    elif g.name == "cx":
        stmt = f"cx q[{idx[g.sites[0]]}], q[{idx[g.sites[1]]}];"
    else:
        stmt = f"{g.name} q[{idx[g.sites[0]]}];"
    if not g.condition:
        return stmt
    cond = " ^ ".join(f"c[{c}]" for c in g.condition)
    return f"if ({cond}) {{ {stmt} }}"


def export_template(t: Template) -> str:
    """Serialize a compiled Template to self-contained OpenQASM 3.0."""
    sites = sorted(t.roles.values())
    idx = {s: k for k, s in enumerate(sites)}
    site_to_role = {s: r for r, s in t.roles.items()}
    gates = [g for layer in t.layers for g in layer]
    m = metrics(t)
    t_count = sum(g.name in T_GATES for g in gates)
    cbits = [g.cbit for g in gates if g.cbit is not None]
    num_cbits = 1 + max(cbits, default=-1)
    used_names = {g.name for g in gates}
    unknown = used_names - STDGATES - BUILTIN_OPS - set(CUSTOM_GATES)
    if unknown:
        raise ValueError(f"Unsupported gate(s) for OpenQASM 3.0 export: {sorted(unknown)}")

    tile_r, tile_c = m["tile"]
    outcome_expr = " ^ ".join(f"c[{c}]" for c in t.outcome_cbits)
    lines = [
        f"// Template: {t.name}",
        (
            f"// Metrics: cnot_count={m['cnot_count']}, cnot_depth={m['cnot_depth']}, "
            f"depth={m['depth']}, t_count={t_count}, measurements={m['measurements']}, "
            f"resets={m['resets']}, conditioned={m['conditioned']}, tile={tile_r}x{tile_c}"
        ),
        "// Qubits:",
    ]
    for q_idx, site in enumerate(sites):
        role = site_to_role[site]
        final_site = t.final_roles[role]
        lines.append(f"//   q[{q_idx}]: role={role}, initial={site}, final={final_site}")
    lines.append(f"// Outcome: {outcome_expr}")
    lines.extend(["", "OPENQASM 3.0;", 'include "stdgates.inc";'])

    custom_defs = [
        f"gate {name} _q {{ {' '.join(f'{op} _q;' for op in CUSTOM_GATES[name])} }}"
        for name in CUSTOM_GATES
        if name in used_names
    ]
    if custom_defs:
        lines.append("")
        lines.extend(custom_defs)

    lines.append("")
    lines.append(f"qubit[{len(sites)}] q;")
    if num_cbits > 0:
        lines.append(f"bit[{num_cbits}] c;")

    for layer_idx, layer in enumerate(t.layers):
        lines.append("")
        lines.append(f"// layer {layer_idx}")
        for g in layer:
            lines.append(_format_gate(g, idx))

    return "\n".join(lines) + "\n"


def _parse_stmt(stmt: str, cond: tuple[int, ...], known_1q: set[str]) -> ParsedOp:
    if m := _MEAS_RE.match(stmt):
        cbit, q = int(m.group(1)), int(m.group(2))
        return ("measure", (q,), cbit, cond)
    if m := _RESET_RE.match(stmt):
        return ("reset", (int(m.group(1)),), None, cond)
    if m := _CX_RE.match(stmt):
        return ("cx", (int(m.group(1)), int(m.group(2))), None, cond)
    if (m := _ONEQ_RE.match(stmt)) and m.group(1) in known_1q:
        return (m.group(1), (int(m.group(2)),), None, cond)
    raise ValueError(f"Unrecognized OpenQASM 3.0 statement: {stmt!r}")


def _strip_comments_and_collect_roles(text: str) -> tuple[str, dict[int, dict[str, object]]]:
    role_comments: dict[int, dict[str, object]] = {}
    cleaned_lines: list[str] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if m := _ROLE_COMMENT_RE.match(stripped):
            role_comments[int(m.group(1))] = {
                "role": m.group(2),
                "initial": (int(m.group(3)), int(m.group(4))),
                "final": (int(m.group(5)), int(m.group(6))),
            }
        code = raw.split("//", 1)[0].strip()
        if code:
            cleaned_lines.append(code)
    return "\n".join(cleaned_lines), role_comments


def _scan_blocks(source: str) -> list[str]:
    """Split top-level OpenQASM 3.0 code into semicolon- or brace-delimited statements."""
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in source:
        buf.append(ch)
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise ValueError("Unmatched '}' in OpenQASM 3.0 source")
            if depth == 0:
                items.append("".join(buf).strip())
                buf.clear()
        elif ch == ";" and depth == 0:
            items.append("".join(buf[:-1]).strip())
            buf.clear()
    if depth != 0 or "".join(buf).strip():
        raise ValueError("Trailing incomplete statement in OpenQASM 3.0 source")
    return [item for item in items if item]


def parse_qasm3(text: str) -> dict[str, object]:
    """Parse exported OpenQASM 3.0 text into structural metadata, ops, and gate counts."""
    source, role_comments = _strip_comments_and_collect_roles(text)
    num_qubits: Optional[int] = None
    num_cbits = 0
    known_1q = (set(STDGATES) - {"cx"}) | set(CUSTOM_GATES)
    ops: list[ParsedOp] = []

    for item in _scan_blocks(source):
        if item.startswith("OPENQASM ") or item.startswith("include "):
            continue
        if m := _GATE_HEADER_RE.match(item):
            known_1q.add(m.group(1))
            continue
        if m := _QREG_RE.match(item):
            num_qubits = int(m.group(1))
            continue
        if m := _CREG_RE.match(item):
            num_cbits = int(m.group(1))
            continue
        if m := _IF_RE.match(item):
            cond = tuple(int(c) for c in re.findall(r"\bc\[(\d+)\]", m.group(1)))
            if not cond:
                raise ValueError(f"Empty classical condition in statement: {item!r}")
            for inner in (part.strip() for part in m.group(2).split(";")):
                if inner:
                    ops.append(_parse_stmt(inner, cond, known_1q))
            continue
        ops.append(_parse_stmt(item, (), known_1q))

    if num_qubits is None:
        raise ValueError("Missing qubit[N] declaration in OpenQASM 3.0 source")

    return {
        "num_qubits": num_qubits,
        "num_cbits": num_cbits,
        "ops": ops,
        "role_comments": role_comments,
        "cnot_count": sum(op[0] == "cx" for op in ops),
        "single_qubit": sum(op[0] not in ("cx", "measure", "reset") for op in ops),
        "t_count": sum(op[0] in T_GATES for op in ops),
        "measurements": sum(op[0] == "measure" for op in ops),
        "resets": sum(op[0] == "reset" for op in ops),
        "conditioned": sum(bool(op[3]) for op in ops),
    }


def export_all(out_dir: Path = DEFAULT_OUT_DIR) -> list[Path]:
    """Export every template in schur.swap_test.TEMPLATES to <name>.qasm."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, template in TEMPLATES.items():
        path = out_dir / f"{name}.qasm"
        path.write_text(export_template(template), encoding="utf-8")
        written.append(path)
    return written


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Export verified SWAP-test templates to OpenQASM 3.0.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    paths = export_all(args.out_dir)
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
