import math
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pytest
from scipy.stats import unitary_group

import schur_sim
from schur.protocol import DEFAULT_SPECTRUM, DenseQutrits, Engine, generate_trace, sample_letters
from schur.types import BlockDone, BlockStart, CallEnd, CallStart, Stage, SwapTest

EPS = 0.1
CHUNKS = 8


class RecordingRun(schur_sim.Run):
    def __init__(self, *args):
        super().__init__(*args)
        self.tests = []

    def swap_test(self, i, j):
        anti = super().swap_test(i, j)
        self.tests.append(((i, j), anti))
        return anti


def haar(seed):
    return unitary_group.rvs(3, random_state=np.random.default_rng(seed))


def chunks(seeds):
    return [seeds[c::CHUNKS] for c in range(CHUNKS)]


@pytest.fixture(scope="module")
def pool():
    with ProcessPoolExecutor(max_workers=min(CHUNKS, os.cpu_count() or 1)) as executor:
        yield executor


def seed_mismatches(n, seeds):
    bad = []
    for seed in seeds:
        ref = RecordingRun(n, EPS, np.random.default_rng(seed))
        ref_diagram = ref.sample("swap")
        diagram, events = generate_trace(n, EPS, seed)
        tests = [(e.pair, e.antisymmetric) for e in events if isinstance(e, SwapTest)]
        calls = sum(isinstance(e, CallStart) for e in events)
        if (diagram, len(tests), calls, tests) != (ref_diagram, ref.swap_tests, ref.calls, ref.tests):
            bad.append(seed)
    return bad


@pytest.mark.parametrize("n", [3, 4, 5, 6])
def test_same_seed_gives_the_same_run_as_schur_sim(pool, n):
    bad = [s for part in pool.map(seed_mismatches, [n] * CHUNKS, chunks(list(range(200)))) for s in part]
    assert bad == []


def test_generate_trace_is_deterministic_and_counts_match_the_trace():
    assert generate_trace(5, EPS, 11) == generate_trace(5, EPS, 11)
    rng = np.random.default_rng(11)
    events = []
    engine = Engine(5, EPS, rng, DenseQutrits.from_letters(sample_letters(5, DEFAULT_SPECTRUM, rng)), events.append)
    diagram = engine.run()
    assert (diagram, events) == generate_trace(5, EPS, 11)
    assert engine.swap_tests == sum(isinstance(e, SwapTest) for e in events)
    assert engine.calls == sum(isinstance(e, CallStart) for e in events)


def test_trace_is_well_formed():
    diagram, events = generate_trace(6, EPS, 3)
    blocks, open_call, k = [], None, None
    for e in events:
        if isinstance(e, BlockStart):
            current = (e.seed,)
        elif isinstance(e, CallStart):
            assert open_call is None and e.block == current
            open_call, k, stages = e.call, len(e.block), []
        elif isinstance(e, SwapTest):
            assert e.call == open_call
            stages.append(e.stage)
        elif isinstance(e, CallEnd):
            assert e.call == open_call
            if k == 1:
                assert stages == [Stage.GROW_K1]
            else:
                assert stages[0] == Stage.CERTIFY and Stage.GROW_K1 not in stages
                assert (Stage.RECOVER in stages) == (e.returned is not None)
            assert len(e.block) == k + (e.returned is None)
            current, open_call = e.block, None
        elif isinstance(e, BlockDone):
            assert e.block == current
            blocks.append(e.block)
    assert sorted(q for b in blocks for q in b) == list(range(6))
    heights = [len(b) for b in blocks]
    assert diagram == tuple(sum(h > row for h in heights) for row in range(3))


def test_supplied_state_vector_matches_rotated_letters():
    u = haar(7)
    letters = sample_letters(4, DEFAULT_SPECTRUM, np.random.default_rng(1))
    psi = DenseQutrits.from_letters(letters, u).psi.reshape(-1).copy()
    runs = []
    for backend in (DenseQutrits.from_letters(letters, u), DenseQutrits(psi)):
        events = []
        Engine(4, EPS, np.random.default_rng(2), backend, events.append).run()
        runs.append(events)
    assert runs[0] == runs[1]


def rotation_check(n, seeds):
    bad, worst = [], 0.0
    for seed in seeds:
        traces, probs = [], []
        for u in (None, haar(10_000 + seed)):
            rng = np.random.default_rng(seed)
            backend = DenseQutrits.from_letters(sample_letters(n, DEFAULT_SPECTRUM, rng), u)
            events, p = [], []

            def listen(e, backend=backend, events=events, p=p):
                events.append(e)
                if isinstance(e, SwapTest):
                    p.append(backend.last_p_anti)

            Engine(n, EPS, rng, backend, listen).run()
            traces.append(events)
            probs.append(p)
        if traces[0] != traces[1]:
            bad.append(seed)
        else:
            worst = max(worst, float(np.max(np.abs(np.subtract(*probs)))))
    return bad, worst


@pytest.mark.parametrize("n,seeds", [(3, 160), (4, 120), (5, 80), (6, 64)])
def test_haar_rotation_leaves_the_trace_unchanged(pool, n, seeds):
    results = list(pool.map(rotation_check, [n] * CHUNKS, chunks(list(range(seeds)))))
    bad = [s for part, _ in results for s in part]
    worst = max(w for _, w in results)
    print(f"n={n}: {seeds} seeds, largest |P(anti) rotated - P(anti) diagonal| = {worst:.3e}")
    assert bad == []
    assert worst < 1e-9


def diagram_counts(n, seeds, u):
    return Counter(generate_trace(n, EPS, s, DEFAULT_SPECTRUM, u)[0] for s in seeds)


def exact_distribution(n, spectrum):
    return {lam: schur_sim.dim_sn_irrep(lam) * schur_sim.schur_poly(lam, spectrum) for lam in schur_sim.partitions(n)}


@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("rotated", [False, True])
def test_diagram_frequencies_match_schur_weyl(pool, n, rotated):
    trials = 2000
    u = haar(99) if rotated else None
    seeds = list(range(50_000, 50_000 + trials) if rotated else range(trials))
    counts = sum(pool.map(diagram_counts, [n] * CHUNKS, chunks(seeds), [u] * CHUNKS), Counter())
    exact = exact_distribution(n, DEFAULT_SPECTRUM)
    assert abs(sum(exact.values()) - 1) < 1e-9
    assert set(counts) <= set(exact)
    for lam, p in exact.items():
        se = math.sqrt(p * (1 - p) / trials)
        assert abs(counts[lam] / trials - p) <= 3 * se, f"{lam}: {counts[lam] / trials:.4f} vs {p:.4f} (se {se:.4f})"
