"""Routers that verify.py checks: every model_checked variant in experiments/variants.py.

Add a router by adding one line to VARIANTS there; it is then model-checked here,
simulated by scripts/verify_all.py, and available to the benchmark.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "experiments"))

from variants import VARIANTS  # noqa: E402

LAYOUTS = ("grid", "line")

ROUTERS = {name: spec.factory for name, spec in VARIANTS.items() if spec.model_checked}

SKIPS_DETERMINED = frozenset(name for name, spec in VARIANTS.items() if spec.skips_determined)

RELABELS = frozenset(name for name, spec in VARIANTS.items() if spec.relabels)
