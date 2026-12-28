"""run_scaling in append mode keeps earlier runs and summarizes every variant in the runs CSV, with no replay."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "experiments"))

import scaling_model  # noqa: E402

COMMITTED_RUNS = ROOT / "results" / "scaling_model_runs.csv"


def committed_rows(variant):
    with open(COMMITTED_RUNS, newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["variant"] == variant and r["layout"] == "grid" and r["n"] in ("12", "16")]


def write_runs(path, rows):
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def test_failed_first_replay_keeps_earlier_runs(tmp_path, monkeypatch):
    runs = tmp_path / "scaling_model_runs.csv"
    write_runs(runs, committed_rows("baseline_static"))
    before = runs.read_bytes()

    def failing_stream(*args):
        raise RuntimeError("first replay failed")
        yield

    monkeypatch.setattr(scaling_model, "stream_rows", failing_stream)
    with pytest.raises(RuntimeError):
        scaling_model.run_scaling(["stack_a6"], tmp_path / "scaling_model", 1, 1, 1, (12,), True)
    assert runs.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == [runs.name]


def test_append_summarizes_every_retained_variant(tmp_path, monkeypatch):
    runs = tmp_path / "scaling_model_runs.csv"
    write_runs(runs, committed_rows("baseline_static"))
    monkeypatch.setattr(scaling_model, "stream_rows", lambda *args: iter(committed_rows("stack_a6")))
    monkeypatch.setattr(scaling_model, "plot", lambda *args: None)
    scaling_model.run_scaling(["stack_a6"], tmp_path / "scaling_model", 3, 1, 1, (12, 16), True)

    with open(runs, newline="") as fh:
        assert [r["variant"] for r in csv.DictReader(fh)] == ["baseline_static"] * 6 + ["stack_a6"] * 6
    with open(tmp_path / "scaling_model.csv", newline="") as fh:
        assert [r["variant"] for r in csv.DictReader(fh)] == ["baseline_static"] * 2 + ["stack_a6"] * 2
    fits = (tmp_path / "scaling_model_fits.md").read_text()
    assert "| baseline_static | grid | 12 to 16 |" in fits
    assert "| stack_a6 | grid | 12 to 16 |" in fits


@pytest.mark.parametrize("append", [False, True])
def test_a_run_with_no_jobs_fails_and_leaves_the_files_alone(tmp_path, monkeypatch, append):
    runs = tmp_path / "scaling_model_runs.csv"
    write_runs(runs, committed_rows("baseline_static"))
    summary = tmp_path / "scaling_model.csv"
    summary.write_text("old summary\n")
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}

    def no_stream(*args):
        raise AssertionError("a run with no jobs must not replay")

    monkeypatch.setattr(scaling_model, "stream_rows", no_stream)
    monkeypatch.setattr(scaling_model, "plot", lambda *args: None)
    with pytest.raises(SystemExit, match="no runs to do"):
        scaling_model.run_scaling(["stack_a6"], tmp_path / "scaling_model", 0, 0, 1, (12, 16), append)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_coverage_names_the_variants_when_their_counts_differ_at_an_n(tmp_path, monkeypatch):
    base = committed_rows("baseline_static")
    rows = base + [{**r, "variant": "stack_a6"} for r in base if r["n"] == "12" and r["seed"] == "0"]
    write_runs(tmp_path / "scaling_model_runs.csv", rows)
    monkeypatch.setattr(scaling_model, "plot", lambda *args: None)
    scaling_model.summarize(tmp_path / "scaling_model")
    fits = (tmp_path / "scaling_model_fits.md").read_text()
    line = next(x for x in fits.splitlines() if x.startswith("Coverage"))
    assert line == ("Coverage per n (grid, each variant over its own n range): "
                    "n = 12 (stack_a6): 1 runs, 1 validated, 0 validator failures; "
                    "n = 12 (baseline_static): 3 runs, 1 validated, 0 validator failures; "
                    "n = 16: 3 runs, 1 validated, 0 validator failures.")
