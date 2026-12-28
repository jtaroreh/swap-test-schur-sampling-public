"""Prove every template in schur.swap_test.TEMPLATES is a non-destructive qutrit SWAP test.

Usage: .venv/bin/python verification/qutrit_swap_test/verify.py [--no-manifest]
Exit 0 iff every template passes every check. On a full pass, writes verified_templates.json.

Independence: templates are read as plain data (roles, layers, outcome bits, claimed counts).
Nothing from schur.swap_test is called. Amplitudes live in Q(zeta_8) = Q(sqrt 2, i), held
exactly as four rational coordinates over the basis 1, w, w^2, w^3 with w = exp(i pi / 4).
The float64 cross-check uses the matrices in schur.gates, so it also checks that registry.
"""
from __future__ import annotations

import itertools
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

MANIFEST = Path(__file__).with_name("verified_templates.json")
DATA_ROLES = ("a_msb", "a_lsb", "b_msb", "b_lsb")
QUTRITS = (("a_msb", "a_lsb"), ("b_msb", "b_lsb"))
LEVEL_BITS = {0: (0, 0), 1: (0, 1), 2: (1, 0)}
BITS_LEVEL = {v: k for k, v in LEVEL_BITS.items()}
FULL_LEVEL_BITS = {0: (0, 0), 1: (0, 1), 2: (1, 0), 3: (1, 1)}
FULL_BITS_LEVEL = {v: k for k, v in FULL_LEVEL_BITS.items()}
ONE_QUBIT = ("x", "y", "z", "h", "s", "sdg", "t", "tdg", "sx", "sxdg", "ry_pi4", "ry_mpi4")
KNOWN = set(ONE_QUBIT) | {"cx", "measure", "reset"}


# Exact arithmetic in Q(w), w^4 = -1. An element is a 4-tuple of Fractions.
Z = (Fraction(0),) * 4


def q(c0=0, c1=0, c2=0, c3=0):
    return (Fraction(c0), Fraction(c1), Fraction(c2), Fraction(c3))


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2], a[3] + b[3])


def mul(a, b):
    r = [Fraction(0)] * 4
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                if y:
                    k = i + j
                    if k < 4:
                        r[k] += x * y
                    else:
                        r[k - 4] -= x * y
    return tuple(r)


def conj(a):
    return (a[0], -a[3], -a[2], -a[1])


def to_complex(a):
    w = np.exp(1j * np.pi / 4)
    return complex(a[0] + a[1] * w + a[2] * 1j + a[3] * w**3)


ONE, I, W = q(1), q(0, 0, 1), q(0, 1)
R2 = q(0, Fraction(1, 2), 0, Fraction(-1, 2))  # 1/sqrt 2 = (w - w^3)/2
HALF = q(Fraction(1, 2))


def neg(a):
    return tuple(-x for x in a)


EXACT_1Q = {
    "x": ((Z, ONE), (ONE, Z)),
    "y": ((Z, neg(I)), (I, Z)),
    "z": ((ONE, Z), (Z, neg(ONE))),
    "h": ((R2, R2), (R2, neg(R2))),
    "s": ((ONE, Z), (Z, I)),
    "sdg": ((ONE, Z), (Z, neg(I))),
    "t": ((ONE, Z), (Z, W)),
    "tdg": ((ONE, Z), (Z, conj(W))),
    "sx": ((mul(HALF, add(ONE, I)), mul(HALF, add(ONE, neg(I)))), (mul(HALF, add(ONE, neg(I))), mul(HALF, add(ONE, I)))),
    "sxdg": ((mul(HALF, add(ONE, neg(I))), mul(HALF, add(ONE, I))), (mul(HALF, add(ONE, I)), mul(HALF, add(ONE, neg(I))))),
}


def matmul(A, B):
    return tuple(tuple(add(mul(A[i][0], B[0][j]), mul(A[i][1], B[1][j])) for j in range(2)) for i in range(2))


# Ry(+-pi/4) up to global phase, built from this file's own Clifford+T table.
for _name, _t in (("ry_pi4", "t"), ("ry_mpi4", "tdg")):
    _m = EXACT_1Q["sdg"]
    for _g in ("h", _t, "h", "s"):
        _m = matmul(EXACT_1Q[_g], _m)
    EXACT_1Q[_name] = _m


