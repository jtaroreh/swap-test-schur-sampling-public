import pytest

from schur.grid import Grid, Occupancy, domino_layout, line_layout
from schur.types import Schedule
from schur.validator import validate


def test_neighbors_and_distance():
    g = Grid(2, 3)
    assert sorted(g.neighbors((0, 0))) == [(0, 1), (1, 0)]
    assert sorted(g.neighbors((1, 1))) == [(0, 1), (1, 0), (1, 2)]
    assert Grid.distance((0, 0), (1, 2)) == 3
    assert g.adjacent((0, 0), (0, 1)) and not g.adjacent((0, 0), (1, 1))


def test_shortest_path_avoids_blocked_sites():
    g = Grid(3, 3)
    path = g.shortest_path((0, 0), (0, 2), blocked={(0, 1)})
    assert path[0] == (0, 0) and path[-1] == (0, 2) and (0, 1) not in path
    assert len(path) == 5
    assert all(g.adjacent(a, b) for a, b in zip(path, path[1:]))
    assert g.shortest_path((0, 0), (0, 2), blocked={(0, 1), (1, 1), (2, 1)}) is None
    assert g.shortest_path((0, 0), (0, 1), blocked={(0, 0), (0, 1)}) == [(0, 0), (0, 1)]


def test_occupancy_swap_moves_tokens_and_tracks_splits():
    occ = Occupancy(domino_layout(2))
    msb, lsb = occ.home(1)
    free = next(n for n in occ.grid.neighbors(msb) if occ.is_free(n))
    occ.swap(msb, free)
    assert occ.token_at(free) == (1, "msb") and occ.is_free(msb)
    assert not occ.is_intact(1)
    occ.swap(free, msb)
    assert occ.is_intact(1)
    with pytest.raises(ValueError):
        occ.swap((0, 0), (1, 1))


@pytest.mark.parametrize("make", [lambda n: domino_layout(n), lambda n: domino_layout(n, vertical=False), line_layout])
@pytest.mark.parametrize("n", range(1, 13))
def test_layouts_are_valid_small_and_give_each_qutrit_a_free_neighbor(make, n):
    layout = make(n)
    assert layout.rows * layout.cols <= 4 * n
    assert validate(Schedule(layout), [], {"templates": []}).ok
    occ = Occupancy(layout)
    for q in range(n):
        assert any(occ.is_free(s) for site in occ.home(q) for s in occ.grid.neighbors(site))


def test_layout_shapes():
    assert (domino_layout(5).rows, domino_layout(5).cols) == (4, 5)
    assert (domino_layout(5, vertical=False).rows, domino_layout(5, vertical=False).cols) == (5, 4)
    assert (line_layout(4).rows, line_layout(4).cols) == (1, 11)
