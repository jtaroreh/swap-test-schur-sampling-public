"""Bounded v3 factorial, Path C, telemetry, and scaling benchmark."""
from __future__ import annotations

import argparse
import csv
import json
import os
import pickle
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT / "experiments") not in sys.path:
    sys.path.insert(0, str(ROOT / "experiments"))

from hillclimb_bench import determined_flags  # noqa: E402
from schur.cost import count  # noqa: E402
from schur.router import replay  # noqa: E402
from schur.router_dynamic import LeaveInPlace  # noqa: E402
from schur.router_lightsabre import (  # noqa: E402
    LightSabreOffline,
    LightSabreOnline,
    LightSabreOnlineRelabel,
    analyze_free_site_swaps,
    validate_lightsabre_schedule,
)
from schur.router_skip import SkipDetermined  # noqa: E402
from schur.swap_test import TEMPLATES  # noqa: E402
from schur.telemetry import RelabelTelemetry  # noqa: E402
from schur.trace_model import model_trace  # noqa: E402
from schur.types import SwapTest  # noqa: E402
from schur.validator import validate  # noqa: E402
from traces_v2 import SPECTRA, TraceCase, did_hit_cutoff, principal_cases, trace_path  # noqa: E402

RESULTS_V3 = ROOT / "results" / "v3"
MANIFEST_PATH = ROOT / "verification" / "qutrit_swap_test" / "verified_templates.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text())

LAYOUT = "grid"
SUITE2_MAX_N = 32
T_GATES = frozenset({"t", "tdg", "ry_pi4", "ry_mpi4"})
ALPHAS = (0, 1, 5, 10)
T_PER_TEST = {
    name: sum(g.name in T_GATES for layer in TEMPLATES[name].layers for g in layer)
    for name in ("cruz_murta_bell", "parity_mbu_aligned")
}

ABLATION_COLUMNS = (
    "suite",
    "variant",
    "role",
    "template",
    "layout",
    "n",
    "eps",
    "seed",
    "spectrum",
    "cutoff",
    "tests_requested",
    "tests_determined",
    "swap_test_count",
    "cnot_total",
    "cnot_encoding",
    "cnot_routing",
    "routing_per_test",
    "cnot_depth",
    "total_depth",
    "t_count",
    "measurement_count",
    "reset_count",
    "feedforward_gate_count",
    "weighted_alpha_0",
    "weighted_alpha_1",
    "weighted_alpha_5",
    "weighted_alpha_10",
    "qubit_count",
    "swaps_0cx",
    "swaps_2cx",
    "swaps_3cx",
    "cnot_routing_3cx",
    "cnot_routing_2cx",
    "cnot_routing_02cx",
    "validator_errors",
    "first_validator_error",
    "error",
)

TELEMETRY_ID_COLUMNS = (
    "suite",
    "variant",
    "template",
    "layout",
    "n",
    "eps",
    "seed",
    "spectrum",
    "cutoff",
    "tests_requested",
    "tests_determined",
    "swap_test_count",
    "error",
)
TELEMETRY_DATA_COLUMNS = tuple(RelabelTelemetry().to_flat_dict().keys())
TELEMETRY_COLUMNS = TELEMETRY_ID_COLUMNS + TELEMETRY_DATA_COLUMNS


@dataclass(frozen=True)
class VariantSpec:
    name: str
    role: str
    template: str
    validator: str
    is_offline: bool
    has_telemetry: bool
    build: Callable


