#!/bin/sh
# Regenerate every benchmark result the final tables and figures read, then the tables.
# Run from the repository root: sh scripts/reproduce_results.sh
# One benchmark at a time with 2 worker processes. Results are exact, so a rerun must
# reproduce the committed numbers; the last line says whether results/ still matches git.
# Every child's exit code is printed and the script exits nonzero if any child failed.
# If any benchmark fails, the report is skipped, so it never reads stale results.
# Expect about an hour on a quiet 10-core machine.
set -u
PY=.venv/bin/python
WORKERS=${WORKERS:-2}
status=0

for v in baseline_static skip_naive baseline_best_template skip_best stack_a2 stack_a3 stack_a4 stack_a5 stack_a6 \
         parallel_best stack_b1 stack_b2 stack_b3 stack_b4 stack_b6 stack_b7 stack_a7 \
         stack_a6_margolus stack_a6t1 stack_b6t1 stack_a5_fredkin; do
    out=$($PY experiments/hillclimb_bench.py --variant "$v" --suite primary --workers "$WORKERS" --out "results/$v.json")
    code=$?
    [ $code -eq 0 ] || status=1
    echo "$out" | grep -E "^METRIC|errors:" | tr '\n' ' '
    echo " [$v, exit $code]"
done

for v in baseline_static skip_naive stack_a6 stack_b6 stack_b7; do
    $PY experiments/hillclimb_bench.py --variant "$v" --suite all --workers "$WORKERS" --out "results/${v}_all.json" \
        > "results/${v}_all.txt" 2>&1
    code=$?
    [ $code -eq 0 ] || status=1
    echo "exit $code" >> "results/${v}_all.txt"
    grep -E "^METRIC|sweep_total\] errors" "results/${v}_all.txt" | tr '\n' ' '
    echo " [$v, all suites, exit $code]"
done

if [ $status -eq 0 ]; then
    $PY experiments/final_report.py
    code=$?
    [ $code -eq 0 ] || status=1
    echo "[final_report, exit $code]"
else
    echo "[final_report skipped: a benchmark failed, and the report could read stale results]"
fi
git status --porcelain results | grep -q . && echo "results/ differs from the committed files: see git diff results" || echo "results/ matches the committed files"
exit $status