def template_data(t) -> dict:
    """Read a template object as plain data. Only attributes are touched."""
    return {
        "name": t.name,
        "roles": {r: tuple(s) for r, s in t.roles.items()},
        "final_roles": {r: tuple(s) for r, s in t.final_roles.items()},
        "layers": [
            [{"name": g.name, "sites": [tuple(s) for s in g.sites], "cbit": g.cbit, "condition": list(g.condition)} for g in layer]
            for layer in t.layers
        ],
        "outcome_cbits": list(t.outcome_cbits),
        "cnot_count": t.cnot_count,
        "cnot_depth": t.cnot_depth,
    }


def manhattan(p, s):
    return abs(p[0] - s[0]) + abs(p[1] - s[1])


def check_structure(d) -> list[str]:
    errs = []
    roles, fin = d["roles"], d["final_roles"]
    for r in DATA_ROLES:
        if r not in roles:
            errs.append(f"missing data role {r}")
    for r in roles:
        if r not in DATA_ROLES and not re.fullmatch(r"anc\d+", r):
            errs.append(f"bad role name {r}")
    sites = set(roles.values())
    if len(sites) != len(roles):
        errs.append("two roles share a site")
    if set(fin) != set(roles) or set(fin.values()) != sites or len(set(fin.values())) != len(fin):
        errs.append("final_roles is not a bijection of the role sites")
    for m, l in QUTRITS:
        for where, rr in (("start", roles), ("end", fin)):
            if m in rr and l in rr and manhattan(rr[m], rr[l]) != 1:
                errs.append(f"{m} and {l} not adjacent at {where}")
    measured_at = {}
    for k, layer in enumerate(d["layers"]):
        used = []
        for g in layer:
            name, gs = g["name"], g["sites"]
            if name not in KNOWN:
                errs.append(f"layer {k}: unknown gate {name}")
                continue
            if len(gs) != (2 if name == "cx" else 1):
                errs.append(f"layer {k}: {name} on {len(gs)} sites (only cx is two-site)")
            for s in gs:
                if s not in sites:
                    errs.append(f"layer {k}: {name} on site {s} outside the tile")
            if name == "cx" and len(gs) == 2 and manhattan(*gs) != 1:
                errs.append(f"layer {k}: cx {gs} joins non-neighbors")
            used.extend(gs)
            if (name == "measure") != (g["cbit"] is not None):
                errs.append(f"layer {k}: cbit on {name}")
            if name == "measure":
                if g["cbit"] in measured_at:
                    errs.append(f"cbit {g['cbit']} written twice")
                measured_at[g["cbit"]] = k
            for c in g["condition"]:
                if measured_at.get(c, k) >= k:
                    errs.append(f"layer {k}: {name} conditioned on cbit {c} not measured in an earlier layer")
        if len(used) != len(set(used)):
            errs.append(f"layer {k}: not vertex-disjoint {sorted(used)}")
    if measured_at and set(measured_at) != set(range(len(measured_at))):
        errs.append("local cbits are not 0..n-1")
    if not d["outcome_cbits"]:
        errs.append("no outcome cbits")
    for c in d["outcome_cbits"]:
        if c not in measured_at:
            errs.append(f"outcome cbit {c} never measured")
    return errs


def count(d):
    cn = sum(g["name"] == "cx" for L in d["layers"] for g in L)
    dp = sum(any(g["name"] == "cx" for g in L) for L in d["layers"])
    return cn, dp


def _inputs(d, index, level_bits):
    out = []
    for i, j in itertools.product(range(len(level_bits)), repeat=2):
        x = 0
        for (m, l), lvl in zip(QUTRITS, (i, j)):
            bm, bl = level_bits[lvl]
            x |= bm << index[d["roles"][m]] | bl << index[d["roles"][l]]
        out.append(x)
    return out


def inputs(d, index):
    """Basis index of each encoded input |i, j>, ancillas in |0>, in order (i, j) in 3x3."""
    return _inputs(d, index, LEVEL_BITS)


def full_inputs(d, index):
    """Basis index of each 2-qubit input |i, j>, ancillas in |0>, in order (i, j) in 4x4."""
    return _inputs(d, index, FULL_LEVEL_BITS)