VARIANTS: tuple[VariantSpec, ...] = (
    VariantSpec(
        "ls_online_cm_t8_s0",
        "online",
        "cruz_murta_bell",
        "lightsabre",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LightSabreOnline(n, layout, seed=0, trials=8, layout_strategy="domino")
        ),
    ),
    VariantSpec(
        "ls_online_cm_t8_s1",
        "online",
        "cruz_murta_bell",
        "lightsabre",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LightSabreOnline(n, layout, seed=1, trials=8, layout_strategy="domino")
        ),
    ),
    VariantSpec(
        "ls_online_cm_t8_s2",
        "online",
        "cruz_murta_bell",
        "lightsabre",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LightSabreOnline(n, layout, seed=2, trials=8, layout_strategy="domino")
        ),
    ),
    VariantSpec(
        "ls_online_cm_compact",
        "online",
        "cruz_murta_bell",
        "lightsabre",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LightSabreOnline(n, layout, seed=0, trials=8, layout_strategy="compact_center")
        ),
    ),
    VariantSpec(
        "ls_online_cm_relabel",
        "online",
        "cruz_murta_bell",
        "lightsabre",
        False,
        True,
        lambda n, layout, tel: SkipDetermined(
            LightSabreOnlineRelabel(
                n, layout, seed=0, trials=8, layout_strategy="domino", telemetry=tel
            )
        ),
    ),
    VariantSpec(
        "ls_offline_cm_t8",
        "offline_oracle",
        "cruz_murta_bell",
        "lightsabre",
        True,
        False,
        lambda expected, n, layout: LightSabreOffline(
            n, layout, seed=0, trials=8, layout_strategy="sabre_layout"
        ).route(expected),
    ),
    VariantSpec(
        "ours_cm_00_m0",
        "online",
        "cruz_murta_bell",
        "manifest",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(n, "cruz_murta_bell", layout, relabel=False, line_up=False, moves=False)
        ),
    ),
    VariantSpec(
        "ours_cm_00_m1",
        "online",
        "cruz_murta_bell",
        "manifest",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(n, "cruz_murta_bell", layout, relabel=False, line_up=False, moves=True)
        ),
    ),
    VariantSpec(
        "ours_cm_01_m1",
        "online",
        "cruz_murta_bell",
        "manifest",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(n, "cruz_murta_bell", layout, relabel=False, line_up=True, moves=True)
        ),
    ),
    VariantSpec(
        "ours_cm_10_m0",
        "online",
        "cruz_murta_bell",
        "manifest",
        False,
        True,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(
                n, "cruz_murta_bell", layout, relabel=True, line_up=False, moves=False, telemetry=tel
            )
        ),
    ),
    VariantSpec(
        "ours_cm_10_m1",
        "online",
        "cruz_murta_bell",
        "manifest",
        False,
        True,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(
                n, "cruz_murta_bell", layout, relabel=True, line_up=False, moves=True, telemetry=tel
            )
        ),
    ),
    VariantSpec(
        "ours_cm_11_m1",
        "online",
        "cruz_murta_bell",
        "manifest",
        False,
        True,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(
                n, "cruz_murta_bell", layout, relabel=True, line_up=True, moves=True, telemetry=tel
            )
        ),
    ),
    VariantSpec(
        "ours_mbu_11_m1",
        "online",
        "parity_mbu_aligned",
        "manifest",
        False,
        True,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(
                n, "parity_mbu_aligned", layout, relabel=True, line_up=True, moves=True, telemetry=tel
            )
        ),
    ),
    VariantSpec(
        "ours_mbu_00_m1",
        "online",
        "parity_mbu_aligned",
        "manifest",
        False,
        False,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(n, "parity_mbu_aligned", layout, relabel=False, line_up=False, moves=True)
        ),
    ),
    VariantSpec(
        "ours_mbu_10_m1",
        "online",
        "parity_mbu_aligned",
        "manifest",
        False,
        True,
        lambda n, layout, tel: SkipDetermined(
            LeaveInPlace(
                n, "parity_mbu_aligned", layout, relabel=True, line_up=False, moves=True, telemetry=tel
            )
        ),
    ),
)

VARIANT_MAP = {v.name: v for v in VARIANTS}
VARIANT_ORDER = {v.name: i for i, v in enumerate(VARIANTS)}

