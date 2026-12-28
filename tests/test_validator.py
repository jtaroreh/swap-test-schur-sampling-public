import json
from pathlib import Path

import pytest

from schur.types import Gate, Layout, Macro, Schedule, Tag
from schur.validator import validate

FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = FIXTURES / "fake_manifest.json"
BAD_MANIFEST = FIXTURES / "bad_manifest.json"
TEMPLATES = {
    t["name"]: t
    for path in (MANIFEST, BAD_MANIFEST)
    for t in json.loads(path.read_text())["templates"]
}

SYMS = [
    lambda r, c: (r, c),
    lambda r, c: (c, -r),
    lambda r, c: (-r, -c),
    lambda r, c: (-c, r),
    lambda r, c: (-r, c),
    lambda r, c: (r, -c),
    lambda r, c: (c, r),
    lambda r, c: (-c, -r),
]


def cx(a, b):
    return Gate("cx", (a, b))


def swap(a, b, start):
    return Macro("swap", Tag.ROUTING, start, ((cx(a, b),), (cx(b, a),), (cx(a, b),)))


def placed_test(pair, start, f=lambda r, c: (r, c), offset=0, name="fake"):
    """The fixture template `name` under site map f and cbit offset, as a swap_test macro."""
    t = TEMPLATES[name]
    layers = tuple(
        tuple(
            Gate(
                g["name"],
                tuple(f(*s) for s in g["sites"]),
                None if g["cbit"] is None else g["cbit"] + offset,
                tuple(c + offset for c in g["condition"]),
            )
            for g in layer
        )
        for layer in t["layers"]
    )
    return Macro("swap_test", Tag.ENCODING, start, layers, pair, tuple(c + offset for c in t["outcome_cbits"]))


def two_qutrits(rows=2, cols=4):
    return Layout(rows, cols, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1))})


def run(layout, macros, expected, manifest=MANIFEST):
    return validate(Schedule(layout, list(macros)), expected, manifest)


def has(result, *parts):
    return any(all(p in e for p in parts) for e in result.errors)


def test_passing_schedule_moves_a_qutrit_out_and_back():
    macros = [
        placed_test((0, 1), 0),
        swap((0, 1), (0, 2), 4),
        swap((1, 1), (1, 2), 4),
        swap((0, 2), (0, 1), 7),
        swap((1, 2), (1, 1), 7),
        placed_test((1, 0), 10, offset=1),
    ]
    r = run(two_qutrits(), macros, [(0, 1), (0, 1)])
    assert r.errors == []
    assert r.ok
    assert r.max_split_steps == 0
    assert r.final_home == {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1))}


def test_empty_schedule_passes():
    assert run(two_qutrits(), [], []).ok


def test_split_time_is_reported_without_failing():
    r = run(two_qutrits(), [swap((0, 1), (0, 2), 0), swap((1, 1), (1, 2), 3)], [])
    assert r.ok, r.errors
    assert r.max_split_steps == 3
    assert r.final_home[1] == ((0, 2), (1, 2))


def test_final_roles_move_tokens():
    r = run(two_qutrits(), [placed_test((0, 1), 0, name="fake_exchange")], [(0, 1)])
    assert r.ok, r.errors
    assert r.final_home == {0: ((0, 1), (1, 1)), 1: ((0, 0), (1, 0))}


@pytest.mark.parametrize("layout, message", [
    (Layout(2, 4, {0: ((0, 0), (1, 0)), 1: ((0, 4), (1, 4))}), "outside the 2x4 grid"),
    (Layout(2, 4, {0: ((0, 0), (1, 0)), 1: ((1, 0), (1, 1))}), "site (1, 0) holds both (0, 'lsb') and (1, 'msb')"),
    (Layout(2, 4, {0: ((0, 0), (1, 1)), 1: ((0, 2), (1, 2))}), "qutrit 0 msb (0, 0) and lsb (1, 1) are not grid neighbors"),
    (Layout(2, 4, {0: ((0, 0), (1, 0)), 2: ((0, 2), (1, 2))}), "qutrit labels [0, 2] are not 0..1"),
])
def test_bad_initial_layout(layout, message):
    r = run(layout, [], [])
    assert not r.ok
    assert has(r, "initial layout", message), r.errors


