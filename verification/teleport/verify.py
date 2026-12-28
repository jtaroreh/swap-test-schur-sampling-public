"""Prove schur.teleport.teleport_layers is the identity channel from path[0] onto path[-1].

Usage: .venv/bin/python verification/teleport/verify.py [--max L] [--no-manifest]
Exit 0 iff every length 1..L (default VERIFIED_MAX_FREE) passes. On a full pass, writes
verified_teleports.json with the proven lengths and counts.

For each number L of free sites the gadget is generated on a bent grid path, read back as
plain gate data, and interpreted gate by gate over path qubits 0..L plus a reference qubit.
The input is a Bell pair (|00> + |11>)/sqrt 2 on (path[0], reference), every other path site
|0>. Measurements branch on their outcome, resets branch without a record. A branch passes
iff its final state is c * |0...0> on path[0..L-1] tensor (|00> + |11>) on (path[L],
reference). By the Choi isomorphism this says the Kraus operator of every measurement
record is c_r times the identity from path[0] to path[L], and every other site ends |0>.
Amplitudes are exact in Q(sqrt 2, i), with the ring arithmetic of the SWAP-test verifier.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
MANIFEST = Path(__file__).with_name("verified_teleports.json")

_spec = importlib.util.spec_from_file_location("swap_test_verify", ROOT / "verification/qutrit_swap_test/verify.py")
ring = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ring)

from schur.teleport import VERIFIED_MAX_FREE, teleport_counts, teleport_layers  # noqa: E402

PAULI = {"x": ring.EXACT_1Q["x"], "z": ring.EXACT_1Q["z"], "h": ring.EXACT_1Q["h"]}


def bent_path(L: int) -> list[tuple[int, int]]:
    """A path of L + 1 grid sites that turns, so no straight-line assumption hides in the gadget."""
    path, r, c, step = [(0, 0)], 0, 0, 0
    while len(path) < L + 1:
        r, c = (r, c + 1) if step % 4 in (0, 1) else (r + 1, c)
        path.append((r, c))
        step += 1
    return path


def gadget_data(L: int, cbit_base: int = 5) -> dict:
    path = bent_path(L)
    layers = teleport_layers(path, cbit_base)
    return {
        "L": L,
        "path": path,
        "layers": [[{"name": g.name, "sites": list(g.sites), "cbit": g.cbit, "condition": list(g.condition)} for g in layer]
                   for layer in layers],
        **teleport_counts(L),
    }


def structure_errors(d) -> list[str]:
    errs = []
    index = {tuple(s): k for k, s in enumerate(d["path"])}
    written: dict[int, int] = {}
    cnots = cx_layers = measures = resets = 0
    for k, layer in enumerate(d["layers"]):
        sites = [tuple(s) for g in layer for s in g["sites"]]
        if len(set(sites)) != len(sites):
            errs.append(f"layer {k}: not vertex-disjoint {sorted(sites)}")
        if any(s not in index for s in sites):
            errs.append(f"layer {k}: touches a site off the path")
        has_cx = False
        for g in layer:
            if g["name"] == "cx":
                has_cx = True
                cnots += 1
                a, b = (index.get(tuple(s), -9) for s in g["sites"])
                if abs(a - b) != 1:
                    errs.append(f"layer {k}: cx {g['sites']} does not join consecutive path sites")
            measures += g["name"] == "measure"
            resets += g["name"] == "reset"
            if g["name"] == "measure":
                if g["cbit"] in written:
                    errs.append(f"layer {k}: c{g['cbit']} written twice")
                written[g["cbit"]] = k
            for c in g["condition"]:
                if written.get(c, k) >= k:
                    errs.append(f"layer {k}: condition reads c{c} before it is measured")
        cx_layers += has_cx
    for key, got in (("cnot_count", cnots), ("cnot_depth", cx_layers), ("measurements", measures), ("resets", resets)):
        if d[key] != got:
            errs.append(f"claims {key} {d[key]}, counted {got}")
    return errs


def _apply_1q(state, u, q):
    out = {}
    for idx, a in state.items():
        bit = (idx >> q) & 1
        for new in (0, 1):
            coef = u[new][bit]
            if coef == ring.Z:
                continue
            j = (idx & ~(1 << q)) | (new << q)
            out[j] = ring.add(out.get(j, ring.Z), ring.mul(coef, a))
    return {j: a for j, a in out.items() if a != ring.Z}


def simulate(d) -> list[tuple[dict, dict]]:
    """Every branch (measurement record, final state) of the gadget on the Bell-pair input."""
    L = d["L"]
    index = {tuple(s): k for k, s in enumerate(d["path"])}
    ref = L + 1
    r2 = ring.R2
    branches = [({}, {0: r2, (1 << 0) | (1 << ref): r2})]
    for layer in d["layers"]:
        for g in layer:
            qs = [index[tuple(s)] for s in g["sites"]]
            nxt = []
            for record, state in branches:
                if g["condition"] and sum(record[c] for c in g["condition"]) % 2 == 0:
                    nxt.append((record, state))
                elif g["name"] == "cx":
                    c, t = qs
                    nxt.append((record, {(i ^ (1 << t)) if (i >> c) & 1 else i: a for i, a in state.items()}))
                elif g["name"] in PAULI:
                    nxt.append((record, _apply_1q(state, PAULI[g["name"]], qs[0])))
                elif g["name"] in ("measure", "reset"):
                    q = qs[0]
                    for bit in (0, 1):
                        part = {(i & ~(1 << q)) if g["name"] == "reset" else i: a
                                for i, a in state.items() if (i >> q) & 1 == bit}
                        if part:
                            nxt.append(({**record, g["cbit"]: bit} if g["name"] == "measure" else record, part))
                else:
                    raise ValueError(f"gate {g['name']} is not in this verifier's gate set")
            branches = nxt
    return branches


def branch_error(L: int, record: dict, state: dict):
    target = (1 << L) | (1 << (L + 1))
    if set(state) - {0, target}:
        bad = min(set(state) - {0, target})
        return f"record {record}: amplitude on basis {bad:0{L + 2}b} (reference, path L..0) outside c * Phi+ x |0..0>"
    if state.get(0) != state.get(target) or state.get(0) is None:
        return f"record {record}: amplitudes {ring.to_complex(state.get(0, ring.Z)):.4f} and " \
               f"{ring.to_complex(state.get(target, ring.Z)):.4f} on |0,0> and |1,1> differ, so the map is not c * identity"
    return None


def check(d) -> list[str]:
    errs = structure_errors(d)
    if errs:
        return errs
    branches = simulate(d)
    total = Fraction(0)
    for record, state in branches:
        e = branch_error(d["L"], record, state)
        if e:
            return [e]
        a = state[0]
        total += 2 * ring.mul(a, ring.conj(a))[0]
    if total != 1:
        errs.append(f"branch probabilities sum to {total}, not 1")
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=VERIFIED_MAX_FREE)
    ap.add_argument("--no-manifest", action="store_true")
    a = ap.parse_args(argv)
    proven, failed = [], 0
    for L in range(1, a.max + 1):
        d = gadget_data(L)
        errs = check(d)
        records = len({tuple(sorted(r.items())) for r, _ in simulate(d)}) if not errs else 0
        status = "PASS" if not errs else "FAIL"
        print(f"{status}  L={L:2d}  CNOTs {d['cnot_count']:2d}  CNOT depth {d['cnot_depth']}  layers {len(d['layers'])}  "
              f"measurements {d['measurements']:2d}  records {records}" + (f"  {errs[0]}" if errs else ""))
        failed += bool(errs)
        if not errs:
            proven.append({k: d[k] for k in ("L", "cnot_count", "cnot_depth", "measurements", "resets")} | {"layers": len(d["layers"])})
    if failed:
        print(f"FAIL  {failed} of {a.max} lengths")
        return 1
    if not a.no_manifest:
        MANIFEST.write_text(json.dumps({"proven": proven}, indent=1) + "\n")
    print(f"ALL PASS  teleport L = 1..{a.max}: identity channel onto path[-1] for every record, other sites |0>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