SUITE1_MAIN_VARIANTS = (
    "ls_online_cm_t8_s0",
    "ls_online_cm_t8_s1",
    "ls_online_cm_t8_s2",
    "ls_online_cm_compact",
    "ls_online_cm_relabel",
    "ls_offline_cm_t8",
    "ours_cm_00_m0",
    "ours_cm_00_m1",
    "ours_cm_01_m1",
    "ours_cm_10_m0",
    "ours_cm_10_m1",
    "ours_cm_11_m1",
    "ours_mbu_11_m1",
)
SUITE1_ADDON_VARIANTS = ("ours_mbu_00_m1", "ours_mbu_10_m1")
SUITE2_VARIANTS = (
    "ls_online_cm_t8_s0",
    "ls_online_cm_relabel",
    "ls_offline_cm_t8",
    "ours_cm_00_m1",
    "ours_cm_10_m1",
    "ours_cm_11_m1",
    "ours_mbu_11_m1",
)

SliceKey = tuple[int, str, float, int]
SliceSpec = tuple[SliceKey, tuple[TraceCase, ...], tuple[str, ...]]


def _slice_sort_key(key: SliceKey) -> tuple[int, int, int, int]:
    suite, spectrum, eps, n = key
    spectrum_order = list(SPECTRA).index(spectrum)
    eps_order = 0 if eps == 0.1 else 1
    return (suite, eps_order, spectrum_order, n)


def _row_sort_key(row: dict[str, object]) -> tuple[int, int, int, int, int, int]:
    key = (int(row["suite"]), str(row["spectrum"]), float(row["eps"]), int(row["n"]))
    return (*_slice_sort_key(key), VARIANT_ORDER[str(row["variant"])], int(row["seed"]))


def build_slices(suite: int, smoke: bool) -> list[SliceSpec]:
    if suite == 1:
        if smoke:
            key = (1, "mixed", 0.1, 4)
            return [(key, ((4, 0.1, 0, "mixed"),), SUITE1_MAIN_VARIANTS + SUITE1_ADDON_VARIANTS)]
        grouped: dict[SliceKey, list[TraceCase]] = {}
        for case in principal_cases():
            n, eps, _seed, spectrum = case
            grouped.setdefault((1, spectrum, eps, n), []).append(case)
        slices: list[SliceSpec] = []
        for key in sorted(grouped, key=_slice_sort_key):
            _suite, spectrum, eps, _n = key
            variants = (
                SUITE1_MAIN_VARIANTS + SUITE1_ADDON_VARIANTS
                if spectrum == "mixed" and eps == 0.1
                else SUITE1_MAIN_VARIANTS
            )
            cases = tuple(sorted(grouped[key], key=lambda c: c[2]))
            slices.append((key, cases, variants))
        return slices

    if suite == 2:
        if smoke:
            key = (2, "mixed", 0.1, 12)
            return [(key, ((12, 0.1, 0, "mixed"),), SUITE2_VARIANTS)]
        slices = []
        for spectrum in ("mixed", "pure"):
            for n, num_seeds in ((12, 10), (16, 10), (24, 5), (32, 5)):
                if n > SUITE2_MAX_N:
                    raise ValueError(f"Suite 2 n={n} exceeds cap {SUITE2_MAX_N}")
                key = (2, spectrum, 0.1, n)
                cases = tuple((n, 0.1, seed, spectrum) for seed in range(num_seeds))
                slices.append((key, cases, SUITE2_VARIANTS))
        slices.sort(key=lambda item: _slice_sort_key(item[0]))
        return slices

    raise ValueError(f"unknown suite {suite}")


def _load_suite1_trace(n: int, eps: float, seed: int, spectrum: str):
    path = trace_path(n, eps, seed, spectrum)
    if not path.exists():
        raise FileNotFoundError(f"missing cached Suite 1 trace: {path}")
    return pickle.loads(path.read_bytes())