def test_illegal_edge_between_non_neighbors():
    r = run(two_qutrits(), [swap((0, 0), (0, 2), 0)], [])
    assert has(r, "macro 0 (swap", "t=0", "cx(0,0)->(0,2)", "must join two grid neighbors"), r.errors


def test_illegal_diagonal_edge():
    r = run(two_qutrits(), [swap((0, 2), (1, 3), 0)], [])
    assert has(r, "macro 0 (swap", "cx(0,2)->(1,3)", "must join two grid neighbors"), r.errors


def test_gate_outside_grid():
    r = run(two_qutrits(), [swap((0, 3), (0, 4), 0)], [])
    assert has(r, "macro 0", "sites [(0, 4)] are outside the 2x4 grid"), r.errors


def test_two_site_gate_must_be_cx():
    cz = Gate("cz", ((0, 2), (0, 3)))
    r = run(two_qutrits(), [Macro("swap", Tag.ROUTING, 0, ((cz,), (cz,), (cz,)))], [])
    assert has(r, "macro 0", "the only two-site gate allowed is cx"), r.errors


def test_double_booked_layer_across_macros():
    r = run(two_qutrits(), [swap((0, 2), (0, 3), 0), swap((0, 3), (1, 3), 0)], [])
    assert has(r, "macro 1 (swap", "t=0", "site (0, 3) at t=0 is already used by macro 0"), r.errors


def test_double_booked_layer_inside_one_macro():
    layers = ((cx((0, 2), (0, 3)), Gate("x", ((0, 3),))), (cx((0, 3), (0, 2)),), (cx((0, 2), (0, 3)),))
    r = run(two_qutrits(), [Macro("swap", Tag.ROUTING, 0, layers)], [])
    assert has(r, "macro 0 (swap", "site (0, 3) at t=0 is already used by macro 0"), r.errors


def test_macros_sharing_a_site_must_not_overlap_in_time():
    # The swap_test's last layer only touches (1, 0), so no single time step is double-booked.
    r = run(two_qutrits(), [placed_test((0, 1), 0), swap((0, 2), (0, 3), 3)], [(0, 1)])
    assert not has(r, "already used")
    assert has(r, "macro 0 (swap_test, t=0..3) and macro 1 (swap, t=3..5)", "[(0, 2)]", "overlap in time"), r.errors


def test_swap_must_have_exact_expansion():
    a, b = (0, 2), (0, 3)
    r = run(two_qutrits(), [Macro("swap", Tag.ROUTING, 0, ((cx(a, b),), (cx(a, b),), (cx(a, b),)))], [])
    assert has(r, "macro 0 (swap", "sites (0, 2),(0, 3)", "must be exactly"), r.errors


def test_kind_must_have_its_tag():
    m = swap((0, 2), (0, 3), 0)
    wrong = Macro(m.kind, Tag.ENCODING, m.start, m.layers)
    r = run(two_qutrits(), [wrong], [])
    assert has(r, "macro 0 (swap", "must have tag ROUTING, got ENCODING"), r.errors


def move(a, b, start):
    return Macro("move", Tag.ROUTING, start, ((cx(a, b),), (cx(b, a),)))


def test_move_carries_a_qutrit_onto_free_sites_and_back():
    macros = [
        placed_test((0, 1), 0),
        move((0, 1), (0, 2), 4),
        move((1, 1), (1, 2), 4),
        move((0, 2), (0, 3), 6),
        move((0, 3), (0, 2), 8),
        move((0, 2), (0, 1), 10),
        move((1, 2), (1, 1), 10),
        placed_test((1, 0), 12, offset=1),
    ]
    r = run(two_qutrits(), macros, [(0, 1), (0, 1)])
    assert r.errors == []
    assert r.max_split_steps == 2
    assert r.final_home == {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1))}


def test_move_onto_an_occupied_site():
    r = run(two_qutrits(), [move((0, 0), (0, 1), 0)], [])
    assert has(r, "macro 0 (move", "move onto (0, 1), which holds (1, 'msb')"), r.errors


def test_move_from_an_empty_site():
    r = run(two_qutrits(), [move((0, 2), (0, 3), 0)], [])
    assert has(r, "macro 0 (move", "move from (0, 2), which holds no token"), r.errors


