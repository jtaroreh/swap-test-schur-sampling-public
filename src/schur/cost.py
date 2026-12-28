"""Gate and depth counter for a physical Schedule. Imports only schur.types."""
from __future__ import annotations

from collections import defaultdict

from schur.types import Schedule, Tag


def count(schedule: Schedule) -> dict:
    """Primary and secondary cost metrics as a JSON-serializable dict.

    Encoding cost is the cx count inside ENCODING macros (SWAP-test primitives). Routing
    cost is the cx count inside ROUTING macros (swaps, moves, teleports). scheduling_gain is how much CNOT
    depth the layering saves relative to running every macro one after another.

    ancilla_count is the number of distinct sites touched by any gate or holding data at
    the start, minus the 2n data qubits. Data moves only through gates, so this set covers
    every site that ever held data, and the count needs no token tracking.
    """
    cnot = {Tag.ENCODING: 0, Tag.ROUTING: 0}
    cx_tags_at: dict[int, set[Tag]] = defaultdict(set)
    busy, ff_steps = set(), set()
    oneq = measures = resets = ff_gates = serial = 0
    kinds: dict[str, int] = defaultdict(int)
    touched = {s for pair in schedule.initial.home.values() for s in pair}
    for m in schedule.macros:
        kinds[m.kind] += 1
        for k, layer in enumerate(m.layers):
            t = m.start + k
            if layer:
                busy.add(t)
            serial += any(g.name == "cx" for g in layer)
            for g in layer:
                touched.update(g.sites)
                if g.condition:
                    ff_gates += 1
                    ff_steps.add(t)
                if g.name == "cx":
                    cnot[m.tag] += 1
                    cx_tags_at[t].add(m.tag)
                elif g.name == "measure":
                    measures += 1
                elif g.name == "reset":
                    resets += 1
                else:
                    oneq += 1
    depth = len(cx_tags_at)
    n = len(schedule.initial.home)
    rows, cols = schedule.initial.rows, schedule.initial.cols
    return {
        "cnot_total": cnot[Tag.ENCODING] + cnot[Tag.ROUTING],
        "cnot_encoding": cnot[Tag.ENCODING],
        "cnot_routing": cnot[Tag.ROUTING],
        "cnot_depth": depth,
        "cnot_depth_encoding_only": sum(tags == {Tag.ENCODING} for tags in cx_tags_at.values()),
        "cnot_depth_routing_only": sum(tags == {Tag.ROUTING} for tags in cx_tags_at.values()),
        "cnot_depth_mixed": sum(len(tags) == 2 for tags in cx_tags_at.values()),
        "serial_cnot_depth": serial,
        "scheduling_gain": serial - depth,
        "total_depth": len(busy),
        "oneq_count": oneq,
        "measurement_count": measures,
        "reset_count": resets,
        "feedforward_gate_count": ff_gates,
        "feedforward_rounds": len(ff_steps),
        "swap_test_count": kinds["swap_test"],
        "swap_macro_count": kinds["swap"],
        "move_macro_count": kinds["move"],
        "relabel_macro_count": kinds["relabel"],
        "teleport_macro_count": kinds["teleport"],
        "data_qubits": 2 * n,
        "ancilla_count": len(touched) - 2 * n,
        "qubit_count": rows * cols,
        "rows": rows,
        "cols": cols,
    }