def simulate_exact(d, index, inp=None):
    """Branches keyed by (cbit record, hidden reset outcomes) -> sparse output columns."""
    if inp is None:
        inp = inputs(d, index)
    branches = [({}, (), [{x: ONE} for x in inp])]
    for layer in d["layers"]:
        for g in layer:
            name, qs = g["name"], [index[s] for s in g["sites"]]
            nxt = []
            for rec, hid, cols in branches:
                if g["condition"] and sum(rec[c] for c in g["condition"]) % 2 == 0:
                    nxt.append((rec, hid, cols))
                elif name == "cx":
                    c, t = qs
                    nxt.append((rec, hid, [{x ^ (((x >> c) & 1) << t): a for x, a in col.items()} for col in cols]))
                elif name in ("measure", "reset"):
                    b = qs[0]
                    for v in (0, 1):
                        part = [{(x & ~(1 << b) if name == "reset" else x): a for x, a in col.items() if (x >> b) & 1 == v} for col in cols]
                        if any(part):
                            if name == "measure":
                                nxt.append(({**rec, g["cbit"]: v}, hid, part))
                            else:
                                nxt.append((rec, hid + (v,), part))
                else:
                    M, b = EXACT_1Q[name], qs[0]
                    new_cols = []
                    for col in cols:
                        new = {}
                        for x, a in col.items():
                            v = (x >> b) & 1
                            for o in (0, 1):
                                m = M[o][v]
                                if m != Z:
                                    y = x & ~(1 << b) | o << b
                                    new[y] = add(new.get(y, Z), mul(m, a))
                        new_cols.append({x: a for x, a in new.items() if a != Z})
                    nxt.append((rec, hid, new_cols))
            branches = nxt
    return branches


def simulate_float(d, index, n):
    from schur.gates import GATES

    dim = 2**n
    states = np.zeros((dim, 9), dtype=complex)
    for k, x in enumerate(inputs(d, index)):
        states[x, k] = 1
    branches = [({}, (), states)]
    bits = np.arange(dim)
    for layer in d["layers"]:
        for g in layer:
            name, qs = g["name"], [index[s] for s in g["sites"]]
            nxt = []
            for rec, hid, st in branches:
                if g["condition"] and sum(rec[c] for c in g["condition"]) % 2 == 0:
                    nxt.append((rec, hid, st))
                elif name in ("measure", "reset"):
                    b = qs[0]
                    for v in (0, 1):
                        part = np.where((((bits >> b) & 1) == v)[:, None], st, 0)
                        if np.abs(part).max() > 1e-12:
                            if name == "measure":
                                nxt.append(({**rec, g["cbit"]: v}, hid, part))
                            else:
                                if v:
                                    part = part[bits ^ (1 << b)]
                                nxt.append((rec, hid + (v,), part))
                else:
                    U = GATES[name].num
                    t = st.reshape([2] * n + [9])
                    axes = [n - 1 - qq for qq in qs]
                    U = U.reshape([2] * (2 * len(qs)))
                    t = np.tensordot(U, t, axes=(list(range(len(qs), 2 * len(qs))), axes))
                    t = np.moveaxis(t, list(range(len(qs))), axes)
                    nxt.append((rec, hid, t.reshape(dim, 9)))
            branches = nxt
    return branches


def _projectors(n_levels):
    pairs = list(itertools.product(range(n_levels), repeat=2))
    dim = len(pairs)
    plus = [[Z] * dim for _ in range(dim)]
    minus = [[Z] * dim for _ in range(dim)]
    for o, (i, j) in enumerate(pairs):
        for k, (a, b) in enumerate(pairs):
            direct = (i, j) == (a, b)
            swapped = (i, j) == (b, a)
            plus[o][k] = q(Fraction(int(direct) + int(swapped), 2))
            minus[o][k] = q(Fraction(int(direct) - int(swapped), 2))
    return plus, minus


def projectors():
    return _projectors(3)


def full_projectors():
    return _projectors(4)


def _check_exact_semantics(d, index, level_bits, bits_level, inp, projectors_fn, tag=""):
    errs = []
    fin = d["final_roles"]
    anc_bits = [index[fin[r]] for r in fin if r not in DATA_ROLES]
    n_levels = len(level_bits)
    pairs = list(itertools.product(range(n_levels), repeat=2))
    dim = len(pairs)
    plus, minus = projectors_fn()
    weight = {0: Z, 1: Z}
    exact = simulate_exact(d, index, inp)
    kraus = {}
    leak_msg = "leakage to |11>" if n_levels == 3 else "invalid data output bits"
    for rec, hid, cols in exact:
        label = f"{tag}record {dict(sorted(rec.items()))} resets {hid}"
        outcome = sum(rec[c] for c in d["outcome_cbits"]) % 2
        K = [[Z] * dim for _ in range(dim)]
        for k, col in enumerate(cols):
            for x, a in col.items():
                if any((x >> b) & 1 for b in anc_bits):
                    errs.append(f"{label}: ancilla not |0> at the end (input {pairs[k]})")
                    break
                lv = []
                for m, l in QUTRITS:
                    bits = ((x >> index[fin[m]]) & 1, (x >> index[fin[l]]) & 1)
                    lv.append(bits_level.get(bits))
                if None in lv:
                    errs.append(f"{label}: {leak_msg} (input {pairs[k]})")
                    break
                K[pairs.index(tuple(lv))][k] = a
        P = minus if outcome else plus
        c = mul(q(2), K[1][1]) if outcome else K[0][0]
        if any(K[o][k] != mul(c, P[o][k]) for o in range(dim) for k in range(dim)):
            errs.append(f"{label}: Kraus operator is not c * Pi_{'minus' if outcome else 'plus'}")
        weight[outcome] = add(weight[outcome], mul(c, conj(c)))
        kraus[(tuple(sorted(rec.items())), hid)] = K
    for o in (0, 1):
        if weight[o] != ONE:
            errs.append(f"{tag}outcome {o}: sum of |c_r|^2 is {to_complex(weight[o]):.6g}, not 1")
    return errs, kraus


