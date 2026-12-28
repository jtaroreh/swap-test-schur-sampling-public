import json

from schur.cost import count
from schur.types import Gate, Layout, Macro, Schedule, Tag


def cx(a, b):
    return Gate("cx", (a, b))


def swap(a, b, start):
    return Macro("swap", Tag.ROUTING, start, ((cx(a, b),), (cx(b, a),), (cx(a, b),)))


def schedule():
    layout = Layout(2, 4, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1))})
    test = Macro("swap_test", Tag.ENCODING, 0, (
        (cx((0, 1), (0, 2)),),
        (cx((0, 0), (0, 1)), Gate("x", ((1, 1),))),
        (Gate("measure", ((0, 2),), cbit=0),),
        (Gate("x", ((1, 0),), condition=(0,)), Gate("reset", ((0, 2),))),
    ), (0, 1), (0,))
    return Schedule(layout, [test, swap((1, 2), (1, 3), 1), swap((0, 2), (0, 3), 4)])


def test_counts_on_hand_built_schedule():
    # cx steps: t=0 encoding, t=1 encoding and routing, t=2..6 routing.
    assert count(schedule()) == {
        "cnot_total": 8,
        "cnot_encoding": 2,
        "cnot_routing": 6,
        "cnot_depth": 7,
        "cnot_depth_encoding_only": 1,
        "cnot_depth_routing_only": 5,
        "cnot_depth_mixed": 1,
        "serial_cnot_depth": 8,
        "scheduling_gain": 1,
        "total_depth": 7,
        "oneq_count": 2,
        "measurement_count": 1,
        "reset_count": 1,
        "feedforward_gate_count": 1,
        "feedforward_rounds": 1,
        "swap_test_count": 1,
        "swap_macro_count": 2,
        "move_macro_count": 0,
        "relabel_macro_count": 0,
        "teleport_macro_count": 0,
        "data_qubits": 4,
        "ancilla_count": 4,
        "qubit_count": 8,
        "rows": 2,
        "cols": 4,
    }


def test_result_is_json_serializable():
    assert json.loads(json.dumps(count(schedule()))) == count(schedule())


def test_serial_macros_gain_nothing_and_idle_steps_are_not_depth():
    layout = Layout(1, 4, {0: ((0, 0), (0, 1))})
    c = count(Schedule(layout, [swap((0, 1), (0, 2), 0), swap((0, 2), (0, 3), 10)]))
    assert (c["cnot_depth"], c["serial_cnot_depth"], c["scheduling_gain"], c["total_depth"]) == (6, 6, 0, 6)
    assert c["ancilla_count"] == 2
