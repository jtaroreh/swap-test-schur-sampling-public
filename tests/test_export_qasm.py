import itertools
import re
from pathlib import Path

import numpy as np
import pytest

from schur.export_qasm import CUSTOM_GATES, T_GATES, export_template, parse_qasm3
from schur.gates import GATES
from schur.swap_test import TEMPLATES, metrics
from schur.types import LEVEL_TO_BITS

ROOT = Path(__file__).resolve().parents[1]
CIRCUITS_DIR = ROOT / "artifacts" / "circuits"
EXPECTED_NAMES = (
    "fredkin_naive",
    "parity_margolus",
    "parity_mbu",
    "parity_mbu_aligned",
    "parity_square",
    "cruz_murta_bell",
)

PI_PLUS = np.zeros((9, 9))
PI_MINUS = np.zeros((9, 9))
for o, (i, j) in enumerate(itertools.product(range(3), repeat=2)):
    for k, (a, b) in enumerate(itertools.product(range(3), repeat=2)):
        PI_PLUS[o, k] = ((i, j) == (a, b)) / 2 + ((i, j) == (b, a)) / 2
        PI_MINUS[o, k] = ((i, j) == (a, b)) / 2 - ((i, j) == (b, a)) / 2

_GATE_DEF_RE = re.compile(r"^gate\s+([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*\{([^}]*)\}\s*$", re.MULTILINE)


def _extract_gate_defs(qasm_text: str) -> dict[str, list[str]]:
    defs: dict[str, list[str]] = {}
    for name, param, body in _GATE_DEF_RE.findall(qasm_text):
        stmts = [s.strip() for s in body.split(";") if s.strip()]
        ops = []
        for stmt in stmts:
            parts = stmt.split()
            assert len(parts) == 2 and parts[1] == param, f"Unexpected custom gate body stmt: {stmt!r}"
            ops.append(parts[0])
        defs[name] = ops
    return defs


def _run_ops(ops, n: int, state: np.ndarray):
    branches = [({}, state)]
    bits = np.arange(2**n)
    for name, qs, cbit, cond in ops:
        nxt = []
        for rec, st in branches:
            if cond and sum(rec[c] for c in cond) % 2 == 0:
                nxt.append((rec, st))
            elif name in ("measure", "reset"):
                for v in (0, 1):
                    part = np.where((((bits >> qs[0]) & 1) == v)[:, None], st, 0)
                    if np.linalg.norm(part) < 1e-12:
                        continue
                    if name == "measure":
                        nxt.append(({**rec, cbit: v}, part))
                    else:
                        nxt.append((rec, part[bits ^ (1 << qs[0])] if v else part))
            else:
                t = st.reshape([2] * n + [-1])
                axes = [n - 1 - x for x in qs]
                u = GATES[name].num.reshape([2] * (2 * len(qs)))
                t = np.tensordot(u, t, axes=(list(range(len(qs), 2 * len(qs))), axes))
                nxt.append((rec, np.moveaxis(t, list(range(len(qs))), axes).reshape(st.shape)))
        branches = nxt
    return branches


def _embed_from_role_map(role_to_idx: dict[str, int], n: int) -> np.ndarray:
    emb = np.zeros((2**n, 9))
    for k, (i, j) in enumerate(itertools.product(range(3), repeat=2)):
        x = 0
        for (m, l), lvl in ((("a_msb", "a_lsb"), i), (("b_msb", "b_lsb"), j)):
            bm, bl = LEVEL_TO_BITS[lvl]
            x |= bm << role_to_idx[m] | bl << role_to_idx[l]
        emb[x, k] = 1
    return emb


def _outcome_cbits_from_text(qasm_text: str) -> tuple[int, ...]:
    for line in qasm_text.splitlines():
        if line.startswith("// Outcome:"):
            return tuple(int(c) for c in re.findall(r"c\[(\d+)\]", line))
    raise AssertionError("Missing // Outcome comment in exported QASM")


def test_all_circuit_files_exist_and_match_exporter():
    assert tuple(TEMPLATES) == EXPECTED_NAMES
    for name in EXPECTED_NAMES:
        path = CIRCUITS_DIR / f"{name}.qasm"
        assert path.is_file(), f"Missing exported QASM file: {path}"
        assert path.read_text(encoding="utf-8") == export_template(TEMPLATES[name])