@pytest.mark.parametrize("layers", [
    ((cx((0, 1), (0, 2)),), (cx((0, 1), (0, 2)),)),
    ((cx((0, 1), (0, 2)),), (cx((0, 2), (0, 1)),), (cx((0, 1), (0, 2)),)),
    ((cx((0, 1), (0, 2)), cx((1, 1), (1, 2))), (cx((0, 2), (0, 1)),)),
])
def test_move_must_have_exact_expansion(layers):
    r = run(two_qutrits(), [Macro("move", Tag.ROUTING, 0, layers)], [])
    assert has(r, "macro 0 (move", "move expansion must be exactly"), r.errors


def test_move_between_non_neighbors():
    r = run(two_qutrits(), [move((0, 1), (0, 3), 0)], [])
    assert has(r, "macro 0 (move", "cx(0,1)->(0,3)", "must join two grid neighbors"), r.errors


def test_move_must_have_routing_tag():
    m = move((0, 1), (0, 2), 0)
    r = run(two_qutrits(), [Macro(m.kind, Tag.ENCODING, m.start, m.layers)], [])
    assert has(r, "macro 0 (move", "must have tag ROUTING, got ENCODING"), r.errors


@pytest.mark.parametrize("k", range(8))
def test_swap_test_under_each_symmetry(k):
    sites = [SYMS[k](*s) for s in TEMPLATES["fake"]["roles"].values()]
    dr, dc = 1 - min(r for r, _ in sites), 1 - min(c for _, c in sites)

    def f(r, c):
        rr, cc = SYMS[k](r, c)
        return (rr + dr, cc + dc)

    roles = TEMPLATES["fake"]["roles"]
    layout = Layout(4, 4, {0: (f(*roles["a_msb"]), f(*roles["a_lsb"])), 1: (f(*roles["b_msb"]), f(*roles["b_lsb"]))})
    r = run(layout, [placed_test((1, 0), 0, f, offset=7)], [(0, 1)])
    assert r.ok, r.errors


def test_swap_test_with_msb_and_lsb_roles_reversed():
    r = run(two_qutrits(), [placed_test((0, 1), 0, lambda r, c: (1 - r, c))], [(0, 1)])
    assert has(r, "macro 0 (swap_test", "under flip_rows", "a_msb at (1, 0)", "(0, 'lsb')"), r.errors


def test_swap_test_data_role_holds_wrong_qutrit():
    layout = Layout(2, 6, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((0, 3), (1, 3))})
    r = run(layout, [placed_test((0, 2), 0)], [(0, 2)])
    assert has(r, "macro 0 (swap_test", "data roles hold qutrits 0 and 1, but test is (0, 2)"), r.errors


def test_swap_test_on_a_split_qutrit():
    layout = Layout(3, 4, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((2, 1), (2, 2))})
    r = run(layout, [swap((1, 1), (2, 1), 0), placed_test((0, 1), 3)], [(0, 1)])
    assert has(r, "macro 1 (swap_test", "b_lsb at (1, 1)", "(2, 'msb')"), r.errors
    assert has(r, "end of schedule", "qutrit 1 is split")


def test_swap_test_data_roles_hold_halves_of_two_qutrits():
    layout = Layout(3, 4, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((2, 2), (2, 1))})
    r = run(layout, [swap((1, 1), (2, 1), 0), placed_test((0, 1), 3)], [(0, 1)])
    assert has(r, "macro 1 (swap_test", "b_msb at (0, 1) and b_lsb at (1, 1)", "hold (1, 'msb') and (2, 'lsb')"), r.errors


def test_swap_test_ancilla_role_holds_a_token():
    layout = Layout(2, 4, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((0, 2), (0, 3))})
    r = run(layout, [placed_test((0, 1), 0)], [(0, 1)])
    assert has(r, "macro 0 (swap_test", "ancilla role anc0 at (0, 2) holds token (2, 'msb')"), r.errors


def test_swap_test_one_gate_differs_from_template():
    m = placed_test((0, 1), 0)
    layer1 = (cx((0, 1), (0, 0)), Gate("x", ((1, 1),)))
    bad = Macro(m.kind, m.tag, m.start, (m.layers[0], layer1, *m.layers[2:]), m.test, m.outcome_cbits)
    r = run(two_qutrits(), [bad], [(0, 1)])
    assert has(
        r, "macro 0 (swap_test", "matches no manifest template", "'fake' under identity",
        "layer 1 (t=1) expected cx(0,0)->(0,1) but found cx(0,1)->(0,0)",
    ), r.errors