def check_full_register_semantics(d, index) -> list[str]:
    errs, _ = _check_exact_semantics(
        d, index, FULL_LEVEL_BITS, FULL_BITS_LEVEL, full_inputs(d, index), full_projectors, "full-register: "
    )
    return errs


def check_semantics(d, index, n) -> list[str]:
    fin = d["final_roles"]
    pairs = list(itertools.product(range(3), repeat=2))
    errs, kraus = _check_exact_semantics(d, index, LEVEL_BITS, BITS_LEVEL, inputs(d, index), projectors)
    flt = {(tuple(sorted(rec.items())), hid): st for rec, hid, st in simulate_float(d, index, n)}
    if set(flt) != set(kraus):
        errs.append("float64 simulation reached different measurement records")
    else:
        for key, K in kraus.items():
            st = flt[key]
            for k in range(9):
                for o, (i, j) in enumerate(pairs):
                    x = 0
                    for (m, l), lvl in zip(QUTRITS, (i, j)):
                        bm, bl = LEVEL_BITS[lvl]
                        x |= bm << index[fin[m]] | bl << index[fin[l]]
                    if abs(st[x, k] - to_complex(K[o][k])) > 1e-9:
                        errs.append(f"float64 and exact disagree on {key}")
                        break
                else:
                    continue
                break
    return errs


def check(d) -> list[str]:
    errs = check_structure(d)
    cn, dp = count(d)
    if (cn, dp) != (d["cnot_count"], d["cnot_depth"]):
        errs.append(f"claimed CNOT count/depth {d['cnot_count']}/{d['cnot_depth']}, counted {cn}/{dp}")
    if errs:
        return errs
    sites = sorted(set(d["roles"].values()))
    index = {s: k for k, s in enumerate(sites)}
    return check_semantics(d, index, len(sites)) + check_full_register_semantics(d, index)


def manifest_entry(d):
    cn, dp = count(d)
    return {
        "name": d["name"],
        "kind": "swap_test",
        "roles": {r: list(s) for r, s in d["roles"].items()},
        "final_roles": {r: list(s) for r, s in d["final_roles"].items()},
        "layers": [
            [{"name": g["name"], "sites": [list(s) for s in g["sites"]], "cbit": g["cbit"], "condition": list(g["condition"])} for g in L]
            for L in d["layers"]
        ],
        "outcome_cbits": list(d["outcome_cbits"]),
        "num_cbits": 1 + max(g["cbit"] for L in d["layers"] for g in L if g["cbit"] is not None),
        "cnot_count": cn,
        "cnot_depth": dp,
        "full_register_verified": True,
    }


def run(datas, write_manifest=True) -> bool:
    ok, passed = True, []
    for d in datas:
        errs = check(d)
        cn, dp = count(d)
        status = "PASS" if not errs else "FAIL"
        print(f"{status} {d['name']}: {cn} CNOTs, CNOT depth {dp}")
        for e in errs[:8]:
            print(f"    {e}")
        if errs:
            ok = False
        else:
            passed.append(manifest_entry(d))
    if write_manifest and ok:
        MANIFEST.write_text(json.dumps({"templates": passed}, indent=1) + "\n")
        print(f"wrote {MANIFEST.relative_to(ROOT)} with {len(passed)} template(s)")
    elif write_manifest:
        print(f"left {MANIFEST.relative_to(ROOT)} unchanged, because a template failed")
    return ok


def main(argv):
    from schur.swap_test import TEMPLATES

    ok = run([template_data(t) for t in TEMPLATES.values()], write_manifest="--no-manifest" not in argv)
    print("ALL PASS" if ok else "VERIFICATION FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