def _load_case(suite: int, case: TraceCase):
    n, eps, seed, spectrum = case
    if suite == 1:
        return _load_suite1_trace(n, eps, seed, spectrum)
    if suite == 2:
        if n > SUITE2_MAX_N:
            raise ValueError(f"Suite 2 n={n} exceeds cap {SUITE2_MAX_N}")
        return model_trace(n, eps, seed, SPECTRA[spectrum], mode="faithful")
    raise ValueError(f"unknown suite {suite}")


def _run_job(job: tuple[int, str, TraceCase]) -> tuple[dict[str, object], Optional[dict[str, object]]]:
    suite, variant_name, case = job
    n, eps, seed, spectrum = case
    spec = VARIANT_MAP[variant_name]
    diagram, events = _load_case(suite, case)
    tests = [e.pair for e in events if isinstance(e, SwapTest)]
    flags = determined_flags(events)
    expected = [pair for pair, skip in zip(tests, flags) if not skip]
    cutoff = did_hit_cutoff(n, diagram, events)

    row: dict[str, object] = {col: "" for col in ABLATION_COLUMNS}
    row.update(
        suite=suite,
        variant=spec.name,
        role=spec.role,
        template=spec.template,
        layout=LAYOUT,
        n=n,
        eps=eps,
        seed=seed,
        spectrum=spectrum,
        cutoff=cutoff,
        tests_requested=len(tests),
        tests_determined=sum(flags),
        validator_errors=0,
        first_validator_error="",
        error="",
    )

    tel = RelabelTelemetry() if spec.has_telemetry else None
    tel_row: Optional[dict[str, object]] = None
    if spec.has_telemetry:
        tel_row = {col: "" for col in TELEMETRY_COLUMNS}
        tel_row.update(
            suite=suite,
            variant=spec.name,
            template=spec.template,
            layout=LAYOUT,
            n=n,
            eps=eps,
            seed=seed,
            spectrum=spectrum,
            cutoff=cutoff,
            tests_requested=len(tests),
            tests_determined=sum(flags),
            swap_test_count="",
            error="",
        )

    try:
        if spec.is_offline:
            schedule = spec.build(expected, n, LAYOUT)
        else:
            schedule = replay(events, spec.build(n, LAYOUT, tel))
        metrics = count(schedule)
        executed = metrics["swap_test_count"]
        if executed != len(expected):
            raise AssertionError(
                f"executed {executed} swap_test macros, expected {len(expected)}"
            )
        if spec.validator == "lightsabre":
            free_swaps = analyze_free_site_swaps(schedule)
            if free_swaps["cnot_routing_3cx"] != metrics["cnot_routing"]:
                raise AssertionError(
                    f"cnot_routing_3cx={free_swaps['cnot_routing_3cx']} != "
                    f"cnot_routing={metrics['cnot_routing']}"
                )
            val_errors = validate_lightsabre_schedule(
                schedule, expected, claimed_free_swaps=free_swaps
            )
            swap_fields: dict[str, object] = {
                "swaps_0cx": free_swaps["swaps_0cx"],
                "swaps_2cx": free_swaps["swaps_2cx"],
                "swaps_3cx": free_swaps["swaps_3cx"],
                "cnot_routing_3cx": free_swaps["cnot_routing_3cx"],
                "cnot_routing_2cx": free_swaps["cnot_routing_2cx"],
                "cnot_routing_02cx": free_swaps["cnot_routing_02cx"],
            }
        else:
            val_errors = validate(schedule, expected, MANIFEST).errors
            routing = metrics["cnot_routing"]
            swap_fields = {
                "swaps_0cx": "",
                "swaps_2cx": "",
                "swaps_3cx": "",
                "cnot_routing_3cx": routing,
                "cnot_routing_2cx": routing,
                "cnot_routing_02cx": routing,
            }
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        row["error"] = msg
        if tel_row is not None:
            tel_row["error"] = msg
            tel_row.update(tel.to_flat_dict())
        return row, tel_row

    routing = metrics["cnot_routing"]
    extras = (
        metrics["measurement_count"]
        + metrics["reset_count"]
        + metrics["feedforward_gate_count"]
    )
    row.update(
        swap_test_count=executed,
        cnot_total=metrics["cnot_total"],
        cnot_encoding=metrics["cnot_encoding"],
        cnot_routing=routing,
        routing_per_test=routing / executed if executed > 0 else 0.0,
        cnot_depth=metrics["cnot_depth"],
        total_depth=metrics["total_depth"],
        t_count=executed * T_PER_TEST[spec.template],
        measurement_count=metrics["measurement_count"],
        reset_count=metrics["reset_count"],
        feedforward_gate_count=metrics["feedforward_gate_count"],
        qubit_count=metrics["qubit_count"],
        validator_errors=len(val_errors),
        first_validator_error=val_errors[0] if val_errors else "",
        **swap_fields,
    )
    for alpha in ALPHAS:
        row[f"weighted_alpha_{alpha}"] = metrics["cnot_total"] + alpha * extras

    if spec.has_telemetry:
        tel_row["swap_test_count"] = executed
        tel_row.update(tel.to_flat_dict())

    return row, tel_row