def test_swap_test_outcome_bits_must_match_template():
    m = placed_test((0, 1), 0)
    bad = Macro(m.kind, m.tag, m.start, m.layers, m.test, (5,))
    r = run(two_qutrits(), [bad], [(0, 1)])
    assert has(r, "macro 0 (swap_test", "outcome_cbits [5], template gives [0]"), r.errors


def test_wrong_logical_pair():
    layout = Layout(3, 4, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((2, 2), (2, 3))})
    r = run(layout, [placed_test((0, 1), 0)], [(0, 2)])
    assert has(r, "macro 0 (swap_test", "tests (0, 1), but expected_tests[0] is (0, 2)"), r.errors


def test_missing_swap_test():
    r = run(two_qutrits(), [placed_test((0, 1), 0)], [(0, 1), (0, 1)])
    assert has(r, "1 swap_test macros, but expected_tests has 2"), r.errors


def test_list_order_must_follow_measurement_time():
    layout = Layout(2, 8, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((0, 4), (1, 4)), 3: ((0, 5), (1, 5))})
    later = placed_test((0, 1), 5, offset=1)
    earlier = placed_test((2, 3), 0, lambda r, c: (r, c + 4))
    r = run(layout, [later, earlier], [(0, 1), (2, 3)])
    assert has(r, "macro 1 (swap_test", "measures its outcome at t=2, before macro 0", "at t=7"), r.errors


def test_classical_bit_written_twice():
    r = run(two_qutrits(), [placed_test((0, 1), 0), placed_test((0, 1), 4)], [(0, 1), (0, 1)])
    assert has(r, "classical bit c0 is written by 2 measurements", "macro 0 at t=2", "macro 1 at t=6"), r.errors


def test_condition_reads_a_future_bit():
    r = run(two_qutrits(), [placed_test((0, 1), 0, name="future_read")], [(0, 1)], BAD_MANIFEST)
    assert has(r, "macro 0 (swap_test", "t=0", "condition reads c0, which is first measured at t=2"), r.errors
    assert not has(r, "matches no manifest template")


def test_condition_reads_a_bit_never_measured():
    r = run(two_qutrits(), [placed_test((0, 1), 0, name="unmeasured")], [(0, 1)], BAD_MANIFEST)
    assert has(r, "macro 0 (swap_test", "t=1", "condition reads c1, which is never measured"), r.errors


def test_qutrit_left_split_at_the_end():
    r = run(two_qutrits(), [swap((0, 1), (0, 2), 0)], [])
    assert has(r, "end of schedule (t=3)", "qutrit 1 is split", "msb at (0, 2) and lsb at (1, 1)"), r.errors
    assert r.max_split_steps == 0


def test_cx_in_unknown_kind():
    r = run(two_qutrits(), [Macro("warp", Tag.ROUTING, 0, ((cx((0, 2), (0, 3)),),))], [])
    assert has(r, "macro 0 (warp", "cx inside a macro of unknown kind 'warp'"), r.errors
    assert has(r, "unknown kind 'warp' (known: swap, move, teleport, swap_test, relabel)")


def test_malformed_manifest_template_is_reported():
    t = dict(TEMPLATES["fake"], name="broken", roles={"a_msb": [0, 0]})
    r = run(two_qutrits(), [], [], {"templates": [t]})
    assert has(r, "manifest template 'broken'", "roles must include"), r.errors


REAL_MANIFEST = Path(__file__).parent.parent / "verification" / "qutrit_swap_test" / "verified_templates.json"


def test_real_manifest_loads_every_template():
    from schur.validator import load_manifest

    templates, errors = load_manifest(REAL_MANIFEST)
    assert errors == []
    assert {t.name for t in templates} == {t["name"] for t in json.loads(REAL_MANIFEST.read_text())["templates"]}


def test_final_roles_naming_some_ancillas_is_rejected():
    from schur.validator import load_manifest

    raw = json.loads(MANIFEST.read_text())["templates"][0]
    anc = next(r for r in raw["roles"] if not r.endswith(("msb", "lsb")))
    raw = {**raw, "roles": {**raw["roles"], "anc_extra": [5, 5]}, "final_roles": {**raw["final_roles"], anc: raw["roles"][anc]}}
    templates, errors = load_manifest({"templates": [raw]})
    assert templates == []
    assert "final_roles must name exactly the data roles, or exactly every role" in errors[0]


