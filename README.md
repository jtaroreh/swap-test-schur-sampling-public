# Weak Schur sampling of qutrits on a 2D qubit grid

This repository holds a UC Berkeley C191A (Fall 2026) final project on topic 12, "Implementing weak Schur sampling". The main paper is Brahmachari, Jakab, Pfister, and Marvian, arXiv:2610.02103v1, cited here as BJPM26. The project has two goals. Goal 1 reconstructs and simulates BJPM26 Algorithm 2 for qutrits (`d = 3`). Goal 2 compiles, routes, and verifies the whole protocol on a 2D square grid of qubits with nearest-neighbor CNOTs. Both goals use Algorithm 2 without the Section VI random permutations, and both test weak Schur sampling only (see "Four limits to read before quoting a number").

Agents and new contributors should read `AGENTS.md` first. It holds the rules of the repository, such as citing the paper by line and labelling every number.

## Headline results

Every number in the table is **measured** on the frozen primary benchmark suite with

```sh
.venv/bin/python experiments/hillclimb_bench.py --variant <name> --suite primary --workers 2
```

The primary suite is the 2D grid, `n` in `{6, 8, 10}`, spectrum `(0.6, 0.3, 0.1)`, `eps = 0.1`, and 8 seeds per `n`. That is 24 traces and 47,632 requested SWAP tests. Every row had 0 router exceptions and 0 validator failures. The same rows, with more columns, are in `results/final_table.md`.

| Variant | What it is | Mean CNOTs | Encoding | Routing | Mean CNOT depth | Total depth | Measurements | CNOTs vs `baseline_static` | CNOTs vs `skip_naive` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `baseline_static` | Unoptimized baseline. `fredkin_naive` template (34 CNOTs per test), gather and restore around every test, serial. | 149,802.7 | 67,478.7 | 82,324.0 | 141,864.0 | 153,772.0 | 1,984.7 | 0% | +405.0% |
| `skip_naive` | Specialized baseline. `baseline_static` without the tests whose outcome is already certain. | 29,663.7 | 13,359.2 | 16,304.5 | 28,092.0 | 30,449.5 | 392.9 | -80.2% | 0% |
| `stack_a6` | Final Track A (CNOT count). 16-CNOT template, skip, leave in place, relabel, 2-CNOT moves, line-up, teleport. | 8,501.8 | 6,286.7 | 2,215.2 | 6,534.6 | 14,958.2 | 2,350.5 | -94.3% | -71.3% |
| `stack_b6` | Final Track B (CNOT depth). `stack_a6` with as-soon-as-possible layering. | 8,501.8 | 6,286.7 | 2,215.2 | 5,896.2 | 14,002.4 | 2,350.5 | -94.3% | -71.3% |
| `stack_b7` | Depth-optimized alternative. `stack_b6` with the depth-9 `parity_square` template. | 9,009.5 | 6,286.7 | 2,722.8 | 5,474.5 | 12,015.0 | 2,605.0 | -94.0% | -69.6% |

"CNOT depth" counts time steps that contain at least one CNOT. "Total depth" counts every time step that contains any gate, measurement, or reset. Neither is hardware time.

**The headline.** Against the specialized baseline `skip_naive`, the final stack `stack_a6` uses 71.3% fewer CNOTs, and `stack_b6` has 79.0% less CNOT depth. Those are the encoding, routing, and scheduling gains on the grid. Against the unoptimized baseline the figures are 94.3% and 95.8%, and most of that difference is not routing, as the next paragraph explains.

**Why there are two baselines.** At `d = 3`, the recovery stage of a `k = 2` call tests one pair again and again, because recovery tests pairs among the first `k` qudits (`BJPM26 (arXiv:2610.02103v1)` lines 1761 to 1769), and for `k = 2` there is only one such pair. Across the 24 primary traces, 80.2% of the requested tests (38,202 of 47,632) repeat a projective SWAP test on a pair that nothing has touched since its last test. The recovery stage accounts for 92.7% of those repeats (**measured**, `results/determined_by_stage.csv`). A repeated projective measurement returns the same outcome, so the controller can skip it. The reduction against `baseline_static` includes that classical-control saving. The reduction against `skip_naive` isolates the encoding, routing, and scheduling gains on the grid. The depth-optimized alternative `stack_b7` reaches 80.5% less CNOT depth than `skip_naive`, for 6.0% more CNOTs than `stack_b6`.

**Four limits to read before quoting a number.**

