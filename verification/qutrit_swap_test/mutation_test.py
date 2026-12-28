"""Show verify.py fails on broken templates, then passes again on the real ones.

Usage: .venv/bin/python verification/qutrit_swap_test/mutation_test.py > verification/qutrit_swap_test/mutation_log.txt
Each mutation edits a deep copy of a template's data in memory. Exit 0 iff every mutation
that applies is caught and the unmutated run passes.
"""
from __future__ import annotations

import copy
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify  # noqa: E402


def gates(d):
    return [(k, j, g) for k, L in enumerate(d["layers"]) for j, g in enumerate(L)]


def first(d, pred):
    return next(((k, j, g) for k, j, g in gates(d) if pred(g)), None)


def drop_cnot(d):
    k, j, _ = first(d, lambda g: g["name"] == "cx")
    del d["layers"][k][j]
    d["cnot_count"] -= 1
    d["cnot_depth"] = verify.count(d)[1]


def flip_cnot(d):
    _, _, g = first(d, lambda g: g["name"] == "cx")
    g["sites"] = g["sites"][::-1]


def t_to_tdg(d):
    """ry_pi4 is S H T H Sdg, so swapping it for ry_mpi4 is the same T -> Tdg edit."""
    hit = first(d, lambda g: g["name"] in ("t", "ry_pi4"))
    if hit is None:
        return False
    hit[2]["name"] = {"t": "tdg", "ry_pi4": "ry_mpi4"}[hit[2]["name"]]


def nonlocal_cnot(d):
    _, _, g = first(d, lambda g: g["name"] == "cx")
    c = g["sites"][0]
    far = next(s for s in sorted(d["roles"].values()) if verify.manhattan(s, c) >= 2)
    g["sites"] = [c, far]


def double_booked(d):
    for k in range(1, len(d["layers"])):
        busy = {s for g in d["layers"][k - 1] for s in g["sites"]}
        for j, g in enumerate(d["layers"][k]):
            if len(g["sites"]) == 1 and g["sites"][0] in busy and g["name"] != "measure":
                d["layers"][k - 1].append(d["layers"][k].pop(j))
                return
    return False


def drop_ancilla_reset(d):
    hits = [(k, j) for k, j, g in gates(d) if g["name"] == "reset"]
    if not hits:
        return False
    k, j = hits[-1]
    del d["layers"][k][j]


def drop_uncompute(d):
    """Remove the last gate that touches data after the first measurement."""
    data_sites = {d["roles"][r] for r in verify.DATA_ROLES}
    m = first(d, lambda g: g["name"] == "measure")[0]
    hits = [(k, j) for k, j, g in gates(d) if k > m and g["name"] == "cx" and set(g["sites"]) & data_sites]
    if not hits:
        return False
    k, j = hits[-1]
    del d["layers"][k][j]
    d["cnot_count"], d["cnot_depth"] = verify.count(d)


def drop_feedforward(d):
    hits = [(k, j) for k, j, g in gates(d) if g["condition"] and g["name"] == "cx"]
    if not hits:
        return False
    k, j = hits[0]
    del d["layers"][k][j]
    d["cnot_count"], d["cnot_depth"] = verify.count(d)


def corrupt_11_subspace(d):
    a_msb = d["final_roles"]["a_msb"]
    a_lsb = d["final_roles"]["a_lsb"]
    d["layers"].extend([
        [{"name": "h", "sites": [a_lsb], "cbit": None, "condition": []}],
        [{"name": "cx", "sites": [a_msb, a_lsb], "cbit": None, "condition": []}],
        [{"name": "h", "sites": [a_lsb], "cbit": None, "condition": []}],
    ])
    d["cnot_count"] += 1
    d["cnot_depth"] = verify.count(d)[1]


MUTATIONS = {
    "drop one CNOT": drop_cnot,
    "flip one CNOT's direction": flip_cnot,
    "replace a T with Tdg (or ry_pi4 with ry_mpi4)": t_to_tdg,
    "make one CNOT non-local": nonlocal_cnot,
    "two gates on one site in a layer": double_booked,
    "remove the last ancilla reset": drop_ancilla_reset,
    "remove the last data CNOT after the first measurement": drop_uncompute,
    "remove the feedforward CNOT of a measurement-based uncompute": drop_feedforward,
    "corrupt |11> subspace with final CZ(a_msb, a_lsb)": corrupt_11_subspace,
}


def main():
    from schur.swap_test import TEMPLATES

    ok = True
    for t in TEMPLATES.values():
        base = verify.template_data(t)
        for label, mutate in MUTATIONS.items():
            d = copy.deepcopy(base)
            if mutate(d) is False:
                print(f"n/a     {t.name}: {label} (nothing to mutate)")
                continue
            errs = verify.check(d)
            caught = bool(errs)
            ok &= caught
            print(f"{'CAUGHT' if caught else 'MISSED'}  {t.name}: {label}")
            if errs:
                print(f"        first error: {errs[0]}")
    print("unmutated run of verify.py:")
    res = subprocess.run([sys.executable, str(HERE / "verify.py"), "--no-manifest"], capture_output=True, text=True)
    print("        " + res.stdout.strip().replace("\n", "\n        "))
    ok &= res.returncode == 0
    print("MUTATION TEST PASSED" if ok else "MUTATION TEST FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
