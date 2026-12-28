"""Run every verification gate of the project. Exit 0 iff all of them pass.

    .venv/bin/python scripts/verify_all.py            # everything
    .venv/bin/python scripts/verify_all.py --quick    # the exact verifiers, the model check, the physical simulation

Gates, in order:
1. verify-qutrit-swap-test: every SWAP-test template is the measurement {Pi+, Pi-}, exactly.
2. verify-teleport: the teleport gadget is the identity channel, exactly, for 1 to 12 free sites.
3. verify-grid-router: model check and translation validation of every model-checked variant.
   The full run does this through the grid mutation test, which runs the verifier on every
   broken router and then unmutated.
4. Physical qubit simulation of every model-checked variant for n = 2, 3, 4 on grid and line:
   trace equal to the abstract run, fidelity > 1 - 1e-12, leakage < 1e-12.
Without --quick, also:
5. The SWAP-test and teleport mutation tests: each verifier must fail on every broken variant.
6. pytest.
7. Monte Carlo through the physical simulator, n = 3, 1000 trials per state, for the baseline
   and for the final Track A stack: every Young-diagram frequency within 3 standard errors.
8. The frozen benchmark on the primary suite for both baselines and the three final stacks,
   with every schedule checked by the validator.

One heavy command runs at a time, with at most `--workers` processes. The full run rewrites
the three mutation logs and the two Monte Carlo result files. `--part 1` and `--part 2` split
the full run in two for a machine where it would not finish in one sitting.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

PY = sys.executable
SIM_SEEDS = (0, 1, 2)


def command(name: str, *args: str, env_path: str = "", log: str = "") -> bool:
    """Run one gate. `log` is a repository path that receives the gate's full output."""
    import os

    env = dict(os.environ)
    if env_path:
        env["PYTHONPATH"] = env_path
    started = time.time()
    proc = subprocess.run([PY, *args], cwd=ROOT, capture_output=True, text=True, env=env)
    ok = proc.returncode == 0
    if log:
        (ROOT / log).write_text(proc.stdout + proc.stderr)
    tail = (proc.stdout + proc.stderr).strip().splitlines()[-1:] or [""]
    print(f"{'PASS' if ok else 'FAIL'}  {name}  ({time.time() - started:.0f} s)  {tail[0][:140]}", flush=True)
    if not ok:
        print((proc.stdout + proc.stderr)[-3000:], flush=True)
    return ok


def physical_simulation() -> bool:
    import numpy as np

    from schur.circuit_sim import haar, run_physical
    from variants import VARIANTS

    unitary = haar(np.random.default_rng(7))
    all_ok = True
    for name, spec in VARIANTS.items():
        if not spec.model_checked:
            continue
        worst_infidelity, worst_leakage, runs, bad = 0.0, 0.0, 0, 0
        for layout in ("grid", "line"):
            for n in (2, 3, 4):
                for seed in SIM_SEEDS:
                    for u in (None, unitary):
                        run = run_physical(n, 0.1, seed, lambda m: spec.factory(m, layout), unitary=u)
                        runs += 1
                        bad += not run.ok
                        worst_infidelity = max(worst_infidelity, 1 - run.min_fidelity)
                        worst_leakage = max(worst_leakage, run.max_leakage)
        all_ok &= bad == 0
        print(f"{'PASS' if bad == 0 else 'FAIL'}  physical simulation {name}: {runs} runs, n = 2, 3, 4, grid and line, "
              f"diagonal and rotated, {bad} failed, worst 1 - fidelity {worst_infidelity:.2e}, worst leakage {worst_leakage:.2e}",
              flush=True)
    return all_ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--part", type=int, choices=(1, 2), help="run only gates 1 to 5 (part 1) or 6 to 8 (part 2)")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    if a.quick and a.part is not None:
        ap.error("--quick and --part cannot be combined")
    from variants import FINAL_A, FINAL_B, FINAL_B_DEPTH

    results = []
    if a.part != 2:
        results += [
            command("verify-qutrit-swap-test", "verification/qutrit_swap_test/verify.py", "--no-manifest"),
            command("verify-teleport", "verification/teleport/verify.py", "--no-manifest"),
        ]
        if a.quick:
            results.append(command("verify-grid-router", "verification/grid_router/verify.py"))
        else:
            # The grid mutation test ends with the unmutated verifier and fails unless it passes,
            # so the full run does not repeat that search as a gate of its own.
            results.append(command("verify-grid-router and its mutation test", "verification/grid_router/mutation_test.py",
                                   log="verification/grid_router/mutation_log.txt"))
            results.append(command("mutation test, qutrit SWAP test", "verification/qutrit_swap_test/mutation_test.py",
                                   log="verification/qutrit_swap_test/mutation_log.txt"))
            results.append(command("mutation test, teleport", "verification/teleport/mutation_test.py",
                                   log="verification/teleport/mutation_log.txt"))
        results.append(physical_simulation())
    if not a.quick and a.part != 1:
        results.append(command("pytest", "-m", "pytest", "tests", "-q"))
        for label, router in (("baseline_static", "variants:baseline_router"), (FINAL_A, "variants:final_a_router")):
            results.append(command(
                f"monte carlo n = 3, 1000 trials per state, {label}",
                "-m", "schur.circuit_sim", "--router", router, "--montecarlo", "1000", "--workers", str(a.workers),
                env_path="src:experiments", log=f"results/montecarlo_{label}_n3.txt",
            ))
        for name in ("baseline_static", "skip_naive", FINAL_A, FINAL_B, FINAL_B_DEPTH):
            results.append(command(f"benchmark {name}", "experiments/hillclimb_bench.py", "--variant", name,
                                   "--suite", "primary", "--workers", str(a.workers)))
    print("ALL PASS" if all(results) else "VERIFICATION FAILED")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