- **Measurement and feedforward are free in the cost model.** The cost model (work item G2.1, agreed by the student on 2026-11-21) charges nothing for measurements, resets, and classically conditioned gates. Several kept steps trade CNOTs for those operations. Under a weighted cost of `CNOTs + alpha * (measurements + resets + conditioned gates)`, `stack_a6` beats `skip_naive` up to about `alpha = 3.6` and `stack_b7` up to about `alpha = 2.8`. These two thresholds are arithmetic on the measured columns of `results/final_table.csv`. See `results/figures/weighted_cost.png`. `stack_a6_margolus`, the same stack with the 17-CNOT `parity_margolus` template, measures less and still beats `skip_naive` at `alpha = 5` (30,386 against 33,593, **measured**, `results/final_table.md`).
- **The claim is weak Schur sampling.** The output is the Young diagram, and its distribution is what was tested. `schur_sim.py` and `src/schur/protocol.py` omit the Section VI random permutations of BJPM26. The Young-diagram frequencies match the exact distribution within 3 standard errors in every Monte Carlo check recorded in `docs/PROGRESS.md` (n = 3 to 6). A diamond-distance statement for the engine as a unitary Schur sampler is open. See `docs/PROTOCOL.md`, "Differences between the paper and schur_sim.py".
- **The verification has bounds.** The SWAP-test templates and the teleport gadget are proven exactly. The router model check is bounded: depth 12 at n = 3 for single-feature routers, depth 3 at n = 3 for the three final stacks, and depth 2 at n = 4. The physical qubit simulation covers n = 2, 3, and 4 only. `docs/PROGRESS.md`, "Verification of Goal 2", lists what is proven, what is tested, and what is not shown.
- **Hardware regime.** The best stacks need about 8,500 to 9,000 CNOTs, 12,000 to 15,000 total layers, and 2,350 to 2,600 mid-circuit measurements per run at n = 6 to 10, with no noise model. That the circuits are far beyond present noisy devices is a judgment, not a measurement.

## Quick start

### Environment

`schur_sim.py` needs only Python 3 and numpy. Everything else runs in a local `.venv` with Python 3.12, numpy, scipy, matplotlib, pytest, sympy, and z3-solver.

```sh
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python numpy scipy matplotlib pytest sympy z3-solver
```

### Common commands

Run every command from the repository root. Run the heavy ones one at a time.

```sh
# 1. Abstract qutrit simulator (Goal 1): n = 4, 1000 trials, pairwise SWAP tests. A few seconds.
.venv/bin/python schur_sim.py 4 1000 swap

# 2. Quick gates: exact SWAP-test and teleport proofs, bounded router model check,
#    physical qubit simulation for n = 2, 3, 4.
.venv/bin/python scripts/verify_all.py --quick

# 3. All gates: adds the three mutation tests, pytest, the n = 3 physical Monte Carlo,
#    and the primary benchmark for both baselines and the three final stacks.
.venv/bin/python scripts/verify_all.py --workers 2

# 4. One benchmark variant on the primary suite. Use --suite all for the 216-schedule sweep.
.venv/bin/python experiments/hillclimb_bench.py --variant stack_a6 --suite primary --workers 2

# 5. Regenerate the benchmark results behind the final tables and figures, then the tables and the figures.
sh scripts/reproduce_results.sh
```

Command 3 took 35 minutes on a 10-core laptop and printed `ALL PASS` at commit `33b6a06` (**measured** on 2026-11-22, `hillclimb.tsv` row G5). The final gate run, at commit `d0f5c0d`, ran the same gates in six sittings on a loaded machine, and every gate passed (**measured** on 2026-11-22, output in `results/verify_all_final.txt`). A run on 2026-11-21 took 43 minutes while a second job was running. On a busy machine, `--part 1` and `--part 2` split it in two. Command 5 takes about an hour on a quiet machine. That figure is a guess from the individual run times.

## Where to start reading

