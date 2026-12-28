"""Show verify.py fails on broken teleport gadgets, then passes on the real ones.

Usage: .venv/bin/python verification/teleport/mutation_test.py > verification/teleport/mutation_log.txt
Each mutation edits a copy of the gadget data for one length. Exit 0 iff every mutation is
caught and the unmutated gadgets pass.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify  # noqa: E402


def gates(d, pred):
    return [(k, j, g) for k, layer in enumerate(d["layers"]) for j, g in enumerate(layer) if pred(g)]


def drop_x_correction(d):
    k, j, _ = gates(d, lambda g: g["name"] == "x" and g["condition"])[0]
    del d["layers"][k][j]


def drop_z_correction(d):
    k, j, _ = gates(d, lambda g: g["name"] == "z" and g["condition"])[0]
    del d["layers"][k][j]


def drop_one_condition_bit(d):
    _, _, g = gates(d, lambda g: g["name"] == "z" and len(g["condition"]) > 1)[0]
    g["condition"] = g["condition"][1:]


def flip_cnot(d):
    _, _, g = gates(d, lambda g: g["name"] == "cx")[-1]
    g["sites"] = g["sites"][::-1]


def skip_reset(d):
    k, j, _ = gates(d, lambda g: g["name"] == "reset")[0]
    del d["layers"][k][j]
    d["resets"] -= 1


def drop_hadamard(d):
    k, j, _ = gates(d, lambda g: g["name"] == "h")[0]
    del d["layers"][k][j]


def nonconsecutive_cnot(d):
    index = [tuple(s) for s in d["path"]]
    for _, _, g in gates(d, lambda g: g["name"] == "cx"):
        c = index.index(tuple(g["sites"][0]))
        if c + 2 < len(index):
            g["sites"] = [g["sites"][0], d["path"][c + 2]]
            return


MUTATIONS = [
    ("drop the conditioned X correction", drop_x_correction, (2, 3, 4, 7, 8)),
    ("drop the conditioned Z correction", drop_z_correction, (1, 2, 3, 8, 9)),
    ("drop one bit from the Z correction's condition", drop_one_condition_bit, (3, 4, 8, 9)),
    ("flip one CNOT's direction", flip_cnot, (1, 2, 3, 8, 9)),
    ("skip one reset", skip_reset, (1, 2, 3, 8, 9)),
    ("drop one Hadamard", drop_hadamard, (1, 2, 3, 8, 9)),
    ("CNOT between non-consecutive path sites", nonconsecutive_cnot, (2, 3, 8)),
]


def main() -> int:
    ok = True
    for label, mutate, lengths in MUTATIONS:
        for L in lengths:
            d = copy.deepcopy(verify.gadget_data(L))
            mutate(d)
            errs = verify.check(d)
            ok &= bool(errs)
            print(f"{'CAUGHT' if errs else 'MISSED'}  L={L}: {label}")
            if errs:
                print(f"        first error: {errs[0]}")
    clean = verify.main(["--no-manifest"])
    ok &= clean == 0
    print(f"{'PASS' if clean == 0 else 'FAIL'}  unmutated gadgets")
    print("ALL MUTATIONS CAUGHT" if ok else "SOME MUTATION MISSED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