def relabel(pair, start):
    return Macro("relabel", Tag.ROUTING, start, (), pair)


def three_qutrits():
    return Layout(2, 6, {0: ((0, 0), (1, 0)), 1: ((0, 1), (1, 1)), 2: ((0, 3), (1, 3))})


def test_relabel_of_a_fresh_pair_exchanges_its_tokens():
    test = placed_test((0, 1), 0)
    end = len(test.layers)
    r = run(two_qutrits(), [test, relabel((1, 0), end), relabel((0, 1), end)], [(0, 1)])
    assert r.ok, r.errors
    r = run(two_qutrits(), [test, relabel((1, 0), end)], [(0, 1)])
    assert r.ok, r.errors
    assert r.final_home == {0: ((0, 1), (1, 1)), 1: ((0, 0), (1, 0))}


def test_relabel_of_a_pair_never_tested():
    r = run(two_qutrits(), [relabel((0, 1), 0)], [])
    assert has(r, "macro 0 (relabel", "relabel of (0, 1) is not fresh", "qutrit 0 is no swap_test"), r.errors


def test_relabel_after_one_qutrit_was_tested_with_a_third():
    first = placed_test((0, 1), 0)
    t = len(first.layers)
    second = placed_test((1, 2), t + 3, lambda r, c: (r, c + 1), offset=10)
    macros = [first, swap((0, 3), (0, 2), t), swap((1, 3), (1, 2), t), second, relabel((0, 1), t + 3 + len(second.layers))]
    r = run(three_qutrits(), macros, [(0, 1), (1, 2)])
    assert has(r, "macro 4 (relabel", "not fresh", "qutrit 1 is a swap_test of (1, 2)"), r.errors
    assert run(three_qutrits(), macros[:4], [(0, 1), (1, 2)]).ok


def test_relabel_of_a_pair_whose_latest_tests_differ():
    first = placed_test((0, 1), 0)
    t = len(first.layers)
    second = placed_test((1, 2), t + 3, lambda r, c: (r, c + 1), offset=10)
    macros = [first, swap((0, 3), (0, 2), t), swap((1, 3), (1, 2), t), second, relabel((0, 2), t + 3 + len(second.layers))]
    r = run(three_qutrits(), macros, [(0, 1), (1, 2)])
    assert has(r, "macro 4 (relabel", "not fresh", "qutrit 0 is a swap_test of (0, 1)"), r.errors


def test_relabel_before_its_test_ends():
    r = run(two_qutrits(), [placed_test((0, 1), 0), relabel((0, 1), 1)], [(0, 1)])
    assert has(r, "relabel at t=1 before the test of (0, 1) ends"), r.errors


def test_relabel_must_have_no_gates_and_routing_tag():
    test = placed_test((0, 1), 0)
    end = len(test.layers)
    r = run(two_qutrits(), [test, Macro("relabel", Tag.ROUTING, end, ((Gate("x", ((0, 0),)),),), (0, 1))], [(0, 1)])
    assert has(r, "a relabel macro has no layers"), r.errors
    r = run(two_qutrits(), [test, Macro("relabel", Tag.ENCODING, end, (), (0, 1))], [(0, 1)])
    assert has(r, "kind 'relabel' must have tag ROUTING"), r.errors


def test_relabel_from_a_fresh_pair_given_by_the_caller():
    schedule = Schedule(two_qutrits(), [relabel((0, 1), 0)])
    assert validate(schedule, [], MANIFEST, [(0, 1)]).ok
    assert not validate(schedule, [], MANIFEST).ok


def test_relabel_while_a_site_of_the_pair_is_inside_another_macro():
    test = placed_test((0, 1), 0)
    end = len(test.layers)
    busy = swap((0, 1), (0, 2), end)
    r = run(two_qutrits(), [test, busy, relabel((0, 1), end + 1)], [(0, 1)])
    assert has(r, "relabel of (0, 1)", "is used by a macro until"), r.errors
    r = run(two_qutrits(), [test, busy, swap((0, 2), (0, 1), end + 3), relabel((0, 1), end + 6)], [(0, 1)])
    assert r.ok, r.errors