- **Plan and current state.** `docs/PLAN.md` has the course prompt and the student's plan, both verbatim. `docs/PROGRESS.md` has the measured results, the reading coverage, the verification scope, and the open decisions.
- **Protocol and math (Goal 1).** `docs/PROTOCOL.md` cites a line range in `BJPM26 (arXiv:2610.02103v1)` for every claim. `docs/DERIVATION_COMPANION.md` is a study guide for deriving the `d = 3` bound by hand. Literature notes are in `docs/BHPM25_NOTES.md` and `docs/ROUTING_LIT.md`.
- **Encoding, baseline, and optimizations (Goal 2).** `docs/ENCODING.md` covers the two-qubit encoding, the one-hot comparison, and the five exactly verified SWAP-test templates. `docs/BASELINE.md` covers the baseline router and its layouts. `docs/HILLCLIMB.md` walks through every kept and reverted optimization. `results/final_table.md` has the final numbers.
- **Writing the report.** `docs/REPORT_NOTES.md` lists the claims the report can make, the evidence for each, and wordings to avoid.
- **Verification and independent review.** `docs/REVIEW.md` has the 16 findings of a cross-model review and the 10 findings of a second review of the pull request, with what was done about each. `results/verify_all_final.txt` is the output of the final gate run.
- **Quarantined experiments and scaling.** `results/protocol_variants.md` reports protocol changes that are not BJPM26, including negative results for local-first candidate choice. `results/scaling_model_fits.md` reports scaling exponents from model-generated traces, not from the engine. The grid fits cover n = 12 to 64, except `stack_b6`, which stops at n = 32. The line fits cover n = 12 to 32.
- **Research on local protocols.** `docs/LOCAL_PROTOCOL.md` is a separate research note, outside the course deliverable, on whether a local protocol can do weak Schur sampling with pairwise SWAP tests. Models wrote and reviewed its proofs, and the student has not checked them. Its scripts are in `experiments/local_protocol/` and their outputs in `results/local_protocol/`. The course gates do not run them.

## Repository layout

| Path | Purpose |
|---|---|
| `AGENTS.md` | Rules for anyone working in the repository, the file list in detail, and names that mislead. |
| `schur_sim.py` | The first abstract qutrit simulator of BJPM26 Algorithm 2 (Goal 1). |
| `src/schur/` | Protocol engine, compiled SWAP-test and teleport circuits, grid routers and wrappers, the independent schedule validator (`validator.py`), the cost counter (`cost.py`), and the physical qubit simulator (`circuit_sim.py`). |
| `verification/` | Exact-arithmetic verifiers for the SWAP-test templates and the teleport gadget, the bounded model check for routers, and a mutation test with its log for each. |
| `experiments/` | The frozen benchmark (`hillclimb_bench.py`, `traces.py`), the variant registry (`variants.py`), the table and figure generator (`final_report.py`), the bound-gap analysis, the scaling model, and the quarantined protocol experiments. |
| `scripts/` | `verify_all.py` runs the course verification gates. `reproduce_results.sh` regenerates the benchmark results behind the final tables and figures, then the tables and the figures. |
| `results/` | Committed benchmark outputs, `final_table.md`, gate logs, and four figures under `results/figures/`. |
| `report/final/` | Submitted C191A final report (`C191A_Final_Report.pdf`, dated 2026-12-04, 10 pages) and its plain-text copy (`C191A_Final_Report.txt`). |
| `docs/` | Plan, progress, protocol reference, literature notes, encoding, baseline, hillclimb, and review. |
| `docs/LOCAL_PROTOCOL.md`, `experiments/local_protocol/`, `results/local_protocol/` | The local-protocol research note, its scripts, and their outputs, outside the course deliverable. Models wrote and reviewed its proofs, and the student has not checked them. `experiments/local_protocol/walking_block_grid.py` measures the compiled CNOT cost of the walking block WB_3 on a strip of 2 × (2n − 1) grid qubits. Its outputs are the files `results/local_protocol/walking_block_grid_*` other than `walking_block_grid_decisions.tsv`, which is its own decision trail. |
| `hillclimb.tsv`, `decisions.tsv` | One row per optimization attempt, and the timestamped decision trail of the overnight run. `decisions.tsv` also holds the decisions of the local-protocol research run (phases that start with `LP`) and of the pull-request run (rows from 2026-11-22T14:34Z). |
| `tests/` | pytest suite. The final gate run shows 489 passed and 2 skipped. |
| `.claude/skills/` | How to run and maintain the two verification skills. |

## Open work and notes for collaborators

- **Student-owned items.** G1.4 (the hand derivation of the `d = 3` bound) and G2.7 (the report) belong to the student. The submitted C191A final report (dated 2026-12-04, 10 pages) is archived at `report/final/C191A_Final_Report.pdf` with a plain-text copy at `report/final/C191A_Final_Report.txt`. Nobody else marks G1.4 or G2.7 done.
- **Open decisions.** `docs/PROGRESS.md` lists the choices that wait for the student. The student settled the cost model, the headline baseline, and the Track B stack on 2026-11-21 (`docs/PROGRESS.md`, "Decisions the student made").
- **Known gaps.** The gap between the hand lower bound of 4 CNOTs per SWAP test and the best template at 16 is open. The scaling curves stop at n = 64. The n = 4 model check is shallow.
- **Later paper work.** `docs/PAPER_ROADMAP.md` describes planned extensions after the course deliverable. It is added by its own pull request, from the branch `docs/paper-roadmap`.
