# T gates (a second metric, not the project's primary one)

Written by `.venv/bin/python experiments/t_count.py`. Template counts are **measured** from
`src/schur/swap_test.py`. Per-run values are **measured** test counts times template counts.
Routing uses no T gate, so this metric does not see it.

| Template | T gates per test |
|---|---|
| `fredkin_naive` | 14 |
| `parity_margolus` | 12 |
| `parity_mbu` | 8 |
| `parity_mbu_aligned` | 8 |
| `parity_square` | 8 |
| `cruz_murta_bell` | 14 |

## Legacy v1 primary suite (`mode="legacy"`, n in {6, 8, 10}, 24 traces)

| Variant | Template | Mean executed tests | Mean T gates per run | vs specialized baseline |
|---|---|---|---|---|
| `baseline_static` | `fredkin_naive` | 1,984.7 | 27,785.3 | +405.1% |
| `skip_naive` | `fredkin_naive` | 392.9 | 5,500.8 | +0.0% |
| `stack_a5_fredkin` | `fredkin_naive` | 392.9 | 5,500.8 | +0.0% |
| `stack_a6_margolus` | `parity_margolus` | 392.9 | 4,715.0 | -14.3% |
| `stack_a6` | `parity_mbu_aligned` | 392.9 | 3,143.3 | -42.9% |

## Faithful v2 suite (`mode="faithful"`, spectrum=(0.6, 0.3, 0.1), eps=0.1, 30 traces per n)

| n | Mean executed tests | `ours_cm_relabel` (`cruz_murta_bell`, 14 T/test) | `ours_mbu_relabel` (`parity_mbu_aligned`, 8 T/test) | MBU vs CM |
|---:|---:|---:|---:|---:|
| 4 | 120.3 | 1,684.2 | 962.4 | -42.9% |
| 6 | 244.9 | 3,428.1 | 1,958.9 | -42.9% |
| 8 | 377.2 | 5,280.8 | 3,017.6 | -42.9% |
| 10 | 508.9 | 7,124.6 | 4,071.2 | -42.9% |