def _checkpoint_paths(ckpt_dir: Path, key: SliceKey) -> tuple[Path, Path]:
    suite, spectrum, eps, n = key
    stem = f"s{suite}_{spectrum}_eps{eps}_n{n}.csv"
    return ckpt_dir / f"ablation_{stem}", ckpt_dir / f"telemetry_{stem}"


def _atomic_write_csv(
    path: Path,
    fieldnames: Sequence[str],
    rows: Sequence[dict[str, object]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _csv_matches_expected(path: Path, fieldnames: Sequence[str], expected_rows: int) -> bool:
    if not path.exists():
        return False
    check_val_errors = "validator_errors" in fieldnames
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or list(reader.fieldnames) != list(fieldnames):
            return False
        count_rows = 0
        for row in reader:
            count_rows += 1
            if row.get("error", "") != "":
                return False
            if check_val_errors and int(row.get("validator_errors") or 0) != 0:
                return False
    return count_rows == expected_rows


def _merge_checkpoints(out_dir: Path, ckpt_dir: Path) -> tuple[int, int]:
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    ablation_rows: list[dict[str, object]] = []
    for path in sorted(ckpt_dir.glob("ablation_s*.csv")):
        with path.open("r", encoding="utf-8", newline="") as fh:
            ablation_rows.extend(csv.DictReader(fh))
    ablation_rows.sort(key=_row_sort_key)
    _atomic_write_csv(out_dir / "ablation_v3.csv", ABLATION_COLUMNS, ablation_rows)

    telemetry_rows: list[dict[str, object]] = []
    for path in sorted(ckpt_dir.glob("telemetry_s*.csv")):
        with path.open("r", encoding="utf-8", newline="") as fh:
            telemetry_rows.extend(csv.DictReader(fh))
    telemetry_rows.sort(key=_row_sort_key)
    _atomic_write_csv(out_dir / "telemetry_v3.csv", TELEMETRY_COLUMNS, telemetry_rows)
    return len(ablation_rows), len(telemetry_rows)


def _run_slice(
    key: SliceKey,
    cases: tuple[TraceCase, ...],
    variants: tuple[str, ...],
    pool: Optional[ProcessPoolExecutor],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    suite = key[0]
    jobs = [(suite, v, case) for v in variants for case in cases]
    results = [_run_job(j) for j in jobs] if pool is None else list(pool.map(_run_job, jobs, chunksize=1))
    ablation_rows = [r for r, _ in results]
    telemetry_rows = [t for _, t in results if t is not None]
    ablation_rows.sort(key=_row_sort_key)
    telemetry_rows.sort(key=_row_sort_key)
    return ablation_rows, telemetry_rows


def _verify_suite1_traces(slices: Sequence[SliceSpec]) -> None:
    for key, cases, _variants in slices:
        if key[0] != 1:
            continue
        for n, eps, seed, spectrum in cases:
            path = trace_path(n, eps, seed, spectrum)
            if not path.exists():
                raise FileNotFoundError(f"missing cached Suite 1 trace: {path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", type=int, choices=(1, 2), required=True)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--out-dir", type=Path, default=RESULTS_V3)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    workers = args.workers if args.workers is not None else (6 if args.suite == 1 else 4)
    out_dir: Path = args.out_dir
    if args.smoke and out_dir.resolve() == RESULTS_V3.resolve():
        raise SystemExit("refusing to run --smoke into production results/v3")
    ckpt_dir = out_dir / "checkpoints"
    slices = build_slices(args.suite, args.smoke)

    if args.suite == 1:
        _verify_suite1_traces(slices)

    pending: list[SliceSpec] = []
    skipped = 0
    for spec in slices:
        key, cases, variants = spec
        expected_ab = len(cases) * len(variants)
        expected_tel = len(cases) * sum(VARIANT_MAP[v].has_telemetry for v in variants)
        ab_path, tel_path = _checkpoint_paths(ckpt_dir, key)
        if (
            args.resume
            and _csv_matches_expected(ab_path, ABLATION_COLUMNS, expected_ab)
            and _csv_matches_expected(tel_path, TELEMETRY_COLUMNS, expected_tel)
        ):
            print(
                f"skip suite={key[0]} spectrum={key[1]} eps={key[2]} n={key[3]} "
                f"ablation={expected_ab} telemetry={expected_tel}",
                flush=True,
            )
            skipped += 1
            continue
        pending.append(spec)

    t_all = time.perf_counter()
    total_errors = 0
    total_val_errors = 0
    merged_ab = merged_tel = 0
    executor = ProcessPoolExecutor(max_workers=workers) if pending and workers > 1 else None
    try:
        for key, cases, variants in pending:
            t0 = time.perf_counter()
            ab_rows, tel_rows = _run_slice(key, cases, variants, executor)
            ab_path, tel_path = _checkpoint_paths(ckpt_dir, key)
            _atomic_write_csv(ab_path, ABLATION_COLUMNS, ab_rows)
            _atomic_write_csv(tel_path, TELEMETRY_COLUMNS, tel_rows)
            merged_ab, merged_tel = _merge_checkpoints(out_dir, ckpt_dir)
            wall = time.perf_counter() - t0
            errors = sum(1 for r in ab_rows if r["error"])
            val_errors = sum(
                1 for r in ab_rows if not r["error"] and int(r["validator_errors"] or 0) > 0
            )
            total_errors += errors
            total_val_errors += val_errors
            print(
                f"slice suite={key[0]} spectrum={key[1]} eps={key[2]} n={key[3]} "
                f"wall={wall:.2f}s ablation={len(ab_rows)} telemetry={len(tel_rows)} "
                f"errors={errors} validator_errors={val_errors} "
                f"merged=({merged_ab},{merged_tel})",
                flush=True,
            )
    finally:
        if executor is not None:
            executor.shutdown()

    if not pending and (
        not (out_dir / "ablation_v3.csv").exists()
        or not (out_dir / "telemetry_v3.csv").exists()
    ):
        merged_ab, merged_tel = _merge_checkpoints(out_dir, ckpt_dir)
    total_wall = time.perf_counter() - t_all
    print(
        f"done suite={args.suite} smoke={args.smoke} slices_run={len(pending)} "
        f"slices_skipped={skipped} wall={total_wall:.2f}s "
        f"errors={total_errors} validator_errors={total_val_errors} "
        f"merged_ablation={merged_ab} merged_telemetry={merged_tel}",
        flush=True,
    )
    if total_errors > 0 or total_val_errors > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