@pytest.mark.parametrize("name", EXPECTED_NAMES)
def test_parse_qasm3_round_trips_template(name):
    tpl = TEMPLATES[name]
    qasm_text = (CIRCUITS_DIR / f"{name}.qasm").read_text(encoding="utf-8")
    parsed = parse_qasm3(qasm_text)
    m = metrics(tpl)

    sites = sorted(tpl.roles.values())
    idx = {s: k for k, s in enumerate(sites)}
    expected_ops = [
        (g.name, tuple(idx[s] for s in g.sites), g.cbit, g.condition)
        for layer in tpl.layers
        for g in layer
    ]
    expected_cbits = 1 + max((op[2] for op in expected_ops if op[2] is not None), default=-1)
    expected_t = sum(op[0] in T_GATES for op in expected_ops)

    assert parsed["num_qubits"] == len(tpl.roles)
    assert parsed["num_cbits"] == expected_cbits
    assert parsed["cnot_count"] == m["cnot_count"]
    assert parsed["single_qubit"] == m["single_qubit"]
    assert parsed["t_count"] == expected_t
    assert parsed["measurements"] == m["measurements"]
    assert parsed["resets"] == m["resets"]
    assert parsed["conditioned"] == m["conditioned"]
    assert parsed["ops"] == expected_ops

    role_comments = parsed["role_comments"]
    assert set(role_comments) == set(range(len(sites)))
    for role, site in tpl.roles.items():
        q_idx = idx[site]
        assert role_comments[q_idx] == {
            "role": role,
            "initial": site,
            "final": tpl.final_roles[role],
        }

    used_custom = {op[0] for op in expected_ops} & set(CUSTOM_GATES)
    assert set(_extract_gate_defs(qasm_text)) == used_custom


@pytest.mark.parametrize("name", EXPECTED_NAMES)
@pytest.mark.parametrize("expand_custom", [False, True])
def test_parsed_qasm3_quantum_correctness(name, expand_custom):
    qasm_text = (CIRCUITS_DIR / f"{name}.qasm").read_text(encoding="utf-8")
    parsed = parse_qasm3(qasm_text)
    gate_defs = _extract_gate_defs(qasm_text)
    n = parsed["num_qubits"]
    outcome_cbits = _outcome_cbits_from_text(qasm_text)

    ops = parsed["ops"]
    if expand_custom:
        expanded = []
        for op_name, qs, cbit, cond in ops:
            if op_name in gate_defs:
                for sub_op in gate_defs[op_name]:
                    expanded.append((sub_op, qs, None, cond))
            else:
                expanded.append((op_name, qs, cbit, cond))
        ops = expanded

    role_to_idx = {info["role"]: q_idx for q_idx, info in parsed["role_comments"].items()}
    site_to_idx = {info["initial"]: q_idx for q_idx, info in parsed["role_comments"].items()}
    final_role_to_idx = {info["role"]: site_to_idx[info["final"]] for info in parsed["role_comments"].values()}

    e_in = _embed_from_role_map(role_to_idx, n)
    e_out = _embed_from_role_map(final_role_to_idx, n)

    rng = np.random.default_rng(17)
    for _ in range(5):
        psi = rng.normal(size=(9, 3)) + 1j * rng.normal(size=(9, 3))
        psi /= np.linalg.norm(psi)
        branches = _run_ops(ops, n, e_in @ psi)
        for parity, proj in ((0, PI_PLUS), (1, PI_MINUS)):
            ideal = proj @ psi
            p_ideal = np.linalg.norm(ideal) ** 2
            outs = [st for rec, st in branches if sum(rec[c] for c in outcome_cbits) % 2 == parity]
            p_got = sum(np.linalg.norm(st) ** 2 for st in outs)
            assert p_got == pytest.approx(p_ideal, abs=1e-10)
            assert p_got == pytest.approx(
                sum(np.linalg.norm(e_out.T @ st) ** 2 for st in outs), abs=1e-10
            )
            rho = sum((e_out.T @ st) @ (e_out.T @ st).conj().T for st in outs)
            assert np.allclose(rho, ideal @ ideal.conj().T, atol=1e-10)


def test_custom_gate_definitions_match_exact_matrices():
    found: dict[str, list[str]] = {}
    for name in EXPECTED_NAMES:
        qasm_text = (CIRCUITS_DIR / f"{name}.qasm").read_text(encoding="utf-8")
        found.update(_extract_gate_defs(qasm_text))

    assert set(found) == set(CUSTOM_GATES) == {"sxdg", "ry_pi4", "ry_mpi4"}
    for gate_name, body_ops in found.items():
        mat = np.eye(2, dtype=complex)
        for op in body_ops:
            mat = GATES[op].num @ mat
        assert np.allclose(mat, GATES[gate_name].num, atol=1e-14)


def test_parse_qasm3_multi_cbit_condition_and_invalid_inputs():
    multi = (
        'OPENQASM 3.0;\ninclude "stdgates.inc";\n'
        "qubit[2] q;\nbit[2] c;\n"
        "c[0] = measure q[0];\nc[1] = measure q[1];\n"
        "if (c[0] ^ c[1]) { z q[0]; }\n"
    )
    parsed = parse_qasm3(multi)
    assert parsed["conditioned"] == 1
    assert parsed["ops"][-1] == ("z", (0,), None, (0, 1))

    with pytest.raises(ValueError, match="qubit"):
        parse_qasm3("OPENQASM 3.0;\nh q[0];\n")
    with pytest.raises(ValueError, match="Unrecognized"):
        parse_qasm3("OPENQASM 3.0;\nqubit[1] q;\nfoo_bar q[0];\n")
    with pytest.raises(ValueError, match="Unmatched"):
        parse_qasm3("OPENQASM 3.0;\nqubit[1] q;\n}\n")
