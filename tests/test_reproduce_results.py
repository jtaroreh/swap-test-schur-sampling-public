"""reproduce_results.sh control flow, run with a stub interpreter in a scratch git repository. No benchmark runs."""
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "reproduce_results.sh"
STUB = """#!/bin/sh
case "$1" in
  experiments/hillclimb_bench.py)
    [ "$3" = "${FAIL_VARIANT:-none}" ] && { echo "errors: stub failure"; exit 1; }
    echo "METRIC stub $3"; exit 0 ;;
  experiments/final_report.py) echo "REPORT RAN"; exit "${REPORT_EXIT:-0}" ;;
esac
exit 99
"""


def run(tmp_path, **env):
    stub = tmp_path / "stubpy.sh"
    stub.write_text(STUB)
    stub.chmod(0o755)
    text = SCRIPT.read_text()
    assert "\nPY=.venv/bin/python\n" in text
    (tmp_path / "run.sh").write_text(text.replace("\nPY=.venv/bin/python\n", f"\nPY={stub}\n"))
    (tmp_path / "results").mkdir()
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return subprocess.run(["sh", "run.sh"], cwd=tmp_path, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", **env})


def test_failed_benchmark_skips_the_report(tmp_path):
    proc = run(tmp_path, FAIL_VARIANT="stack_a6")
    assert proc.returncode == 1
    assert "[stack_a6, exit 1]" in proc.stdout
    assert "REPORT RAN" not in proc.stdout
    assert "final_report skipped" in proc.stdout


@pytest.mark.parametrize("report_exit, script_exit", [(0, 0), (3, 1)])
def test_report_exit_code_is_printed(tmp_path, report_exit, script_exit):
    proc = run(tmp_path, REPORT_EXIT=str(report_exit))
    assert "REPORT RAN" in proc.stdout
    assert f"[final_report, exit {report_exit}]" in proc.stdout
    assert proc.returncode == script_exit
