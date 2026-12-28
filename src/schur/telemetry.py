"""Telemetry for fresh-pair lifetimes and relabeling opportunities."""
from __future__ import annotations

import statistics
from collections.abc import Iterable
from dataclasses import dataclass, field

from .symmetry import canonical_pair

PHASES = ("grow_k1", "certify", "recover", "unknown")


def normalize_phase(phase: object) -> str:
    if phase is None:
        return "unknown"
    value = phase.value if hasattr(phase, "value") else str(phase)
    return value if value in PHASES else "unknown"


def _zero_phase_dict() -> dict[str, int]:
    return {p: 0 for p in PHASES}


@dataclass
class RelabelTelemetry:
    """Tracks per-phase fresh-pair churn, lifetimes, and relabel savings.

    `active_fresh` (`|F_t|`) is sampled once per executed SWAP test immediately
    before updating `fresh`. Lifetime counts unrelated tests survived before
    eviction or `finalize()`. `cnot_saved_immediate` may be negative for a
    single test when a router optimizes swap count rather than CNOT count
    under `moves=True`.
    """

    fresh_created: dict[str, int] = field(default_factory=_zero_phase_dict)
    fresh_invalidated_overlap: dict[str, int] = field(default_factory=_zero_phase_dict)
    fresh_overwritten_same_pair: dict[str, int] = field(default_factory=_zero_phase_dict)
    fresh_invalidated_external: dict[str, int] = field(default_factory=_zero_phase_dict)
    relabel_opportunities: dict[str, int] = field(default_factory=_zero_phase_dict)
    relabel_accepted: dict[str, int] = field(default_factory=_zero_phase_dict)
    cost_saved_immediate: dict[str, int] = field(default_factory=_zero_phase_dict)
    cnot_saved_immediate: dict[str, int] = field(default_factory=_zero_phase_dict)
    active_fresh_sum: int = 0
    active_fresh_steps: int = 0
    fresh_surviving_at_end: int = 0
    lifetime_samples: list[int] = field(default_factory=list)
    _step: int = field(default=0, init=False, repr=False)
    _birth_step: dict[tuple[int, int], int] = field(default_factory=dict, init=False, repr=False)
    _finalized: bool = field(default=False, init=False, repr=False)

    def record_opportunity(
        self,
        phase: object,
        num_candidates: int,
        accepted: bool,
        cost_saved: int = 0,
        cnot_saved: int = 0,
    ) -> None:
        p = normalize_phase(phase)
        if num_candidates > 0:
            self.relabel_opportunities[p] += 1
        if accepted:
            self.relabel_accepted[p] += 1
            self.cost_saved_immediate[p] += cost_saved
            self.cnot_saved_immediate[p] += cnot_saved

    def record_swap_test(
        self,
        i: int,
        j: int,
        phase: object,
        prev_fresh: set[tuple[int, int]],
        stats: dict[str, int],
    ) -> None:
        p = normalize_phase(phase)
        self.active_fresh_sum += len(prev_fresh)
        self.active_fresh_steps += 1
        pair = canonical_pair(i, j)
        for q_pair in sorted(prev_fresh):
            if (i in q_pair or j in q_pair) and q_pair in self._birth_step:
                self.lifetime_samples.append(self._step - self._birth_step.pop(q_pair))
        self._step += 1
        self._birth_step[pair] = self._step
        self.fresh_created[p] += stats["created"]
        self.fresh_invalidated_overlap[p] += stats["overlap_evicted"]
        self.fresh_overwritten_same_pair[p] += stats["overwritten_same"]
        self._finalized = False

    def record_external_invalidation(
        self,
        evicted_pairs: Iterable[tuple[int, int]],
        phase: object = "unknown",
    ) -> None:
        p = normalize_phase(phase)
        count = 0
        for q_pair in {canonical_pair(*qp) for qp in evicted_pairs}:
            if q_pair in self._birth_step:
                self.lifetime_samples.append(self._step - self._birth_step.pop(q_pair))
                count += 1
        if count:
            self.fresh_invalidated_external[p] += count
            self._finalized = False

    def finalize(self, surviving_fresh: set[tuple[int, int]]) -> None:
        if self._finalized:
            return
        self.fresh_surviving_at_end = len(surviving_fresh)
        for pair in sorted({canonical_pair(*qp) for qp in surviving_fresh}):
            if pair in self._birth_step:
                self.lifetime_samples.append(self._step - self._birth_step.pop(pair))
        self._finalized = True

    def to_flat_dict(self, prefix: str = "") -> dict[str, int | float]:
        out: dict[str, int | float] = {
            f"{prefix}fresh_created_total": sum(self.fresh_created.values()),
            f"{prefix}fresh_invalidated_overlap": sum(self.fresh_invalidated_overlap.values()),
            f"{prefix}fresh_overwritten_same_pair": sum(self.fresh_overwritten_same_pair.values()),
            f"{prefix}fresh_invalidated_external": sum(self.fresh_invalidated_external.values()),
            f"{prefix}fresh_surviving_at_end": self.fresh_surviving_at_end,
            f"{prefix}relabel_opportunities_total": sum(self.relabel_opportunities.values()),
            f"{prefix}relabel_accepted_total": sum(self.relabel_accepted.values()),
            f"{prefix}cost_saved_immediate_total": sum(self.cost_saved_immediate.values()),
            f"{prefix}cnot_saved_immediate_total": sum(self.cnot_saved_immediate.values()),
            f"{prefix}active_fresh_sum": self.active_fresh_sum,
            f"{prefix}active_fresh_steps": self.active_fresh_steps,
            f"{prefix}mean_active_fresh": (
                self.active_fresh_sum / self.active_fresh_steps if self.active_fresh_steps > 0 else 0.0
            ),
            f"{prefix}lifetime_count": len(self.lifetime_samples),
            f"{prefix}lifetime_mean": statistics.fmean(self.lifetime_samples) if self.lifetime_samples else 0.0,
            f"{prefix}lifetime_median": statistics.median(self.lifetime_samples) if self.lifetime_samples else 0.0,
            f"{prefix}lifetime_max": max(self.lifetime_samples) if self.lifetime_samples else 0,
        }
        for p in PHASES:
            out[f"{prefix}fresh_created_{p}"] = self.fresh_created[p]
            out[f"{prefix}fresh_invalidated_overlap_{p}"] = self.fresh_invalidated_overlap[p]
            out[f"{prefix}fresh_overwritten_same_pair_{p}"] = self.fresh_overwritten_same_pair[p]
            out[f"{prefix}fresh_invalidated_external_{p}"] = self.fresh_invalidated_external[p]
            out[f"{prefix}relabel_opportunities_{p}"] = self.relabel_opportunities[p]
            out[f"{prefix}relabel_accepted_{p}"] = self.relabel_accepted[p]
            out[f"{prefix}cost_saved_immediate_{p}"] = self.cost_saved_immediate[p]
            out[f"{prefix}cnot_saved_immediate_{p}"] = self.cnot_saved_immediate[p]
        return out
